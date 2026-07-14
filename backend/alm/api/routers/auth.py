"""Authentication endpoints (JWT fallback auth)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from alm.api.deps import get_current_user, get_db
from alm.api.schemas import AuthConfig, GoogleLoginRequest, Token, UserOut
from alm.config import get_settings
from alm.infrastructure.db.models import User
from alm.infrastructure.repositories import UserRepository
from alm.infrastructure.security import (
    create_access_token,
    verify_google_id_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
) -> Token:
    user = UserRepository(db).get_by_email(form_data.username)
    if user is None or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(subject=user.email, role=user.role)
    return Token(access_token=token, role=user.role)


@router.get("/config", response_model=AuthConfig)
def auth_config() -> AuthConfig:
    """Public front-end configuration: whether Google sign-in is available."""
    settings = get_settings()
    return AuthConfig(
        google_enabled=bool(settings.google_client_id),
        google_client_id=settings.google_client_id,
    )


@router.post("/google", response_model=Token)
def login_with_google(payload: GoogleLoginRequest, db: Session = Depends(get_db)) -> Token:
    """Sign in with a Google ID token; auto-provisions the user on first sign-in."""
    settings = get_settings()
    if not settings.google_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is not configured.",
        )
    try:
        claims = verify_google_id_token(payload.credential)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = UserRepository(db).get_or_create_google_user(
        email=claims["email"],
        full_name=claims.get("name"),
        picture=claims.get("picture"),
        default_role=settings.google_default_role,
    )
    token = create_access_token(subject=user.email, role=user.role)
    return Token(access_token=token, role=user.role)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user
