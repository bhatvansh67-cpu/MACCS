import pytest
from app.core.config import Settings
from app.core.security import (
    generate_agent_api_key,
    parse_agent_api_key_prefix,
    sign_oauth_state,
    verify_oauth_state,
    verify_token_hash,
)
from app.scripts.seed_dev import assert_seed_allowed
from pydantic import ValidationError


def test_production_refuses_dev_seed() -> None:
    with pytest.raises(ValidationError, match="MACCS_DEV_SEED=true is forbidden"):
        Settings(
            env="production",
            maccs_dev_seed=True,
            session_secret="a" * 40,
            cookie_secure=True,
        )


def test_production_requires_strong_secret_and_secure_cookie() -> None:
    with pytest.raises(ValidationError, match="SESSION_SECRET"):
        Settings(env="production", session_secret="too-short", cookie_secure=True)
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(env="production", session_secret="a" * 40, cookie_secure=False)


def test_seed_guard_refuses_without_opt_in_and_in_prod() -> None:
    with pytest.raises(RuntimeError, match="MACCS_DEV_SEED=true"):
        assert_seed_allowed(Settings(env="development", maccs_dev_seed=False))
    # Bypass Settings validation via model_construct to verify defense-in-depth inside seed script.
    fake_prod = Settings.model_construct(env="production", maccs_dev_seed=True)
    with pytest.raises(RuntimeError, match="strictly forbidden"):
        assert_seed_allowed(fake_prod)


def test_agent_api_key_format_and_verification() -> None:
    plaintext, prefix, key_hash = generate_agent_api_key()
    assert plaintext.startswith(f"maccs_ak_{prefix}_")
    assert parse_agent_api_key_prefix(plaintext) == prefix
    assert verify_token_hash(plaintext, key_hash)
    assert not verify_token_hash(plaintext + "tamper", key_hash)
    assert parse_agent_api_key_prefix("bad_key_format") is None


def test_oauth_state_roundtrip_and_tamper_rejection() -> None:
    secret = "s" * 32
    state = sign_oauth_state(secret, {"nonce": "abc123"})
    assert verify_oauth_state(secret, state) == {"nonce": "abc123"}
    assert verify_oauth_state("x" * 32, state) is None
    assert verify_oauth_state(secret, state + "tamper") is None
