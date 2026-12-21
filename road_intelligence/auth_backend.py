import uuid

from django.contrib.auth.hashers import check_password, make_password
from django.db import connection

from .models import UserIdentity

_DUMMY_PASSWORD_HASH = make_password("safe-road-invalid-user-placeholder")


def _user_from_row(row):
    if row is None:
        return None
    return UserIdentity(
        id=row[0],
        email=row[1],
        phone=row[2],
        password_hash=row[3],
        full_name=row[4],
        is_active=row[5],
    )


class UserIdentityBackend:
    """Authenticate UserIdentity records through narrowly scoped DB functions."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = username or kwargs.get("identifier") or kwargs.get("email") or kwargs.get("phone")
        if not isinstance(identifier, str) or not identifier.strip() or not isinstance(password, str):
            if isinstance(password, str):
                check_password(password, _DUMMY_PASSWORD_HASH)
            return None

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, email, phone, password_hash, full_name, is_active "
                "FROM app_private.auth_lookup_user(%s)",
                [identifier.strip()],
            )
            user = _user_from_row(cursor.fetchone())

        if user is None or not user.is_active or not user.password_hash:
            check_password(password, _DUMMY_PASSWORD_HASH)
            return None
        if not check_password(password, user.password_hash):
            return None
        return user

    def get_user(self, user_id):
        try:
            normalized_id = uuid.UUID(str(user_id))
        except (AttributeError, TypeError, ValueError):
            return None
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, email, phone, password_hash, full_name, is_active "
                "FROM app_private.auth_lookup_user_by_id(%s)",
                [str(normalized_id)],
            )
            return _user_from_row(cursor.fetchone())
