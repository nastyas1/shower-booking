import os

os.environ['SECRET_KEY'] = 'bdd-test-only-secret-key-not-for-production'

from .settings import *  # noqa: F403

DATABASES = {  # noqa: F405
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    },
}
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
