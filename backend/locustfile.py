import itertools
import os
import time
from datetime import date, datetime, timedelta

from locust import HttpUser, between, task


SERVICE_DATE = os.getenv(
    'LOAD_TEST_DATE',
    (date.today() + timedelta(days=1)).isoformat(),
)
USERNAME = os.getenv('LOAD_TEST_USERNAME', '')
PASSWORD = os.getenv('LOAD_TEST_PASSWORD', '')
BOOKING_COUNTER = itertools.count()
CONTENTION_STARTS_AT = f'{SERVICE_DATE}T07:00:00+03:00'
CONTENTION_ENDS_AT = f'{SERVICE_DATE}T07:30:00+03:00'
CONTENTION_FIRE_AT = float(
    os.getenv('LOAD_TEST_FIRE_AT', str(time.time() + 10)),
)


def get_test_token(user):
    if not USERNAME or not PASSWORD:
        raise RuntimeError(
            'Set LOAD_TEST_USERNAME and LOAD_TEST_PASSWORD for booking tests.',
        )
    with user.client.post(
        '/api/auth/token/',
        json={'username': USERNAME, 'password': PASSWORD},
        name='/api/auth/token/',
        catch_response=True,
    ) as response:
        if response.status_code != 200:
            response.failure(f'Could not obtain test JWT: HTTP {response.status_code}')
            return False
        try:
            token = response.json()['access']
        except (ValueError, KeyError):
            response.failure('Token response does not contain an access token')
            return False
        user.client.headers.update({'Authorization': f'Bearer {token}'})
    return True


class ScheduleReader(HttpUser):
    wait_time = between(1, 2)

    @task
    def read_available_cabins(self):
        with self.client.get(
            '/api/cabins/available',
            params={'date': SERVICE_DATE},
            name='/api/cabins/available',
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f'Unexpected HTTP status: {response.status_code}')
                return

            try:
                payload = response.json()
            except ValueError:
                response.failure('Response is not valid JSON')
                return

            if (
                payload.get('date') != SERVICE_DATE
                or not isinstance(payload.get('cabins'), list)
            ):
                response.failure('Response does not match the schedule API contract')


class BookingWriter(HttpUser):
    wait_time = between(1, 2)

    def on_start(self):
        if not get_test_token(self):
            self.stop()
            return
        with self.client.get(
            '/api/cabins/available',
            params={'date': SERVICE_DATE},
            name='/api/cabins/available (booking setup)',
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(
                    f'Could not load test cabins: HTTP {response.status_code}',
                )
                self.stop()
                return
            self.cabin_ids = [
                cabin['id'] for cabin in response.json().get('cabins', [])
            ]
            if not self.cabin_ids:
                response.failure('No available cabins found for the load test')
                self.stop()

    @task
    def create_booking_for_unique_slot(self):
        if not getattr(self, 'cabin_ids', None):
            self.stop()
            return

        slot_number = next(BOOKING_COUNTER)
        cabin_id = self.cabin_ids[slot_number % len(self.cabin_ids)]
        day_offset, slot_in_day = divmod(
            slot_number // len(self.cabin_ids),
            88,
        )
        starts_at = datetime.fromisoformat(
            f'{SERVICE_DATE}T06:00:00+03:00',
        ) + timedelta(days=day_offset, minutes=slot_in_day * 15)
        ends_at = starts_at + timedelta(minutes=15)

        with self.client.post(
            '/api/bookings',
            json={
                'cabin_id': cabin_id,
                'starts_at': starts_at.isoformat(),
                'ends_at': ends_at.isoformat(),
            },
            name='/api/bookings (unique slot)',
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(
                    f'Expected HTTP 201 for a unique slot, got {response.status_code}',
                )
                return
            try:
                if not response.json().get('id'):
                    response.failure('Booking response does not contain an id')
                    return
            except ValueError:
                response.failure('Booking response is not valid JSON')


class SlotContender(HttpUser):
    wait_time = between(1, 2)

    def on_start(self):
        if not get_test_token(self):
            self.stop()
            return
        while time.time() < CONTENTION_FIRE_AT:
            time.sleep(min(0.1, CONTENTION_FIRE_AT - time.time()))
        self.submitted = False

    @task
    def contend_for_same_slot_once(self):
        if self.submitted:
            self.stop()
            return
        self.submitted = True
        with self.client.post(
            '/api/bookings',
            json={
                'cabin_id': int(os.getenv('LOAD_TEST_CABIN_ID', '1')),
                'starts_at': CONTENTION_STARTS_AT,
                'ends_at': CONTENTION_ENDS_AT,
            },
            name='/api/bookings (contended slot)',
            catch_response=True,
        ) as response:
            if response.status_code == 201:
                response.request_meta['name'] = '/api/bookings (contended slot) 201'
                response.success()
            elif response.status_code == 409:
                response.request_meta['name'] = '/api/bookings (contended slot) 409'
                response.success()
            else:
                response.failure(
                    f'Expected HTTP 201 or 409 for contention, '
                    f'got {response.status_code}',
                )
