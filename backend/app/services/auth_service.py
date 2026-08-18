"""Authentication business logic.

Owns the rules around registration and login. Raises domain-specific errors that
the API layer translates into HTTP responses, keeping HTTP concerns out of here.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.user import User
from app.repositories.user_repository import UserRepository


class EmailAlreadyRegisteredError(Exception):
    """Raised when attempting to register an email that already exists."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials do not match an active account."""


class AuthService:
    def __init__(self, session: Session) -> None:
        self._users = UserRepository(session)

    def register(
        self, *, email: str, password: str, full_name: str | None
    ) -> User:
        if self._users.get_by_email(email) is not None:
            raise EmailAlreadyRegisteredError(email)
        return self._users.create(
            email=email,
            hashed_password=hash_password(password),
            full_name=full_name,
        )

    def authenticate(self, *, email: str, password: str) -> User:
        user = self._users.get_by_email(email)
        # Verify against the stored hash even when the user is missing is not
        # necessary here; a simple check is fine and clearer. Timing side-channels
        # on account existence are out of scope for this internal tool.
        if user is None or not verify_password(password, user.hashed_password):
            raise InvalidCredentialsError(email)
        if not user.is_active:
            raise InvalidCredentialsError(email)
        return user
