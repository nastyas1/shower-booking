from functools import wraps

from django.contrib.auth.models import AnonymousUser
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken


def csrf_exempt_for_jwt(view):
    session_view = csrf_protect(view)

    @csrf_exempt
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.headers.get('Authorization') is not None:
            return view(request, *args, **kwargs)
        return session_view(request, *args, **kwargs)

    return wrapped


def get_api_user(request):
    authentication = JWTAuthentication()
    header = authentication.get_header(request)
    if header is None:
        user = getattr(request, 'user', AnonymousUser())
        return user if user.is_authenticated else None

    raw_token = authentication.get_raw_token(header)
    if raw_token is None:
        return None

    try:
        token = authentication.get_validated_token(raw_token)
        return authentication.get_user(token)
    except (AuthenticationFailed, InvalidToken):
        return None
