import hashlib
import hmac
import secrets
from typing import Any

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

API_KEY_PREFIX = "maccs_ak"
_PREFIX_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_token_hash(raw_token: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_token(raw_token), expected_hash)


def generate_session_token() -> tuple[str, str]:
    """Return (plaintext_token, sha256_hash)."""
    raw = f"maccs_s_{secrets.token_urlsafe(32)}"
    return raw, hash_token(raw)


def generate_agent_api_key() -> tuple[str, str, str]:
    """Return (plaintext_key, key_prefix, sha256_hash).

    Format: maccs_ak_<12-char-prefix>_<secret>
    """
    prefix = "".join(secrets.choice(_PREFIX_CHARS) for _ in range(12))
    secret = secrets.token_urlsafe(32)
    plaintext = f"{API_KEY_PREFIX}_{prefix}_{secret}"
    return plaintext, prefix, hash_token(plaintext)


def parse_agent_api_key_prefix(raw_key: str) -> str | None:
    """Extract lookup prefix if key matches maccs_ak_<12-char-prefix>_<secret>."""
    parts = raw_key.split("_", 3)
    if len(parts) != 4:
        return None
    if f"{parts[0]}_{parts[1]}" != API_KEY_PREFIX:
        return None
    prefix, secret = parts[2], parts[3]
    if len(prefix) != 12 or not all(ch in _PREFIX_CHARS for ch in prefix):
        return None
    if len(secret) < 16:
        return None
    return prefix


def _state_serializer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key=secret, salt="maccs-oauth-state-v1")


def sign_oauth_state(secret: str, payload: dict[str, Any]) -> str:
    return _state_serializer(secret).dumps(payload)


def verify_oauth_state(
    secret: str, state: str, max_age_seconds: int = 600
) -> dict[str, Any] | None:
    try:
        data = _state_serializer(secret).loads(state, max_age=max_age_seconds)
    except (BadSignature, SignatureExpired):
        return None
    return data if isinstance(data, dict) else None
