import json
from datetime import date, timedelta

from behave import given, then, when


def _create_customer(username):
    from django.contrib.auth import get_user_model

    return get_user_model().objects.create_user(username=username)


def _authorize_customer(context, user):
    from rest_framework_simplejwt.tokens import RefreshToken

    token = RefreshToken.for_user(user).access_token
    context.client.defaults['HTTP_AUTHORIZATION'] = f'Bearer {token}'


def _prepare_slot(context):
    from apps.bookings.services.availability import get_operating_interval

    context.service_date = date.today() + timedelta(days=30)
    interval = get_operating_interval(context.service_date)
    context.starts_at = interval.starts_at + timedelta(hours=1)
    context.ends_at = context.starts_at + timedelta(minutes=30)


def _create_booking(context, user, duration_minutes=30):
    from apps.bookings.models import Booking

    return Booking.objects.create(
        user=user,
        cabin=context.cabin,
        starts_at=context.starts_at,
        ends_at=context.starts_at + timedelta(minutes=duration_minutes),
    )


@given('an authenticated customer')
def an_authenticated_customer(context):
    context.customer = _create_customer('bdd-customer')
    _authorize_customer(context, context.customer)


@given('an active cabin')
def an_active_cabin(context):
    from apps.cabins.models import Cabin

    context.cabin = Cabin.objects.create(number='BDD-01', is_active=True)


@given('a future 30-minute slot')
def a_future_30_minute_slot(context):
    _prepare_slot(context)


@given('another customer has booked the selected slot')
def another_customer_has_booked_the_selected_slot(context):
    other_customer = _create_customer('bdd-other-customer')
    context.booking = _create_booking(context, other_customer)


@given('the customer owns a booking')
def the_customer_owns_a_booking(context):
    _prepare_slot(context)
    context.booking = _create_booking(context, context.customer)


@given("another customer owns a booking")
def another_customer_owns_a_booking(context):
    _prepare_slot(context)
    other_customer = _create_customer('bdd-booking-owner')
    context.booking = _create_booking(context, other_customer)


@given('the cabin has an open maintenance request')
def the_cabin_has_an_open_maintenance_request(context):
    from apps.maintenance.models import MaintenanceRequest

    _prepare_slot(context)
    context.maintenance_request = MaintenanceRequest.objects.create(
        cabin=context.cabin,
        reported_by=context.customer,
        description='BDD test maintenance request.',
    )


@when('the customer submits a booking for the selected slot')
def customer_submits_selected_slot(context):
    context.response = context.client.post(
        '/api/bookings',
        data=json.dumps({
            'cabin_id': context.cabin.pk,
            'starts_at': context.starts_at.isoformat(),
            'ends_at': context.ends_at.isoformat(),
        }),
        content_type='application/json',
    )


@when('the customer submits a booking for {duration:d} minutes')
def customer_submits_booking_duration(context, duration):
    context.response = context.client.post(
        '/api/bookings',
        data=json.dumps({
            'cabin_id': context.cabin.pk,
            'starts_at': context.starts_at.isoformat(),
            'ends_at': (
                context.starts_at + timedelta(minutes=duration)
            ).isoformat(),
        }),
        content_type='application/json',
    )


@when('the customer cancels the booking')
def customer_cancels_the_booking(context):
    context.response = context.client.delete(
        f'/api/bookings/{context.booking.pk}',
    )


@when('the customer reports a cabin issue')
def customer_reports_a_cabin_issue(context):
    _prepare_slot(context)
    context.response = context.client.post(
        '/api/maintenance',
        data=json.dumps({
            'cabin_id': context.cabin.pk,
            'description': 'BDD test: cabin requires maintenance.',
        }),
        content_type='application/json',
    )
    if context.response.status_code == 201:
        from apps.maintenance.models import MaintenanceRequest

        context.maintenance_request = MaintenanceRequest.objects.get(
            pk=context.response.json()['id'],
        )


@when('an administrator resolves the maintenance request')
def administrator_resolves_the_maintenance_request(context):
    from django.contrib.auth import get_user_model
    from django.test import Client
    from django.urls import reverse

    admin = get_user_model().objects.create_superuser(
        username='bdd-admin',
        email='bdd-admin@example.com',
        password='bdd-test-password',
    )
    admin_client = Client()
    admin_client.force_login(admin)
    context.response = admin_client.post(
        reverse('admin:maintenance_maintenancerequest_changelist'),
        {
            'action': 'resolve_requests',
            '_selected_action': [str(context.maintenance_request.pk)],
        },
    )


@then('the API returns status {status:d}')
def api_returns_expected_status(context, status):
    assert context.response.status_code == status


@then("the customer's booking list contains the new booking")
def customer_booking_list_contains_new_booking(context):
    from apps.bookings.models import Booking

    response = context.client.get('/api/bookings')
    assert response.status_code == 200
    bookings = response.json()['bookings']
    assert len(bookings) == 1
    assert bookings[0]['id'] == Booking.objects.get().pk


@then('the existing booking is the only booking')
def existing_booking_is_only_booking(context):
    from apps.bookings.models import Booking

    assert Booking.objects.count() == 1
    assert Booking.objects.get().pk == context.booking.pk


@then('the booking count is {count:d}')
def booking_count_is(context, count):
    from apps.bookings.models import Booking

    assert Booking.objects.count() == count


@then('the booking no longer exists')
def booking_no_longer_exists(context):
    from apps.bookings.models import Booking

    assert not Booking.objects.filter(pk=context.booking.pk).exists()


@then('the booking still exists')
def booking_still_exists(context):
    from apps.bookings.models import Booking

    assert Booking.objects.filter(pk=context.booking.pk).exists()


@then('the cabin is not available for the selected date')
def cabin_is_not_available(context):
    response = context.client.get(
        '/api/cabins/available',
        {'date': context.service_date.isoformat()},
    )
    assert response.status_code == 200
    assert all(
        item['id'] != context.cabin.pk
        for item in response.json()['cabins']
    )


@then('the maintenance request is resolved')
def maintenance_request_is_resolved(context):
    from apps.maintenance.models import MaintenanceRequest

    context.maintenance_request.refresh_from_db()
    assert context.response.status_code == 302
    assert (
        context.maintenance_request.status
        == MaintenanceRequest.Status.RESOLVED
    )


@then('the cabin is available for the selected date')
def cabin_is_available(context):
    response = context.client.get(
        '/api/cabins/available',
        {'date': context.service_date.isoformat()},
    )
    assert response.status_code == 200
    assert any(
        item['id'] == context.cabin.pk
        for item in response.json()['cabins']
    )
