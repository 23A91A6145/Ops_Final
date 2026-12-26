from __future__ import annotations

from pathlib import Path

import pytest

from ops.auth.service import AuthError, AuthStore


def _store(tmp_path: Path, now: list[float]) -> AuthStore:
    return AuthStore(
        tmp_path / "auth.db",
        iterations=1000,
        max_failures=3,
        failure_window_seconds=60.0,
        lockout_seconds=30.0,
        min_password_length=10,
        clock=lambda: now[0],
    )


def test_signup_login_session_and_password_reset(tmp_path: Path) -> None:
    now = [1000.0]
    store = _store(tmp_path, now)
    assert not store.has_users()

    user = store.create_user("Admin@Example.com", "correct horse battery", is_admin=True)
    assert user.email == "admin@example.com"
    assert store.has_users()
    assert store.user_count() == 1

    with pytest.raises(AuthError) as duplicate:
        store.create_user("admin@example.com", "another long password")
    assert duplicate.value.code == "account_exists"
    assert duplicate.value.status_code == 409

    with pytest.raises(AuthError) as weak:
        store.create_user("weak@example.com", "short")
    assert weak.value.code == "weak_password"

    authenticated = store.authenticate("ADMIN@example.com", "correct horse battery")
    assert authenticated.id == user.id

    grant = store.create_session(authenticated, ttl_seconds=60.0)
    session = store.resolve_session(grant.token)
    assert session is not None
    assert session.user.email == "admin@example.com"
    assert AuthStore.csrf_matches(session, grant.csrf)
    assert not AuthStore.csrf_matches(session, "wrong")

    reset = store.set_password("admin@example.com", "another good password")
    assert reset.id == user.id
    assert store.resolve_session(grant.token) is None
    with pytest.raises(AuthError):
        store.authenticate("admin@example.com", "correct horse battery")
    assert store.authenticate("admin@example.com", "another good password").id == user.id


def test_lockout_after_repeated_failures(tmp_path: Path) -> None:
    now = [2000.0]
    store = _store(tmp_path, now)
    store.create_user("locked@example.com", "correct horse battery")
    for _ in range(2):
        with pytest.raises(AuthError) as failure:
            store.authenticate("locked@example.com", "wrong password")
        assert failure.value.code == "invalid_credentials"

    with pytest.raises(AuthError) as locked:
        store.authenticate("locked@example.com", "wrong password")
    assert locked.value.code == "locked"
    assert locked.value.status_code == 423

    for _ in range(2):
        with pytest.raises(AuthError) as unknown_failure:
            store.authenticate("missing@example.com", "wrong password")
        assert unknown_failure.value.code == "invalid_credentials"
    with pytest.raises(AuthError) as unknown_locked:
        store.authenticate("missing@example.com", "wrong password")
    assert unknown_locked.value.code == "locked"
    assert unknown_locked.value.status_code == 423

    now[0] += 31
    assert store.authenticate("locked@example.com", "correct horse battery").email == (
        "locked@example.com"
    )


def test_onboarding_and_settings_merge_without_secrets(tmp_path: Path) -> None:
    now = [3000.0]
    store = _store(tmp_path, now)
    assert store.onboarding()["completed"] is False
    updated = store.update_onboarding({"mode": "ask_before_paid", "completed": True})
    assert updated["mode"] == "ask_before_paid"
    assert updated["completed"] is True
    assert store.onboarding()["provider"] is None

    settings = store.update_settings({"theme": "light", "daily_cap_usd": 2.5})
    assert settings["theme"] == "light"
    assert settings["daily_cap_usd"] == 2.5
    assert "api_key" not in settings


def test_account_survives_store_reopen(tmp_path: Path) -> None:
    now = [4000.0]
    first = _store(tmp_path, now)
    first.create_user("persist@example.com", "correct horse battery", is_admin=True)
    user = first.authenticate("persist@example.com", "correct horse battery")
    grant = first.create_session(user, ttl_seconds=60.0)

    reopened = _store(tmp_path, now)
    assert reopened.has_users()
    assert reopened.resolve_session(grant.token) is not None
    assert reopened.authenticate("persist@example.com", "correct horse battery").email == (
        "persist@example.com"
    )
