from datetime import date, timedelta
from itertools import product

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.bookings.models import Booking
from apps.bookings.services.availability import get_operating_interval
from apps.cabins.models import Cabin


class CancelBookingApiTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username='cancel-user')
        self.other_user = user_model.objects.create_user(username='other-cancel-user')
        self.cabin = Cabin.objects.create(number='CANCEL-01')
        starts_at = (
            get_operating_interval(date.today() + timedelta(days=30)).starts_at
            + timedelta(hours=1)
        )
        self.booking = Booking.objects.create(
            user=self.user,
            cabin=self.cabin,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(minutes=30),
        )
        self.client.defaults['HTTP_AUTHORIZATION'] = (
            f'Bearer {RefreshToken.for_user(self.user).access_token}'
        )

    def test_owner_can_cancel_booking_and_receives_empty_204_response(self):
        response = self.client.delete(f'/api/bookings/{self.booking.pk}')

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b'')
        self.assertFalse(Booking.objects.filter(pk=self.booking.pk).exists())
        self.assertEqual(self.client.get('/api/bookings').json(), {'bookings': []})

    def test_cannot_cancel_another_users_booking(self):
        self.booking.user = self.other_user
        self.booking.save(update_fields=['user'])

        response = self.client.delete(f'/api/bookings/{self.booking.pk}')

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Booking.objects.filter(pk=self.booking.pk).exists())

    def test_returns_not_found_for_unknown_booking(self):
        response = self.client.delete('/api/bookings/999999')

        self.assertEqual(response.status_code, 404)

    def test_requires_authentication(self):
        self.client.defaults.pop('HTTP_AUTHORIZATION', None)

        response = self.client.delete(f'/api/bookings/{self.booking.pk}')

        self.assertEqual(response.status_code, 401)
        self.assertTrue(Booking.objects.filter(pk=self.booking.pk).exists())

    def test_rejects_invalid_bearer_token(self):
        self.client.defaults['HTTP_AUTHORIZATION'] = 'Bearer invalid-token'

        response = self.client.delete(f'/api/bookings/{self.booking.pk}')

        self.assertEqual(response.status_code, 401)
        self.assertTrue(Booking.objects.filter(pk=self.booking.pk).exists())

    def test_rejects_non_delete_methods(self):
        response = self.client.post(f'/api/bookings/{self.booking.pk}')

        self.assertEqual(response.status_code, 405)
        self.assertTrue(Booking.objects.filter(pk=self.booking.pk).exists())

    def test_exhaustive_finite_cancellation_outcomes(self):
        valid_token = str(RefreshToken.for_user(self.user).access_token)
        expired_token = AccessToken.for_user(self.user)
        expired_token.set_exp(lifetime=-timedelta(days=1))
        expired_token = str(expired_token)
        auth_states = ('valid', 'invalid', 'expired', 'missing')
        ownership_states = ('owner', 'other', 'missing')
        methods = ('DELETE', 'GET', 'POST')

        for auth_state, ownership, method in product(
            auth_states,
            ownership_states,
            methods,
        ):
            with self.subTest(
                auth=auth_state,
                ownership=ownership,
                method=method,
            ):
                Booking.objects.all().delete()
                booking_id = 999999
                if ownership != 'missing':
                    booking_user = (
                        self.user if ownership == 'owner' else self.other_user
                    )
                    booking = Booking.objects.create(
                        user=booking_user,
                        cabin=self.cabin,
                        starts_at=self.booking.starts_at,
                        ends_at=self.booking.ends_at,
                    )
                    booking_id = booking.pk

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

                url = f'/api/bookings/{booking_id}'
                response = {
                    'DELETE': self.client.delete,
                    'GET': self.client.get,
                    'POST': self.client.post,
                }[method](url)

                if method != 'DELETE':
                    expected_status = 405
                elif auth_state != 'valid':
                    expected_status = 401
                elif ownership == 'owner':
                    expected_status = 204
                else:
                    expected_status = 404
                self.assertEqual(response.status_code, expected_status)

                if ownership == 'owner' and not (
                    auth_state == 'valid' and method == 'DELETE'
                ):
                    self.assertTrue(Booking.objects.filter(pk=booking_id).exists())
