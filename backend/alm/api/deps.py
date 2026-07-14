"""FastAPI dependencies: DB session, current user, role-based authorization."""

from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from alm.config import get_settings
from alm.infrastructure.db.models import User
from alm.infrastructure.db.session import get_session
from alm.infrastructure.repositories import UserRepository
from alm.infrastructure.security import decode_token

settings = get_settings()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_v1_prefix}/auth/login")

# Role hierarchy used for coarse RBAC.
ROLE_LEVELS = {"viewer": 0, "analyst": 1, "risk_manager": 2, "admin": 3}


def get_db() -> Session:  # pragma: no cover - thin wrapper
    yield from get_session()


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
    except ValueError:
        raise credentials_error
    email = payload.get("sub")
    if not email:
        raise credentials_error
    user = UserRepository(db).get_by_email(email)
    if user is None or not user.is_active:
        raise credentials_error
    return user


def require_role(min_role: str):
    """Dependency factory enforcing a minimum role level."""

    required = ROLE_LEVELS[min_role]

    def checker(user: User = Depends(get_current_user)) -> User:
        if ROLE_LEVELS.get(user.role, 0) < required:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role '{min_role}' or higher.",
            )
        return user

    return checker
