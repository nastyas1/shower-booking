import os


def before_all(context):
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.test_settings'

    import django

    django.setup()

    from django.test.runner import DiscoverRunner

    context.test_runner = DiscoverRunner(verbosity=0, interactive=False)
    context.test_runner.setup_test_environment()
    context.old_database_config = context.test_runner.setup_databases()


def before_scenario(context, scenario):
    from django.core.management import call_command
    from django.test import Client

    call_command('flush', verbosity=0, interactive=False)
    context.client = Client()
    context.response = None


def after_all(context):
    if not hasattr(context, 'test_runner'):
        return

    try:
        context.test_runner.teardown_databases(context.old_database_config)
    finally:
        context.test_runner.teardown_test_environment()
