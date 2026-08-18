"""Authentication endpoints: register, login, logout, current user."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserPublic,
)
from app.schemas.common import ApiResponse
from app.services.auth_service import (
    AuthService,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=ApiResponse[UserPublic],
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest, db: Session = Depends(get_db)
) -> ApiResponse[UserPublic]:
    """Create a new user account."""
    try:
        user = AuthService(db).register(
            email=payload.email,
            password=payload.password,
            full_name=payload.full_name,
        )
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    return ApiResponse(
        message="Account created successfully.",
        data=UserPublic.model_validate(user),
    )


@router.post("/login", response_model=ApiResponse[TokenResponse])
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> ApiResponse[TokenResponse]:
    """Authenticate and return a JWT access token."""
    try:
        user = AuthService(db).authenticate(
            email=payload.email, password=payload.password
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        ) from exc

    token = create_access_token(subject=str(user.id))
    return ApiResponse(
        message="Login successful.",
        data=TokenResponse(
            access_token=token,
            expires_in_minutes=settings.access_token_expire_minutes,
        ),
    )


@router.post("/logout", response_model=ApiResponse[dict])
def logout(_: User = Depends(get_current_user)) -> ApiResponse[dict]:
    """Log out the current user.

    Tokens are stateless JWTs, so logout is a client-side concern (discard the
    token). This endpoint confirms the caller is authenticated and exists as the
    integration point for server-side token revocation in a later phase.
    """
    return ApiResponse(message="Logged out.", data={"revoked": False})


@router.get("/me", response_model=ApiResponse[UserPublic])
def me(current_user: User = Depends(get_current_user)) -> ApiResponse[UserPublic]:
    """Return the authenticated user's profile."""
    return ApiResponse(message="ok", data=UserPublic.model_validate(current_user))
