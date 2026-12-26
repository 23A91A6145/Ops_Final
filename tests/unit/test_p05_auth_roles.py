from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from ops.auth.service import AuthError, AuthStore
from ops.gateway.state import GatewayState

PASSWORD = "correct horse battery staple"
NEW_PASSWORD = "another correct battery staple"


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


def test_workspace_roles_and_isolation(tmp_path: Path) -> None:
    now = [1000.0]
    store = _store(tmp_path, now)
    owner = store.create_user("owner@example.com", PASSWORD)
    assert owner.role == "owner"
    assert owner.is_admin is True
    workspace = owner.workspace_id

    developer = store.create_user("dev@example.com", PASSWORD, role="developer")
    assert developer.workspace_id == workspace
    assert developer.role == "developer"
    assert {member.email: member.role for member in store.members(workspace)} == {
        "owner@example.com": "owner",
        "dev@example.com": "developer",
    }

    with pytest.raises(AuthError) as forbidden:
        store.set_member_role(developer, owner.id, "viewer")
    assert forbidden.value.code == "forbidden"

    promoted = store.set_member_role(owner, developer.id, "admin")
    assert promoted.role == "admin"
    session = store.create_session(promoted, ttl_seconds=60.0)
    resolved = store.resolve_session(session.token)
    assert resolved is not None
    assert resolved.user.role == "admin"

    with pytest.raises(AuthError) as last_owner:
        store.set_member_role(owner, owner.id, "admin")
    assert last_owner.value.code == "last_owner"

    other_workspace = store.create_workspace("Other workspace")
    stranger = store.create_user(
        "stranger@example.com", PASSWORD, role="owner", workspace_id=other_workspace
    )
    assert stranger.workspace_id == other_workspace
    store.update_settings({"theme": "light"}, workspace)
    store.update_settings({"theme": "dark"}, other_workspace)
    assert store.settings(workspace)["theme"] == "light"
    assert store.settings(other_workspace)["theme"] == "dark"

    store.record_audit(workspace, owner.id, "workspace.checked", target=owner.id)
    actions = {event["action"] for event in store.audit_events(workspace)}
    assert "workspace.checked" in actions
    assert {event["action"] for event in store.audit_events(other_workspace)} == {"account.created"}
    assert {member.email for member in store.members(other_workspace)} == {"stranger@example.com"}


def test_login_rehashes_weak_password_and_rejects_invalid_emails(tmp_path: Path) -> None:
    now = [3000.0]
    legacy = AuthStore(
        tmp_path / "auth.db",
        iterations=1,
        max_failures=3,
        failure_window_seconds=60.0,
        lockout_seconds=30.0,
        min_password_length=10,
        clock=lambda: now[0],
    )
    user = legacy.create_user("rehash@example.com", PASSWORD)
    store = _store(tmp_path, now)
    assert store.authenticate("rehash@example.com", PASSWORD).id == user.id
    with store._connect() as conn:
        row = conn.execute("SELECT iterations FROM users WHERE id = ?", (user.id,)).fetchone()
    assert int(row["iterations"]) == store.iterations
    for email in ("bad", "a@b", "a@@b.com", "a b@example.com"):
        with pytest.raises(AuthError) as invalid:
            store.authenticate(email, PASSWORD)
        assert invalid.value.code == "invalid_email"


def test_tokens_are_single_use_and_expire(tmp_path: Path) -> None:
    now = [2000.0]
    store = _store(tmp_path, now)
    user = store.create_user("verify@example.com", PASSWORD)
    token, expires_at = store.issue_token("verify@example.com", "email_verify", ttl_seconds=30.0)
    assert expires_at == now[0] + 30.0

    verified = store.verify_email(token)
    assert verified.email_verified is True
    with pytest.raises(AuthError) as reused:
        store.verify_email(token)
    assert reused.value.code == "token_used"

    reset_token, _ = store.issue_token("verify@example.com", "password_reset", ttl_seconds=30.0)
    now[0] += 31
    with pytest.raises(AuthError) as expired:
        store.reset_password_with_token(reset_token, NEW_PASSWORD)
    assert expired.value.code == "token_expired"

    session = store.create_session(user, ttl_seconds=60.0)
    reset_token, _ = store.issue_token("verify@example.com", "password_reset", ttl_seconds=30.0)
    reset_user = store.reset_password_with_token(reset_token, NEW_PASSWORD)
    assert reset_user.id == user.id
    assert store.resolve_session(session.token) is None
    with pytest.raises(AuthError):
        store.authenticate("verify@example.com", PASSWORD)
    assert store.authenticate("verify@example.com", NEW_PASSWORD).id == user.id


def test_reset_tokens_are_revoked_on_issue_and_successful_reset(tmp_path: Path) -> None:
    now = [2500.0]
    store = _store(tmp_path, now)
    user = store.create_user("reset@example.com", PASSWORD)

    first, _ = store.issue_token("reset@example.com", "password_reset", ttl_seconds=60.0)
    second, _ = store.issue_token("reset@example.com", "password_reset", ttl_seconds=60.0)
    with pytest.raises(AuthError) as replaced:
        store.consume_token(first, "password_reset")
    assert replaced.value.code == "token_invalid"

    with pytest.raises(AuthError) as weak:
        store.reset_password_with_token(second, "short")
    assert weak.value.code == "weak_password"
    reset = store.reset_password_with_token(second, NEW_PASSWORD)
    assert reset.id == user.id

    third, _ = store.issue_token("reset@example.com", "password_reset", ttl_seconds=60.0)
    store.set_password("reset@example.com", PASSWORD)
    with pytest.raises(AuthError) as revoked:
        store.consume_token(third, "password_reset")
    assert revoked.value.code == "token_invalid"


def test_account_deletion_removes_sessions_and_scoped_data(tmp_path: Path) -> None:
    now = [3000.0]
    store = _store(tmp_path, now)
    owner = store.create_user("solo@example.com", PASSWORD)
    workspace = owner.workspace_id
    store.update_settings({"theme": "light"}, workspace)
    token, _ = store.issue_token("solo@example.com", "email_verify", ttl_seconds=60.0)
    session = store.create_session(owner, ttl_seconds=60.0)

    store.delete_account(owner)
    assert store.user_count() == 0
    assert store.resolve_session(session.token) is None
    assert store.settings(workspace) == store.settings(store.default_workspace_id())
    with pytest.raises(AuthError):
        store.consume_token(token, "email_verify")
    assert store.has_users() is False
    deleted = store.deletion_events(workspace)
    assert [event["email"] for event in deleted] == ["solo@example.com"]
    assert deleted[0]["metadata"]["workspace_deleted"] is True

    keeper = store.create_user("keeper@example.com", PASSWORD)
    member = store.create_user("member@example.com", PASSWORD, role="developer")
    with pytest.raises(AuthError) as blocked:
        store.delete_account(keeper)
    assert blocked.value.code == "owner_has_members"
    member_session = store.create_session(member, ttl_seconds=60.0)
    store.delete_account(member)
    assert store.resolve_session(member_session.token) is None
    assert {item.email for item in store.members(keeper.workspace_id)} == {"keeper@example.com"}


async def _signup(client: AsyncClient, email: str = "admin@example.com") -> tuple[str, dict]:
    response = await client.post("/v1/ops/auth/signup", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    payload = response.json()
    return str(payload["csrf"]), payload["user"]


async def test_non_loopback_bind_forces_secure_cookie(client: AsyncClient, app: FastAPI) -> None:
    state: GatewayState = app.state.gateway
    state.config.server.host = "0.0.0.0"
    response = await client.post(
        "/v1/ops/auth/signup", json={"email": "remote@example.com", "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    assert "secure" in response.headers["set-cookie"].lower()


async def test_api_verification_recovery_and_roles(client: AsyncClient, app: FastAPI) -> None:
    state: GatewayState = app.state.gateway
    state.config.auth.local_token_delivery = True
    csrf, user = await _signup(client)
    assert user["role"] == "owner"
    assert user["workspace_id"]
    assert user["email_verified"] is False

    requested = await client.post(
        "/v1/ops/auth/verify/request", headers={"x-ops-csrf": csrf}, json={}
    )
    assert requested.status_code == 200, requested.text
    verify_token = requested.json()["token"]
    confirmed = await client.post("/v1/ops/auth/verify/confirm", json={"token": verify_token})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["user"]["email_verified"] is True
    again = await client.post("/v1/ops/auth/verify/confirm", json={"token": verify_token})
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "token_used"

    invited = await client.post(
        "/v1/ops/auth/members",
        headers={"x-ops-csrf": csrf},
        json={"email": "dev@example.com", "password": PASSWORD, "role": "developer"},
    )
    assert invited.status_code == 200, invited.text
    developer = invited.json()["member"]
    assert developer["role"] == "developer"

    promoted = await client.put(
        f"/v1/ops/auth/members/{developer['id']}/role",
        headers={"x-ops-csrf": csrf},
        json={"role": "admin"},
    )
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["member"]["role"] == "admin"

    members = await client.get("/v1/ops/auth/members")
    assert members.status_code == 200
    assert len(members.json()["members"]) == 2
    audit = await client.get("/v1/ops/auth/audit")
    assert audit.status_code == 200
    actions = {event["action"] for event in audit.json()["events"]}
    assert {"account.created", "member.invited", "member.role_changed"} <= actions

    state.config.auth.local_token_delivery = False
    recovered = await client.post("/v1/ops/auth/recover", json={"email": "admin@example.com"})
    assert recovered.status_code == 200
    assert "token" not in recovered.json()
    assert recovered.json()["delivery"] == "out_of_band"
    reset_token, _ = state.auth.issue_token("admin@example.com", "password_reset", ttl_seconds=60.0)
    reset = await client.post(
        "/v1/ops/auth/reset", json={"token": reset_token, "password": NEW_PASSWORD}
    )
    assert reset.status_code == 200, reset.text
    assert (await client.get("/v1/ops/auth/session")).status_code == 401

    old = await client.post(
        "/v1/ops/auth/login", json={"email": "admin@example.com", "password": PASSWORD}
    )
    assert old.status_code == 401
    new = await client.post(
        "/v1/ops/auth/login",
        json={"email": "admin@example.com", "password": NEW_PASSWORD},
    )
    assert new.status_code == 200
    csrf = new.json()["csrf"]


async def test_api_cross_workspace_reads_are_rejected(client: AsyncClient, app: FastAPI) -> None:
    state: GatewayState = app.state.gateway
    csrf, owner = await _signup(client)
    store = state.auth
    other_workspace = store.create_workspace("Blue team")
    stranger = store.create_user(
        "blue@example.com", PASSWORD, role="owner", workspace_id=other_workspace
    )
    store.update_settings({"theme": "light"}, stranger.workspace_id)
    store.record_audit(stranger.workspace_id, stranger.id, "blue.only")

    assert store.settings(owner["workspace_id"])["theme"] != "light"
    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf}, json={})
    login = await client.post(
        "/v1/ops/auth/login",
        json={"email": "blue@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200
    blue_csrf = login.json()["csrf"]
    members = await client.get("/v1/ops/auth/members")
    assert members.status_code == 200
    assert [item["email"] for item in members.json()["members"]] == ["blue@example.com"]
    audit = await client.get("/v1/ops/auth/audit")
    assert audit.status_code == 200
    actions = {event["action"] for event in audit.json()["events"]}
    assert "blue.only" in actions
    assert "account.created" in actions

    settings = await client.get("/v1/ops/studio/settings")
    assert settings.status_code == 200
    assert settings.json()["settings"]["theme"] == "light"

    forbidden = await client.post(
        "/v1/ops/studio/providers/mock/test",
        headers={"x-ops-csrf": blue_csrf},
        json={},
    )
    assert forbidden.status_code == 200


async def test_api_owner_deletion_is_blocked_until_alone(client: AsyncClient, app: FastAPI) -> None:
    csrf, _ = await _signup(client)
    invited = await client.post(
        "/v1/ops/auth/members",
        headers={"x-ops-csrf": csrf},
        json={"email": "member@example.com", "password": PASSWORD, "role": "viewer"},
    )
    assert invited.status_code == 200
    blocked = await client.request(
        "DELETE",
        "/v1/ops/auth/account",
        headers={"x-ops-csrf": csrf},
        json={"password": PASSWORD},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "owner_has_members"
    assert (await client.get("/v1/ops/auth/session")).status_code == 200


async def test_api_studio_controls_are_workspace_scoped(client: AsyncClient, app: FastAPI) -> None:
    csrf, owner = await _signup(client)
    paused = await client.post(
        "/v1/ops/studio/actions",
        headers={"x-ops-csrf": csrf},
        json={"session_id": "shared-session", "action": "pause"},
    )
    assert paused.status_code == 200
    owner_status = await client.get("/v1/ops/status?session_id=shared-session")
    assert owner_status.json()["paused"] is True

    state: GatewayState = app.state.gateway
    blue_workspace = state.auth.create_workspace("Blue team")
    state.auth.create_user("blue@example.com", PASSWORD, role="owner", workspace_id=blue_workspace)
    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf}, json={})
    login = await client.post(
        "/v1/ops/auth/login",
        json={"email": "blue@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200

    blue_status = await client.get("/v1/ops/status?session_id=shared-session")
    assert blue_status.json()["paused"] is False
    actions = await client.get("/v1/ops/studio/actions")
    assert actions.status_code == 200
    assert actions.json()["actions"] == []
    chat = await client.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [{"role": "user", "content": "hello"}],
            "ops": {"session_id": "shared-session"},
        },
    )
    assert chat.status_code == 200
    assert state.studio_actions[0]["workspace_id"] == owner["workspace_id"]


async def test_api_viewer_is_read_only(client: AsyncClient, tmp_path: Path) -> None:
    csrf, _ = await _signup(client)
    invited = await client.post(
        "/v1/ops/auth/members",
        headers={"x-ops-csrf": csrf},
        json={"email": "viewer@example.com", "password": PASSWORD, "role": "viewer"},
    )
    assert invited.status_code == 200
    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf}, json={})
    login = await client.post(
        "/v1/ops/auth/login",
        json={"email": "viewer@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200
    viewer_csrf = login.json()["csrf"]

    assert (await client.get("/v1/ops/auth/members")).status_code == 403
    assert (await client.get("/v1/ops/studio/dashboard")).status_code == 200
    assert (await client.get("/v1/ops/auth/audit")).status_code == 403

    project = tmp_path / "viewer-project"
    project.mkdir()
    (project / "main.py").write_text("print('one')\n", encoding="utf-8")
    write = await client.put(
        "/v1/ops/workspace/file",
        headers={"x-ops-csrf": viewer_csrf},
        json={"root": "viewer-project", "path": "main.py", "content": "x"},
    )
    assert write.status_code == 403
    assert write.json()["error"]["code"] == "forbidden"
    search = await client.post(
        "/v1/ops/workspace/search",
        headers={"x-ops-csrf": viewer_csrf},
        json={"root": "viewer-project", "query": "print"},
    )
    assert search.status_code == 403
    assert search.json()["error"]["code"] == "forbidden"
    tree = await client.get("/v1/ops/workspace/tree", params={"root": "viewer-project"})
    assert tree.status_code == 200
    settings = await client.put(
        "/v1/ops/studio/settings",
        headers={"x-ops-csrf": viewer_csrf},
        json={"theme": "light"},
    )
    assert settings.status_code == 403
    assert settings.json()["error"]["code"] == "forbidden"
    invited = await client.post(
        "/v1/ops/auth/members",
        headers={"x-ops-csrf": viewer_csrf},
        json={"email": "other@example.com", "password": PASSWORD, "role": "viewer"},
    )
    assert invited.status_code == 403
    provider = await client.post(
        "/v1/ops/studio/providers/mock/test",
        headers={"x-ops-csrf": viewer_csrf},
        json={},
    )
    assert provider.status_code == 403


async def test_api_workspace_file_roots_are_scoped(
    client: AsyncClient, app: FastAPI, tmp_path: Path
) -> None:
    csrf, _ = await _signup(client)
    default_project = tmp_path / "project"
    default_project.mkdir()
    (default_project / "main.py").write_text("default\n", encoding="utf-8")

    state: GatewayState = app.state.gateway
    blue_workspace = state.auth.create_workspace("Blue team")
    state.auth.create_user("blue@example.com", PASSWORD, role="owner", workspace_id=blue_workspace)
    blue_project = tmp_path / blue_workspace / "project"
    blue_project.mkdir(parents=True)
    (blue_project / "main.py").write_text("blue\n", encoding="utf-8")

    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf}, json={})
    login = await client.post(
        "/v1/ops/auth/login",
        json={"email": "blue@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200

    tree = await client.get("/v1/ops/workspace/tree", params={"root": "project"})
    assert tree.status_code == 200
    assert tree.json()["root"] == str(blue_project.resolve())
    file = await client.get("/v1/ops/workspace/file", params={"root": "project", "path": "main.py"})
    assert file.status_code == 200
    assert file.json()["content"] == "blue\n"
    root = await client.get("/v1/ops/workspace/root")
    assert root.json()["workspace_root"] == str((tmp_path / blue_workspace).resolve())
