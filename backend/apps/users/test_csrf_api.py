import json
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpRequest
from django.middleware.csrf import get_token
from django.test import Client, TestCase
from rest_framework_simplejwt.tokens import RefreshToken

from apps.bookings.models import Booking
from apps.bookings.services.availability import get_operating_interval
from apps.cabins.models import Cabin


class JwtAndSessionCsrfApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='csrf-api-user',
            password='test-password',
        )
        self.cabin = Cabin.objects.create(number='CSRF-01')
        self.starts_at = (
            get_operating_interval(date.today() + timedelta(days=30)).starts_at
            + timedelta(hours=1)
        )

    def _booking_payload(self):
        return {
            'cabin_id': self.cabin.pk,
            'starts_at': self.starts_at.isoformat(),
            'ends_at': (self.starts_at + timedelta(minutes=30)).isoformat(),
        }

    def _send_mutations(self, client):
        booking = Booking.objects.create(
            user=self.user,
            cabin=self.cabin,
            starts_at=self.starts_at + timedelta(hours=2),
            ends_at=self.starts_at + timedelta(hours=2, minutes=30),
        )
        responses = [
            client.post(
                '/api/bookings',
                data=json.dumps(self._booking_payload()),
                content_type='application/json',
            ),
            client.post(
                '/api/maintenance',
                data=json.dumps({
                    'cabin_id': self.cabin.pk,
                    'description': 'The shower is leaking.',
                }),
                content_type='application/json',
            ),
            client.delete(f'/api/bookings/{booking.pk}'),
        ]
        return responses

    def test_public_registration_does_not_require_csrf_cookie(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(
            '/api/auth/register/',
            data=json.dumps({
                'username': 'csrf-register-user',
                'email': 'csrf-register@example.com',
                'password': 'Strong-password-for-api-tests-2026!',
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()['access'])

    def test_jwt_mutations_do_not_require_csrf_cookie(self):
        client = Client(enforce_csrf_checks=True)
        access_token = str(RefreshToken.for_user(self.user).access_token)
        client.defaults['HTTP_AUTHORIZATION'] = f'Bearer {access_token}'

        responses = self._send_mutations(client)

        self.assertEqual(
            [response.status_code for response in responses],
            [201, 201, 204],
        )

    def test_session_mutations_require_csrf_cookie_and_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        responses = self._send_mutations(client)

        self.assertEqual(
            [response.status_code for response in responses],
            [403, 403, 403],
        )

    def test_session_mutations_succeed_with_valid_csrf_cookie_and_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        csrf_request = HttpRequest()
        csrf_token = get_token(csrf_request)
        client.cookies[settings.CSRF_COOKIE_NAME] = csrf_request.META['CSRF_COOKIE']
        client.defaults['HTTP_X_CSRFTOKEN'] = csrf_token

        responses = self._send_mutations(client)

        self.assertEqual(
            [response.status_code for response in responses],
            [201, 201, 204],
        )

    def test_invalid_bearer_does_not_fall_back_to_session_auth(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        client.defaults['HTTP_AUTHORIZATION'] = 'Bearer invalid-token'

        response = client.post(
            '/api/maintenance',
            data=json.dumps({
                'cabin_id': self.cabin.pk,
                'description': 'The shower is leaking.',
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 401)
