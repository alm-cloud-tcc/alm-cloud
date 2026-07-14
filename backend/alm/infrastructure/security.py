"""Authentication helpers: password hashing and JWT issuance/validation.

Implements JWT authentication (short-lived access tokens, secrets kept out of
source). Passwords are hashed with bcrypt.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt

from alm.config import get_settings


def _to_bytes(plain: str) -> bytes:
    # bcrypt operates on at most 72 bytes; truncating keeps behaviour well
    # defined for long passphrases without raising.
    return plain.encode("utf-8")[:72]


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(_to_bytes(plain), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str | None) -> bool:
    # Google-provisioned accounts have no local password (hashed is None).
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(_to_bytes(plain), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(subject: str, role: str, extra: dict | None = None) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict = {
        "sub": subject,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "iss": "alm",
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except JWTError as exc:  # pragma: no cover - exercised via API tests
        raise ValueError("Invalid or expired token") from exc


def verify_google_id_token(credential: str) -> dict:
    """Verify a Google ID token (GIS ``credential``) and return its claims.

    Uses ``google-auth`` to validate the signature, issuer and expiry, and that
    the audience matches our configured OAuth client ID. Requires a verified
    e-mail and, when ``google_allowed_domain`` is set, that the e-mail belongs to
    that domain. Raises ``ValueError`` on any failure (mapped to HTTP 401).
    """
    settings = get_settings()
    if not settings.google_client_id:
        raise ValueError("Google sign-in is not configured.")

    # Imported lazily so the dependency is only needed when Google sign-in is used.
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    try:
        claims = google_id_token.verify_oauth2_token(
            credential, google_requests.Request(), settings.google_client_id
        )
    except Exception as exc:  # pragma: no cover - network/validation dependent
        raise ValueError("Invalid Google credential.") from exc

    if not claims.get("email"):
        raise ValueError("Google credential has no e-mail.")
    if not claims.get("email_verified", False):
        raise ValueError("Google e-mail is not verified.")

    domain = settings.google_allowed_domain.strip()
    if domain and not str(claims["email"]).lower().endswith("@" + domain.lower()):
        raise ValueError("Google account domain is not allowed.")

    return {
        "email": claims["email"],
        "name": claims.get("name"),
        "sub": claims.get("sub"),
        "picture": claims.get("picture"),
    }
