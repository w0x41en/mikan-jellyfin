import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass

from app.core.config import Settings


@dataclass(frozen=True)
class SessionPrincipal:
    is_admin: bool = True


def verify_admin_password(password: str, settings: Settings) -> bool:
    if settings.admin_password_hash:
        return verify_password_hash(password, settings.admin_password_hash)
    return secrets.compare_digest(password, settings.admin_password)


def verify_password_hash(password: str, encoded_hash: str) -> bool:
    if encoded_hash.startswith("sha256:"):
        digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return secrets.compare_digest(digest, encoded_hash.removeprefix("sha256:"))

    if encoded_hash.startswith("pbkdf2_sha256$"):
        try:
            _, iterations_raw, salt, expected = encoded_hash.split("$", 3)
            iterations = int(iterations_raw)
        except ValueError:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        ).hex()
        return secrets.compare_digest(digest, expected)

    return False


def create_session_token(settings: Settings) -> str:
    issued_at = str(int(time.time()))
    signature = _sign(issued_at, settings.session_secret)
    return f"v1.{issued_at}.{signature}"


def verify_session_token(
    token: str | None, settings: Settings
) -> SessionPrincipal | None:
    if not token:
        return None
    try:
        version, issued_at_raw, signature = token.split(".", 2)
        issued_at = int(issued_at_raw)
    except ValueError:
        return None

    if version != "v1":
        return None
    if int(time.time()) - issued_at > settings.session_max_age_seconds:
        return None

    expected = _sign(issued_at_raw, settings.session_secret)
    if not hmac.compare_digest(signature, expected):
        return None
    return SessionPrincipal()


def _sign(value: str, secret: str) -> str:
    return hmac.new(
        secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256
    ).hexdigest()
