from datetime import timedelta
import uuid

from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from django.contrib.auth.models import AnonymousUser
from django.db import connection, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from .auth_backend import UserIdentityBackend


class TrustedActorContextMiddleware:
    """Validate the server-side Django session, then establish transaction-local DB identity."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.backend = UserIdentityBackend()

    def __call__(self, request):
        if request.path_info == "/health/live/":
            request.user = AnonymousUser()
            return self.get_response(request)

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL ROLE saferoad_app")

            request.user = self._load_user(request)
            if getattr(request.user, "is_authenticated", False):
                expires_at = timezone.now() + timedelta(minutes=5)
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT app_private.establish_trusted_actor(%s, %s, %s)",
                        [str(request.user.pk), str(uuid.uuid4()), expires_at],
                    )
            response = self.get_response(request)
        return response

    def _load_user(self, request):
        user_id = request.session.get(SESSION_KEY)
        backend_path = request.session.get(BACKEND_SESSION_KEY)
        session_hash = request.session.get(HASH_SESSION_KEY)

        if not user_id:
            return AnonymousUser()
        if backend_path not in settings.AUTHENTICATION_BACKENDS or not session_hash:
            request.session.flush()
            return AnonymousUser()

        user = self.backend.get_user(user_id)
        if user is None:
            request.session.flush()
            return AnonymousUser()
        if not constant_time_compare(session_hash, user.get_session_auth_hash()):
            request.session.flush()
            return AnonymousUser()
        return user
