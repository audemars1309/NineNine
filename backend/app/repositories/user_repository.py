"""Data-access layer for User entities.

Repositories isolate SQLAlchemy queries from business logic so services never
build queries directly. This keeps persistence swappable and easy to test.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self._session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.lower())
        return self._session.execute(stmt).scalar_one_or_none()

    def create(
        self, *, email: str, hashed_password: str, full_name: str | None
    ) -> User:
        user = User(
            email=email.lower(),
            hashed_password=hashed_password,
            full_name=full_name,
        )
        self._session.add(user)
        # Flush (not commit) so the id is populated while the caller's
        # transaction stays open; get_db commits at request end.
        self._session.flush()
        return user
