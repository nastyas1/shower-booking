import json
from datetime import date, timedelta
from itertools import product

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.bookings.models import Booking
from apps.bookings.services.booking import (
    BookingRequestError,
    validate_booking_request,
)
from apps.bookings.services.availability import get_operating_interval
from apps.cabins.models import Cabin
from apps.maintenance.models import MaintenanceRequest


class CreateBookingApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='booking-api-user',
            password='test-password',
        )
        self.cabin = Cabin.objects.create(number='A-01')
        self.client.force_login(self.user)
        self.operating_interval = get_operating_interval(
            date.today() + timedelta(days=30)
        )
        self.starts_at = self.operating_interval.starts_at + timedelta(hours=1)
        self.ends_at = self.starts_at + timedelta(minutes=30)

    def _post_booking(self, **overrides):
        payload = {
            'cabin_id': self.cabin.pk,
            'starts_at': self.starts_at.isoformat(),
            'ends_at': self.ends_at.isoformat(),
        }
        payload.update(overrides)
        return self.client.post(
            '/api/bookings',
            data=json.dumps(payload),
            content_type='application/json',
        )

    def test_creates_booking_for_authenticated_user(self):
        response = self._post_booking()

        self.assertEqual(response.status_code, 201)
        booking = Booking.objects.get()
        self.assertEqual(booking.user, self.user)
        self.assertEqual(booking.cabin, self.cabin)
        self.assertEqual(response.json()['id'], booking.pk)

    def test_requires_authentication(self):
        self.client.logout()

        response = self._post_booking()

        self.assertEqual(response.status_code, 401)

    def test_rejects_invalid_json_and_non_object_payloads(self):
        for body in ('{', '[]'):
            with self.subTest(body=body):
                response = self.client.post(
                    '/api/bookings',
                    data=body,
                    content_type='application/json',
                )
                self.assertEqual(response.status_code, 400)

    def test_rejects_missing_or_invalid_cabin_id(self):
        for value in (None, 'not-an-id', True, 0):
            with self.subTest(value=value):
                payload = {
                    'starts_at': self.starts_at.isoformat(),
                    'ends_at': self.ends_at.isoformat(),
                }
                if value is not None:
                    payload['cabin_id'] = value
                response = self.client.post(
                    '/api/bookings',
                    data=json.dumps(payload),
                    content_type='application/json',
                )
                self.assertEqual(response.status_code, 400)

    def test_rejects_naive_datetimes(self):
        response = self._post_booking(
            starts_at=self.starts_at.replace(tzinfo=None).isoformat(),
        )

        self.assertEqual(response.status_code, 400)

    def test_rejects_unsupported_duration(self):
        response = self._post_booking(
            ends_at=(self.starts_at + timedelta(minutes=20)).isoformat(),
        )

        self.assertEqual(response.status_code, 400)

    def test_booking_duration_boundaries(self):
        for duration in (14, 15, 16, 29, 30, 31, 44, 45, 46):
            with self.subTest(duration=duration):
                ends_at = self.starts_at + timedelta(minutes=duration)
                if duration in (15, 30, 45):
                    validate_booking_request(
                        self.cabin,
                        self.starts_at,
                        ends_at,
                        now=self.starts_at - timedelta(seconds=1),
                    )
                else:
                    with self.assertRaises(BookingRequestError):
                        validate_booking_request(
                            self.cabin,
                            self.starts_at,
                            ends_at,
                            now=self.starts_at - timedelta(seconds=1),
                        )

    def test_booking_must_start_after_current_time(self):
        for current_time in (
            self.starts_at,
            self.starts_at + timedelta(microseconds=1),
        ):
            with self.subTest(current_time=current_time):
                with self.assertRaises(BookingRequestError):
                    validate_booking_request(
                        self.cabin,
                        self.starts_at,
                        self.ends_at,
                        now=current_time,
                    )

    def test_exhaustive_finite_booking_factor_combinations(self):
        valid_token = str(RefreshToken.for_user(self.user).access_token)
        expired_token = AccessToken.for_user(self.user)
        expired_token.set_exp(lifetime=-timedelta(days=1))
        expired_token = str(expired_token)
        maintenance_statuses = (
            None,
            MaintenanceRequest.Status.OPEN,
            MaintenanceRequest.Status.IN_PROGRESS,
            MaintenanceRequest.Status.RESOLVED,
        )
        authentication_states = ('valid', 'invalid', 'expired', 'missing')

        for duration, active, status, has_overlap, auth_state in product(
            (15, 30, 45),
            (False, True),
            maintenance_statuses,
            (False, True),
            authentication_states,
        ):
            with self.subTest(
                duration=duration,
                active=active,
                maintenance=status,
                overlap=has_overlap,
                auth=auth_state,
            ):
                Booking.objects.all().delete()
                MaintenanceRequest.objects.all().delete()
                self.cabin.is_active = active
                self.cabin.save(update_fields=['is_active'])
                if status is not None:
                    MaintenanceRequest.objects.create(
                        cabin=self.cabin,
                        reported_by=self.user,
                        description='Finite-combination maintenance case.',
                        status=status,
                    )
                if has_overlap:
                    Booking.objects.create(
                        user=self.user,
                        cabin=self.cabin,
                        starts_at=self.starts_at,
                        ends_at=self.starts_at + timedelta(minutes=duration),
                    )

                if auth_state == 'valid':
                    self.client.defaults['HTTP_AUTHORIZATION'] = (
                        f'Bearer {valid_token}'
                    )
                elif auth_state == 'invalid':
                    self.client.defaults['HTTP_AUTHORIZATION'] = 'Bearer invalid'
                elif auth_state == 'expired':
                    self.client.defaults['HTTP_AUTHORIZATION'] = (
                        f'Bearer {expired_token}'
                    )
                else:
                    self.client.defaults.pop('HTTP_AUTHORIZATION', None)
                    self.client.logout()

                response = self._post_booking(
                    ends_at=(self.starts_at + timedelta(minutes=duration)).isoformat(),
                )

                if auth_state != 'valid':
                    expected_status = 401
                elif (
                    not active
                    or status in {
                        MaintenanceRequest.Status.OPEN,
                        MaintenanceRequest.Status.IN_PROGRESS,
                    }
                    or has_overlap
                ):
                    expected_status = 409
                else:
                    expected_status = 201
                self.assertEqual(response.status_code, expected_status)

    def test_exhaustive_booking_collection_http_methods_and_auth_states(self):
        valid_token = str(RefreshToken.for_user(self.user).access_token)
        expired_token = AccessToken.for_user(self.user)
        expired_token.set_exp(lifetime=-timedelta(days=1))
        expired_token = str(expired_token)
        methods = ('GET', 'POST', 'DELETE')
        auth_states = ('valid', 'invalid', 'expired', 'missing')

        for auth_state, method in product(auth_states, methods):
            with self.subTest(auth=auth_state, method=method):
                Booking.objects.all().delete()
                if auth_state == 'valid':
                    self.client.defaults['HTTP_AUTHORIZATION'] = (
                        f'Bearer {valid_token}'
                    )
                elif auth_state == 'invalid':
                    self.client.defaults['HTTP_AUTHORIZATION'] = 'Bearer invalid'
                elif auth_state == 'expired':
                    self.client.defaults['HTTP_AUTHORIZATION'] = (
                        f'Bearer {expired_token}'
                    )
                else:
                    self.client.defaults.pop('HTTP_AUTHORIZATION', None)
                    self.client.logout()

                if method == 'GET':
                    response = self.client.get('/api/bookings')
                elif method == 'POST':
                    response = self._post_booking()
                else:
                    response = self.client.delete('/api/bookings')

                expected_status = (
                    405 if method == 'DELETE'
                    else 200 if method == 'GET' and auth_state == 'valid'
                    else 201 if method == 'POST' and auth_state == 'valid'
                    else 401
                )
                self.assertEqual(response.status_code, expected_status)

    def test_rejects_booking_outside_operating_hours(self):
        response = self._post_booking(
            starts_at=(self.operating_interval.ends_at - timedelta(minutes=15)).isoformat(),
            ends_at=(self.operating_interval.ends_at + timedelta(minutes=15)).isoformat(),
        )

        self.assertEqual(response.status_code, 400)

    def test_rejects_existing_booking_overlap(self):
        Booking.objects.create(
            user=self.user,
            cabin=self.cabin,
            starts_at=self.starts_at,
            ends_at=self.ends_at,
        )

        response = self._post_booking()

        self.assertEqual(response.status_code, 409)

    def test_rejects_inactive_cabin(self):
        self.cabin.is_active = False
        self.cabin.save(update_fields=['is_active'])

        response = self._post_booking()

        self.assertEqual(response.status_code, 409)

    def test_rejects_cabin_under_maintenance(self):
        MaintenanceRequest.objects.create(
            cabin=self.cabin,
            reported_by=self.user,
            description='Cabin is under repair.',
        )

        response = self._post_booking()

        self.assertEqual(response.status_code, 409)
