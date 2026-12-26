"""Local accounts, sessions, workspaces, roles, and Studio preferences."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROLE_RANK: dict[str, int] = {"viewer": 0, "developer": 1, "admin": 2, "owner": 3}
ROLES: tuple[str, ...] = ("owner", "admin", "developer", "viewer")
TOKEN_PURPOSES: frozenset[str] = frozenset({"email_verify", "password_reset"})
DEFAULT_WORKSPACE_ID = "workspace_default"


class AuthError(RuntimeError):
    """A user-facing authentication failure."""

    def __init__(self, message: str, *, code: str = "auth_error", status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class User:
    id: str
    email: str
    created_at: float
    is_admin: bool
    role: str = "viewer"
    workspace_id: str = DEFAULT_WORKSPACE_ID
    email_verified: bool = False


@dataclass(frozen=True)
class Session:
    token_hash: str
    user: User
    csrf: str
    expires_at: float


@dataclass(frozen=True)
class SessionGrant:
    token: str
    csrf: str
    expires_at: float
    user: User


_ONBOARDING_DEFAULTS: dict[str, Any] = {
    "completed": False,
    "mode": "free_only",
    "provider": None,
    "ollama_model": None,
    "agent": "opencode",
    "self_test": None,
    "privacy_ack": False,
}

_SETTINGS_DEFAULTS: dict[str, Any] = {
    "theme": "dark",
    "daily_cap_usd": None,
    "private_patterns": None,
    "telemetry_opt_in": False,
}

_DUMMY_SALT = b"ops-auth-dummy-salt"


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _normalise_email(email: str) -> str:
    value = email.strip().lower()
    if (
        not value
        or len(value) > 320
        or any(ch.isspace() for ch in value)
        or value.count("@") != 1
        or value.startswith("@")
        or value.endswith("@")
    ):
        raise AuthError("enter a valid email address", code="invalid_email", status_code=422)
    local, domain = value.split("@", 1)
    if (
        not local
        or not domain
        or len(local) > 64
        or len(domain) > 255
        or "." not in domain
        or local.startswith(".")
        or local.endswith(".")
        or domain.startswith(".")
        or domain.endswith(".")
        or ".." in value
    ):
        raise AuthError("enter a valid email address", code="invalid_email", status_code=422)
    return value


def _normalise_role(role: str) -> str:
    value = role.strip().lower()
    if value not in ROLE_RANK:
        raise AuthError(f"unknown role: {role}", code="invalid_role", status_code=422)
    return value


def _role_is_admin(role: str) -> bool:
    return ROLE_RANK[role] >= ROLE_RANK["admin"]


class AuthStore:
    """SQLite-backed local account, workspace, and session store."""

    def __init__(
        self,
        path: str | Path,
        *,
        iterations: int = 600_000,
        max_failures: int = 5,
        failure_window_seconds: float = 900.0,
        lockout_seconds: float = 900.0,
        min_password_length: int = 10,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.iterations = iterations
        self.max_failures = max_failures
        self.failure_window_seconds = failure_window_seconds
        self.lockout_seconds = lockout_seconds
        self.min_password_length = min_password_length
        self._clock = clock or time.time
        self._init()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    password_hash BLOB NOT NULL,
                    salt BLOB NOT NULL,
                    iterations INTEGER NOT NULL,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    role TEXT NOT NULL DEFAULT 'viewer',
                    workspace_id TEXT,
                    email_verified INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    csrf TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS login_failures (
                    email TEXT PRIMARY KEY,
                    failures INTEGER NOT NULL,
                    last_seen REAL NOT NULL,
                    locked_until REAL
                );
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS workspaces (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    owner_id TEXT,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS workspace_members (
                    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    PRIMARY KEY (workspace_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS auth_tokens (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    purpose TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    used_at REAL
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    actor_id TEXT,
                    action TEXT NOT NULL,
                    target TEXT,
                    metadata TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS deletion_events (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    actor_id TEXT,
                    target TEXT NOT NULL,
                    email TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS sessions_user_idx ON sessions(user_id);
                CREATE INDEX IF NOT EXISTS sessions_expiry_idx ON sessions(expires_at);
                CREATE INDEX IF NOT EXISTS members_workspace_idx ON workspace_members(workspace_id);
                CREATE INDEX IF NOT EXISTS members_user_idx ON workspace_members(user_id);
                CREATE INDEX IF NOT EXISTS tokens_user_idx ON auth_tokens(user_id, purpose);
                CREATE INDEX IF NOT EXISTS audit_workspace_idx
                    ON audit_events(workspace_id, created_at);
                CREATE INDEX IF NOT EXISTS deletion_workspace_idx
                    ON deletion_events(workspace_id, created_at);
                """
            )
            self._migrate_columns(conn)
            self._bootstrap_workspaces(conn)
            self._copy_legacy_meta(conn)

    def _migrate_columns(self, conn: sqlite3.Connection) -> None:
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        additions = {
            "role": "TEXT NOT NULL DEFAULT 'viewer'",
            "workspace_id": "TEXT",
            "email_verified": "INTEGER NOT NULL DEFAULT 0",
        }
        for name, ddl in additions.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")

    def _bootstrap_workspaces(self, conn: sqlite3.Connection) -> None:
        now = self._clock()
        row = conn.execute("SELECT id FROM workspaces ORDER BY created_at LIMIT 1").fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO workspaces (id, name, owner_id, created_at) VALUES (?, ?, ?, ?)",
                (DEFAULT_WORKSPACE_ID, "Default workspace", None, now),
            )
            workspace_id = DEFAULT_WORKSPACE_ID
        else:
            workspace_id = str(row["id"])
        users = conn.execute(
            "SELECT id, is_admin, role, workspace_id, created_at FROM users ORDER BY created_at"
        ).fetchall()
        members = {
            str(member["user_id"])
            for member in conn.execute(
                "SELECT user_id FROM workspace_members WHERE workspace_id = ?", (workspace_id,)
            )
        }
        for index, user in enumerate(users):
            existing_workspace = str(user["workspace_id"] or "")
            if existing_workspace and existing_workspace != workspace_id:
                continue
            role = str(user["role"] or "viewer")
            if role not in ROLE_RANK:
                role = "viewer"
            if user["id"] not in members:
                if not members and index == 0:
                    role = "owner"
                elif int(user["is_admin"] or 0) and role == "viewer":
                    role = "admin"
                conn.execute(
                    "INSERT OR IGNORE INTO workspace_members"
                    " (workspace_id, user_id, role, created_at) VALUES (?, ?, ?, ?)",
                    (workspace_id, user["id"], role, float(user["created_at"])),
                )
                members.add(str(user["id"]))
            conn.execute(
                "UPDATE users SET role = ?, workspace_id = ?, is_admin = ? WHERE id = ?",
                (role, workspace_id, 1 if _role_is_admin(role) else 0, user["id"]),
            )
        owner = conn.execute(
            "SELECT user_id FROM workspace_members WHERE workspace_id = ? AND role = 'owner'"
            " ORDER BY created_at LIMIT 1",
            (workspace_id,),
        ).fetchone()
        conn.execute(
            "UPDATE workspaces SET owner_id = COALESCE(owner_id, ?) WHERE id = ?",
            (owner["user_id"] if owner else None, workspace_id),
        )

    def _copy_legacy_meta(self, conn: sqlite3.Connection) -> None:
        for name in ("onboarding", "settings"):
            legacy = conn.execute("SELECT value FROM meta WHERE key = ?", (name,)).fetchone()
            scoped_key = f"workspace:{DEFAULT_WORKSPACE_ID}:{name}"
            scoped = conn.execute("SELECT value FROM meta WHERE key = ?", (scoped_key,)).fetchone()
            if legacy is not None and scoped is None:
                conn.execute(
                    "INSERT INTO meta (key, value) VALUES (?, ?)", (scoped_key, legacy["value"])
                )

    def _hash_password(self, password: str, salt: bytes, iterations: int) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)

    def _password_matches(self, row: sqlite3.Row, password: str) -> bool:
        salt = bytes(row["salt"])
        expected = bytes(row["password_hash"])
        try:
            iterations = int(row["iterations"])
        except (TypeError, ValueError):
            return False
        if not salt or not expected or iterations <= 0:
            return False
        actual = self._hash_password(password, salt, iterations)
        return hmac.compare_digest(expected, actual)

    def _maybe_rehash_password(
        self, conn: sqlite3.Connection, row: sqlite3.Row, password: str
    ) -> None:
        iterations = int(row["iterations"])
        if iterations >= self.iterations:
            return
        salt = secrets.token_bytes(16)
        digest = self._hash_password(password, salt, self.iterations)
        conn.execute(
            "UPDATE users SET password_hash = ?, salt = ?, iterations = ? WHERE id = ?",
            (digest, salt, self.iterations, row["id"]),
        )

    def _check_password_strength(self, password: str) -> None:
        if len(password) < self.min_password_length:
            raise AuthError(
                f"password must be at least {self.min_password_length} characters",
                code="weak_password",
                status_code=422,
            )

    @staticmethod
    def _user_from_row(row: sqlite3.Row, *, role: str | None = None) -> User:
        value = role if role is not None else str(row["role"] or "viewer")
        return User(
            str(row["id"]),
            str(row["email"]),
            float(row["created_at"]),
            _role_is_admin(value),
            value,
            str(row["workspace_id"] or DEFAULT_WORKSPACE_ID),
            bool(row["email_verified"]),
        )

    def default_workspace_id(self) -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM workspaces ORDER BY created_at LIMIT 1").fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO workspaces (id, name, owner_id, created_at)"
                    " VALUES (?, ?, NULL, ?)",
                    (DEFAULT_WORKSPACE_ID, "Default workspace", self._clock()),
                )
                return DEFAULT_WORKSPACE_ID
        return str(row["id"])

    def has_users(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS count FROM users").fetchone()
        return bool(row and int(row["count"]) > 0)

    def user_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS count FROM users").fetchone()
        return int(row["count"]) if row else 0

    def create_workspace(self, name: str, *, owner_id: str | None = None) -> str:
        workspace_id = f"workspace_{uuid.uuid4().hex}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO workspaces (id, name, owner_id, created_at) VALUES (?, ?, ?, ?)",
                (workspace_id, name.strip() or "Workspace", owner_id, self._clock()),
            )
            if owner_id:
                conn.execute(
                    "INSERT OR REPLACE INTO workspace_members"
                    " (workspace_id, user_id, role, created_at) VALUES (?, ?, 'owner', ?)",
                    (workspace_id, owner_id, self._clock()),
                )
                conn.execute(
                    "UPDATE users SET workspace_id = ?, role = 'owner', is_admin = 1 WHERE id = ?",
                    (workspace_id, owner_id),
                )
        return workspace_id

    def create_user(
        self,
        email: str,
        password: str,
        *,
        is_admin: bool = False,
        role: str | None = None,
        workspace_id: str | None = None,
    ) -> User:
        normalised = _normalise_email(email)
        self._check_password_strength(password)
        salt = secrets.token_bytes(16)
        digest = self._hash_password(password, salt, self.iterations)
        user_id = uuid.uuid4().hex
        created_at = self._clock()
        try:
            with self._connect() as conn:
                total = int(conn.execute("SELECT COUNT(*) AS count FROM users").fetchone()["count"])
                if role is None:
                    assigned = "owner" if total == 0 else ("admin" if is_admin else "viewer")
                else:
                    assigned = _normalise_role(role)
                if total == 0:
                    assigned = "owner"
                workspace = workspace_id or self.default_workspace_id()
                exists = conn.execute(
                    "SELECT 1 FROM workspaces WHERE id = ?", (workspace,)
                ).fetchone()
                if exists is None:
                    raise AuthError(
                        "workspace not found",
                        code="workspace_not_found",
                        status_code=404,
                    )
                admin_flag = 1 if _role_is_admin(assigned) else 0
                conn.execute(
                    "INSERT INTO users (id, email, password_hash, salt, iterations, is_admin,"
                    " role, workspace_id, email_verified, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
                    (
                        user_id,
                        normalised,
                        digest,
                        salt,
                        self.iterations,
                        admin_flag,
                        assigned,
                        workspace,
                        created_at,
                    ),
                )
                conn.execute(
                    "INSERT INTO workspace_members (workspace_id, user_id, role, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (workspace, user_id, assigned, created_at),
                )
                conn.execute(
                    "UPDATE workspaces SET owner_id = COALESCE(owner_id, ?) WHERE id = ?",
                    (user_id if assigned == "owner" else None, workspace),
                )
                self._record_audit_conn(
                    conn,
                    workspace,
                    user_id,
                    "account.created",
                    target=user_id,
                    metadata={"role": assigned},
                )
                row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        except sqlite3.IntegrityError as exc:
            raise AuthError(
                "an account with that email already exists",
                code="account_exists",
                status_code=409,
            ) from exc
        assert row is not None
        return self._user_from_row(row, role=assigned)

    def set_password(self, email: str, password: str, *, is_admin: bool = False) -> User:
        """Create a missing user or replace an existing password, revoking sessions."""

        normalised = _normalise_email(email)
        self._check_password_strength(password)
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (normalised,)).fetchone()
        if row is None:
            return self.create_user(email, password, is_admin=is_admin)
        salt = secrets.token_bytes(16)
        digest = self._hash_password(password, salt, self.iterations)
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ?, salt = ?, iterations = ? WHERE id = ?",
                (digest, salt, self.iterations, row["id"]),
            )
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
            conn.execute("DELETE FROM auth_tokens WHERE user_id = ?", (row["id"],))
            conn.execute("DELETE FROM login_failures WHERE email = ?", (normalised,))
            self._record_audit_conn(
                conn,
                str(row["workspace_id"] or DEFAULT_WORKSPACE_ID),
                str(row["id"]),
                "account.password_reset",
                target=str(row["id"]),
            )
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
        assert updated is not None
        return self._user_from_row(updated)

    def authenticate(self, email: str, password: str) -> User:
        normalised = _normalise_email(email)
        now = self._clock()
        failure = AuthError(
            "invalid email or password", code="invalid_credentials", status_code=401
        )
        locked_error = AuthError("account is temporarily locked", code="locked", status_code=423)
        with self._connect() as conn:
            attempt = conn.execute(
                "SELECT failures, last_seen, locked_until FROM login_failures WHERE email = ?",
                (normalised,),
            ).fetchone()
            locked = False
            if attempt is not None:
                locked_until = attempt["locked_until"]
                if locked_until is not None and float(locked_until) > now:
                    locked = True
                elif float(attempt["last_seen"]) < now - self.failure_window_seconds:
                    conn.execute("DELETE FROM login_failures WHERE email = ?", (normalised,))
                    attempt = None

            row = conn.execute("SELECT * FROM users WHERE email = ?", (normalised,)).fetchone()
            matches = (
                self._password_matches(row, password) if row is not None and not locked else False
            )
            if row is None or locked or not matches:
                self._hash_password(password, _DUMMY_SALT, self.iterations)
                became_locked = False
                if not locked:
                    became_locked = self._record_failure(conn, normalised, now)
                if locked or became_locked:
                    raise locked_error
                raise failure
            self._maybe_rehash_password(conn, row, password)
            conn.execute("DELETE FROM login_failures WHERE email = ?", (normalised,))
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
            user = self._user_from_row(updated if updated is not None else row)
        return user

    def _record_failure(self, conn: sqlite3.Connection, email: str, now: float) -> bool:
        row = conn.execute(
            "SELECT failures, last_seen FROM login_failures WHERE email = ?", (email,)
        ).fetchone()
        if row is None or float(row["last_seen"]) < now - self.failure_window_seconds:
            failures = 1
        else:
            failures = int(row["failures"]) + 1
        locked = failures >= self.max_failures
        locked_until = now + self.lockout_seconds if locked else None
        conn.execute(
            "INSERT INTO login_failures (email, failures, last_seen, locked_until)"
            " VALUES (?, ?, ?, ?) ON CONFLICT(email) DO UPDATE SET failures = excluded.failures,"
            " last_seen = excluded.last_seen, locked_until = excluded.locked_until",
            (email, failures, now, locked_until),
        )
        conn.commit()
        return locked

    def create_session(self, user: User, *, ttl_seconds: float) -> SessionGrant:
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        now = self._clock()
        expires_at = now + ttl_seconds
        with self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, csrf, created_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (_hash_token(token), user.id, csrf, now, expires_at),
            )
        return SessionGrant(token, csrf, expires_at, user)

    def resolve_session(self, token: str | None) -> Session | None:
        if not token:
            return None
        token_hash = _hash_token(token)
        now = self._clock()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT s.csrf, s.expires_at, u.* FROM sessions s"
                " JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            expires_at = float(row["expires_at"])
            if expires_at <= now:
                conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
                return None
            member = conn.execute(
                "SELECT role FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
                (row["workspace_id"], row["id"]),
            ).fetchone()
            user = self._user_from_row(row, role=member["role"] if member else None)
            return Session(token_hash, user, row["csrf"], expires_at)

    def revoke_session(self, token: str | None) -> None:
        if not token:
            return
        with self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))

    def revoke_user_sessions(self, user_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    @staticmethod
    def csrf_matches(session: Session, candidate: str | None) -> bool:
        if not candidate:
            return False
        return hmac.compare_digest(session.csrf, candidate.strip())

    def workspaces(self, user_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if user_id:
                rows = conn.execute(
                    "SELECT w.id, w.name, w.created_at, m.role FROM workspaces w"
                    " JOIN workspace_members m ON m.workspace_id = w.id"
                    " WHERE m.user_id = ? ORDER BY w.created_at, w.id",
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, name, created_at, NULL AS role FROM workspaces"
                    " ORDER BY created_at, id"
                ).fetchall()
        return [
            {
                "id": str(row["id"]),
                "name": str(row["name"]),
                "created_at": row["created_at"],
                "role": str(row["role"]) if row["role"] else None,
            }
            for row in rows
        ]

    def members(self, workspace_id: str | None = None) -> list[User]:
        workspace = workspace_id or self.default_workspace_id()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT u.*, m.role AS member_role FROM workspace_members m"
                " JOIN users u ON u.id = m.user_id WHERE m.workspace_id = ?"
                " ORDER BY u.created_at",
                (workspace,),
            ).fetchall()
        return [self._user_from_row(row, role=str(row["member_role"])) for row in rows]

    def workspace_role(self, user_id: str, workspace_id: str | None = None) -> str | None:
        workspace = workspace_id or self.default_workspace_id()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT role FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
                (workspace, user_id),
            ).fetchone()
        return str(row["role"]) if row else None

    def set_member_role(
        self, actor: User, user_id: str, role: str, *, workspace_id: str | None = None
    ) -> User:
        workspace = workspace_id or actor.workspace_id
        new_role = _normalise_role(role)
        with self._connect() as conn:
            actor_row = conn.execute(
                "SELECT role FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
                (workspace, actor.id),
            ).fetchone()
            target_row = conn.execute(
                "SELECT u.*, m.role AS member_role FROM workspace_members m"
                " JOIN users u ON u.id = m.user_id WHERE m.workspace_id = ? AND m.user_id = ?",
                (workspace, user_id),
            ).fetchone()
            if actor_row is None or target_row is None:
                raise AuthError("member not found", code="member_not_found", status_code=404)
            actor_role = str(actor_row["role"])
            if ROLE_RANK[actor_role] < ROLE_RANK["admin"]:
                raise AuthError("admin role required", code="forbidden", status_code=403)
            current_role = str(target_row["member_role"])
            if actor_role != "owner":
                if current_role in {"owner", "admin"} or new_role in {"owner", "admin"}:
                    raise AuthError(
                        "only the owner can manage admins",
                        code="forbidden",
                        status_code=403,
                    )
            if current_role == "owner" and new_role != "owner":
                owners = int(
                    conn.execute(
                        "SELECT COUNT(*) AS count FROM workspace_members"
                        " WHERE workspace_id = ? AND role = 'owner'",
                        (workspace,),
                    ).fetchone()["count"]
                )
                if owners <= 1:
                    raise AuthError(
                        "transfer ownership before demoting the last owner",
                        code="last_owner",
                        status_code=409,
                    )
            conn.execute(
                "UPDATE workspace_members SET role = ? WHERE workspace_id = ? AND user_id = ?",
                (new_role, workspace, user_id),
            )
            conn.execute(
                "UPDATE users SET role = ?, is_admin = ? WHERE id = ? AND workspace_id = ?",
                (new_role, 1 if _role_is_admin(new_role) else 0, user_id, workspace),
            )
            self._record_audit_conn(
                conn,
                workspace,
                actor.id,
                "member.role_changed",
                target=user_id,
                metadata={"from": current_role, "to": new_role},
            )
            updated = conn.execute(
                "SELECT u.*, ? AS member_role FROM users u WHERE u.id = ?",
                (new_role, user_id),
            ).fetchone()
        assert updated is not None
        return self._user_from_row(updated, role=new_role)

    def issue_token(self, email: str, purpose: str, *, ttl_seconds: float) -> tuple[str, float]:
        if purpose not in TOKEN_PURPOSES:
            raise AuthError("unknown token purpose", code="invalid_purpose", status_code=422)
        normalised = _normalise_email(email)
        now = self._clock()
        expires_at = now + ttl_seconds
        token = secrets.token_urlsafe(32)
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM users WHERE email = ?", (normalised,)).fetchone()
            if row is None:
                raise AuthError("account not found", code="account_not_found", status_code=404)
            conn.execute(
                "DELETE FROM auth_tokens WHERE user_id = ? AND purpose = ?",
                (row["id"], purpose),
            )
            conn.execute(
                "INSERT INTO auth_tokens (token_hash, user_id, purpose, created_at, expires_at,"
                " used_at) VALUES (?, ?, ?, ?, ?, NULL)",
                (_hash_token(token), row["id"], purpose, now, expires_at),
            )
        return token, expires_at

    def consume_token(self, token: str, purpose: str, *, actor_id: str | None = None) -> User:
        if purpose not in TOKEN_PURPOSES:
            raise AuthError("unknown token purpose", code="invalid_purpose", status_code=422)
        now = self._clock()
        token_hash = _hash_token(token)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT t.used_at, t.expires_at, u.* FROM auth_tokens t"
                " JOIN users u ON u.id = t.user_id"
                " WHERE t.token_hash = ? AND t.purpose = ?",
                (token_hash, purpose),
            ).fetchone()
            if row is None:
                raise AuthError("invalid or expired token", code="token_invalid", status_code=400)
            if row["used_at"] is not None:
                raise AuthError("token already used", code="token_used", status_code=409)
            if float(row["expires_at"]) <= now:
                raise AuthError("token expired", code="token_expired", status_code=410)
            updated = conn.execute(
                "UPDATE auth_tokens SET used_at = ?"
                " WHERE token_hash = ? AND purpose = ? AND used_at IS NULL AND expires_at > ?",
                (now, token_hash, purpose, now),
            )
            if updated.rowcount != 1:
                raise AuthError("invalid or expired token", code="token_invalid", status_code=400)
            self._record_audit_conn(
                conn,
                str(row["workspace_id"] or DEFAULT_WORKSPACE_ID),
                actor_id or str(row["id"]),
                f"auth.{purpose}.used",
                target=str(row["id"]),
            )
        return self._user_from_row(row)

    def verify_email(self, token: str) -> User:
        now = self._clock()
        token_hash = _hash_token(token)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT t.used_at, t.expires_at, u.* FROM auth_tokens t"
                " JOIN users u ON u.id = t.user_id"
                " WHERE t.token_hash = ? AND t.purpose = 'email_verify'",
                (token_hash,),
            ).fetchone()
            if row is None:
                raise AuthError("invalid or expired token", code="token_invalid", status_code=400)
            if row["used_at"] is not None:
                raise AuthError("token already used", code="token_used", status_code=409)
            if float(row["expires_at"]) <= now:
                raise AuthError("token expired", code="token_expired", status_code=410)
            updated = conn.execute(
                "UPDATE auth_tokens SET used_at = ?"
                " WHERE token_hash = ? AND purpose = 'email_verify' AND used_at IS NULL"
                " AND expires_at > ?",
                (now, token_hash, now),
            )
            if updated.rowcount != 1:
                raise AuthError("invalid or expired token", code="token_invalid", status_code=400)
            conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (row["id"],))
            self._record_audit_conn(
                conn,
                str(row["workspace_id"] or DEFAULT_WORKSPACE_ID),
                str(row["id"]),
                "auth.email_verify.used",
                target=str(row["id"]),
            )
            updated_row = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
        assert updated_row is not None
        return self._user_from_row(updated_row)

    def reset_password_with_token(self, token: str, password: str) -> User:
        self._check_password_strength(password)
        now = self._clock()
        salt = secrets.token_bytes(16)
        digest = self._hash_password(password, salt, self.iterations)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT t.used_at, t.expires_at, u.* FROM auth_tokens t"
                " JOIN users u ON u.id = t.user_id"
                " WHERE t.token_hash = ? AND t.purpose = 'password_reset'",
                (_hash_token(token),),
            ).fetchone()
            if row is None:
                raise AuthError("invalid or expired token", code="token_invalid", status_code=400)
            if row["used_at"] is not None:
                raise AuthError("token already used", code="token_used", status_code=409)
            if float(row["expires_at"]) <= now:
                raise AuthError("token expired", code="token_expired", status_code=410)
            user_id = str(row["id"])
            workspace_id = str(row["workspace_id"] or DEFAULT_WORKSPACE_ID)
            conn.execute(
                "UPDATE users SET password_hash = ?, salt = ?, iterations = ? WHERE id = ?",
                (digest, salt, self.iterations, user_id),
            )
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM auth_tokens WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM login_failures WHERE email = ?", (row["email"],))
            self._record_audit_conn(
                conn,
                workspace_id,
                user_id,
                "auth.password_reset.used",
                target=user_id,
            )
            self._record_audit_conn(
                conn,
                workspace_id,
                user_id,
                "account.password_reset",
                target=user_id,
            )
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        assert updated is not None
        return self._user_from_row(updated)

    def delete_account(self, user: User) -> None:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT role FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
                (user.workspace_id, user.id),
            ).fetchone()
            role = str(row["role"]) if row else user.role
            workspace_deleted = False
            if role == "owner":
                count = int(
                    conn.execute(
                        "SELECT COUNT(*) AS count FROM workspace_members WHERE workspace_id = ?",
                        (user.workspace_id,),
                    ).fetchone()["count"]
                )
                if count > 1:
                    raise AuthError(
                        "transfer ownership or remove other members first",
                        code="owner_has_members",
                        status_code=409,
                    )
                workspace_deleted = True
            self._record_deletion_conn(
                conn,
                user,
                actor_id=user.id,
                metadata={"role": role, "workspace_deleted": workspace_deleted},
            )
            self._record_audit_conn(
                conn,
                user.workspace_id,
                user.id,
                "account.deleted",
                target=user.id,
                metadata={"role": role, "workspace_deleted": workspace_deleted},
            )
            if workspace_deleted:
                conn.execute(
                    "DELETE FROM meta WHERE key LIKE ?",
                    (f"workspace:{user.workspace_id}:%",),
                )
                conn.execute(
                    "DELETE FROM audit_events WHERE workspace_id = ?", (user.workspace_id,)
                )
                conn.execute(
                    "DELETE FROM workspace_members WHERE workspace_id = ?", (user.workspace_id,)
                )
                conn.execute("DELETE FROM workspaces WHERE id = ?", (user.workspace_id,))
            else:
                conn.execute(
                    "DELETE FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
                    (user.workspace_id, user.id),
                )
            conn.execute("DELETE FROM auth_tokens WHERE user_id = ?", (user.id,))
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user.id,))
            conn.execute("DELETE FROM login_failures WHERE email = ?", (user.email,))
            conn.execute("DELETE FROM users WHERE id = ?", (user.id,))

    def _record_deletion_conn(
        self,
        conn: sqlite3.Connection,
        user: User,
        *,
        actor_id: str | None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            "INSERT INTO deletion_events (id, workspace_id, actor_id, target, email, metadata,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                uuid.uuid4().hex,
                user.workspace_id,
                actor_id,
                user.id,
                user.email,
                json.dumps(metadata or {}, separators=(",", ":"), sort_keys=True),
                self._clock(),
            ),
        )

    def deletion_events(self, workspace_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if workspace_id is None:
                rows = conn.execute(
                    "SELECT * FROM deletion_events ORDER BY created_at DESC, id DESC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM deletion_events WHERE workspace_id = ?"
                    " ORDER BY created_at DESC, id DESC",
                    (workspace_id,),
                ).fetchall()
        events: list[dict[str, Any]] = []
        for row in rows:
            try:
                metadata = json.loads(row["metadata"])
            except (TypeError, json.JSONDecodeError):
                metadata = {}
            events.append(
                {
                    "id": row["id"],
                    "workspace_id": row["workspace_id"],
                    "actor_id": row["actor_id"],
                    "target": row["target"],
                    "email": row["email"],
                    "metadata": metadata,
                    "created_at": row["created_at"],
                }
            )
        return events

    def _record_audit_conn(
        self,
        conn: sqlite3.Connection,
        workspace_id: str,
        actor_id: str | None,
        action: str,
        *,
        target: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            "INSERT INTO audit_events (id, workspace_id, actor_id, action, target, metadata,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                uuid.uuid4().hex,
                workspace_id,
                actor_id,
                action,
                target,
                json.dumps(metadata or {}, separators=(",", ":"), sort_keys=True),
                self._clock(),
            ),
        )

    def record_audit(
        self,
        workspace_id: str,
        actor_id: str | None,
        action: str,
        *,
        target: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        with self._connect() as conn:
            self._record_audit_conn(
                conn, workspace_id, actor_id, action, target=target, metadata=metadata
            )

    def audit_events(
        self, workspace_id: str | None = None, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        workspace = workspace_id or self.default_workspace_id()
        capped = max(1, min(int(limit), 500))
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_events WHERE workspace_id = ?"
                " ORDER BY created_at DESC, id DESC LIMIT ?",
                (workspace, capped),
            ).fetchall()
        events: list[dict[str, Any]] = []
        for row in rows:
            try:
                metadata = json.loads(row["metadata"])
            except (TypeError, json.JSONDecodeError):
                metadata = {}
            events.append(
                {
                    "id": row["id"],
                    "workspace_id": row["workspace_id"],
                    "actor_id": row["actor_id"],
                    "action": row["action"],
                    "target": row["target"],
                    "metadata": metadata,
                    "created_at": row["created_at"],
                }
            )
        return events

    def _scope(self, workspace_id: str | None) -> str:
        return workspace_id or self.default_workspace_id()

    def _get_meta(self, key: str) -> Any:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        try:
            return json.loads(row["value"])
        except json.JSONDecodeError:
            return None

    def _set_meta(self, key: str, value: dict[str, Any]) -> None:
        encoded = json.dumps(value, separators=(",", ":"), sort_keys=True)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, encoded),
            )

    def _merged(
        self,
        key: str,
        defaults: dict[str, Any],
        patch: dict[str, Any],
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        stored = self._get_meta(f"workspace:{self._scope(workspace_id)}:{key}")
        current = dict(defaults)
        if isinstance(stored, dict):
            current.update(stored)
        for name in current:
            if name in patch:
                current[name] = patch[name]
        self._set_meta(f"workspace:{self._scope(workspace_id)}:{key}", current)
        return current

    def onboarding(self, workspace_id: str | None = None) -> dict[str, Any]:
        stored = self._get_meta(f"workspace:{self._scope(workspace_id)}:onboarding")
        current = dict(_ONBOARDING_DEFAULTS)
        if isinstance(stored, dict):
            current.update(stored)
        return current

    def update_onboarding(
        self, patch: dict[str, Any], workspace_id: str | None = None
    ) -> dict[str, Any]:
        return self._merged("onboarding", _ONBOARDING_DEFAULTS, patch, workspace_id)

    def settings(self, workspace_id: str | None = None) -> dict[str, Any]:
        stored = self._get_meta(f"workspace:{self._scope(workspace_id)}:settings")
        current = dict(_SETTINGS_DEFAULTS)
        if isinstance(stored, dict):
            current.update(stored)
        return current

    def update_settings(
        self, patch: dict[str, Any], workspace_id: str | None = None
    ) -> dict[str, Any]:
        return self._merged("settings", _SETTINGS_DEFAULTS, patch, workspace_id)
