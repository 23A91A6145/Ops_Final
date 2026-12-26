from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ops import __version__
from ops.auth.service import AuthError, AuthStore
from ops.catalog.refresh import refresh_catalog
from ops.catalog.releases import ReleaseClient
from ops.config import AppConfig, ConfigError, default_config, load_config, merge_config
from ops.data.ownership import DEFAULT_WORKSPACE_ID
from ops.diagnostics import collect_files, preview, write_bundle
from ops.disk import audit as disk_audit
from ops.disk import trace_paths
from ops.gate.cost_gate import GateError, GateMode
from ops.gate.privacy import classify_path
from ops.gateway.routes import _capacities, _files_for_plan, _plan_policy, deadline_epoch
from ops.gateway.security import binding_error
from ops.gateway.state import GatewayState, agent_run_key
from ops.hub.service import HubService
from ops.paths import resource_path
from ops.planner.deadline import plan_schedule
from ops.planner.estimate import estimate_steps
from ops.providers.base import ChatMessage, ChatRequest, ProviderError
from ops.quota.forecast import UsageSample, forecast_exhaustion
from ops.report.savings import build_savings_report
from ops.secrets.store import SecretStore
from ops.service import GatewayService, ServiceError
from ops.version_info import build_info


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ops", description="Adaptive model optimizer")
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command")

    serve = subparsers.add_parser("serve", help="run the local gateway")
    serve.add_argument("--config")
    serve.add_argument("--mock", action="store_true")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)

    start = subparsers.add_parser("start", help="start the gateway in the background")
    start.add_argument("--config")
    start.add_argument("--mock", action="store_true")
    start.add_argument("--host")
    start.add_argument("--port", type=int)

    stop = subparsers.add_parser("stop", help="stop the managed gateway")
    stop.add_argument("--config")
    stop.add_argument("--force", action="store_true")

    restart = subparsers.add_parser("restart", help="restart the managed gateway")
    restart.add_argument("--config")
    restart.add_argument("--mock", action="store_true")
    restart.add_argument("--host")
    restart.add_argument("--port", type=int)
    restart.add_argument("--force", action="store_true")

    logs = subparsers.add_parser("logs", help="show managed gateway logs")
    logs.add_argument("--config")
    logs.add_argument("--lines", type=int, default=100)
    logs.add_argument("--follow", "-f", action="store_true")

    keys = subparsers.add_parser("keys", help="manage provider secrets")
    key_sub = keys.add_subparsers(dest="key_command", required=True)
    key_set = key_sub.add_parser("set", help="store a provider secret")
    key_set.add_argument("provider")
    key_set.add_argument("--config")
    key_set.add_argument("--from-env", dest="from_env")
    key_sub.add_parser("list", help="list providers with a secret").add_argument("--config")
    key_remove = key_sub.add_parser("remove", help="remove a provider secret")
    key_remove.add_argument("provider")
    key_remove.add_argument("--config")

    db = subparsers.add_parser("db", help="manage database migrations")
    db_sub = db.add_subparsers(dest="db_command", required=True)
    db_upgrade = db_sub.add_parser("upgrade", help="apply migrations")
    db_upgrade.add_argument("--config")
    db_upgrade.add_argument("--revision", default="head")
    db_upgrade.add_argument("--no-backup", action="store_true", help="skip automatic SQLite backup")
    db_downgrade = db_sub.add_parser("downgrade", help="roll back migrations")
    db_downgrade.add_argument("--config")
    db_downgrade.add_argument("--revision", default="base")
    db_downgrade.add_argument(
        "--no-backup", action="store_true", help="skip automatic SQLite backup"
    )
    db_downgrade.add_argument("--yes", action="store_true", help="confirm destructive downgrade")
    db_current = db_sub.add_parser("current", help="show the current revision")
    db_current.add_argument("--config")
    db_backup = db_sub.add_parser("backup", help="copy the configured SQLite database")
    db_backup.add_argument("--config")
    db_integrity = db_sub.add_parser("integrity-check", help="check SQLite database integrity")
    db_integrity.add_argument("--config")
    db_restore = db_sub.add_parser("restore", help="restore a SQLite database from backup")
    db_restore.add_argument("backup_file")
    db_restore.add_argument("--config")
    db_restore.add_argument("--yes", action="store_true", help="confirm destructive restore")

    models = subparsers.add_parser("models", help="manage the model catalogue")
    model_sub = models.add_subparsers(dest="model_command", required=True)
    model_refresh = model_sub.add_parser("refresh", help="refresh models from enabled providers")
    model_refresh.add_argument("--config")
    model_list = model_sub.add_parser("list", help="list cached models")
    model_list.add_argument("--config")
    model_list.add_argument("--provider")

    smoke = subparsers.add_parser("smoke", help="send a smoke request to one provider")
    smoke.add_argument("--provider", required=True)
    smoke.add_argument("--model")
    smoke.add_argument("--config")

    quota = subparsers.add_parser("quota", help="show remaining quota and next reset")
    quota.add_argument("--config")
    quota.add_argument("--provider")
    quota.add_argument("--model")

    hub = subparsers.add_parser("hub", help="manage the local Data Hub")
    hub_sub = hub.add_subparsers(dest="hub_command", required=True)
    for name in ("catalog", "limits", "price", "bench", "news", "priors", "stale"):
        hub_sub.add_parser(name, help=f"run the {name} ingester").add_argument("--config")
    hub_show = hub_sub.add_parser("show", help="show provenance for one model")
    hub_show.add_argument("model")
    hub_show.add_argument("--config")
    schedule = hub_sub.add_parser("schedule", help="manage the manual collector schedule")
    schedule_sub = schedule.add_subparsers(dest="schedule_command", required=True)
    for name in ("on", "off", "status"):
        schedule_sub.add_parser(name, help=f"collector schedule {name}").add_argument("--config")
    daemon = schedule_sub.add_parser("daemon", help="run the collector loop")
    daemon.add_argument("--config")
    daemon.add_argument("--once", action="store_true")

    doctor = subparsers.add_parser("doctor", help="diagnose the local environment")
    doctor.add_argument("--config")
    doctor.add_argument(
        "--bundle",
        nargs="?",
        const="",
        help="write a redacted diagnostics zip (default .ops/diagnostics-<time>.zip)",
    )
    doctor.add_argument("--preview", action="store_true", help="preview redacted bundle contents")
    doctor.add_argument("--disk", action="store_true", help="report per-component disk usage")

    status = subparsers.add_parser("status", help="show service, quota, and provider status")
    status.add_argument("--config")

    version = subparsers.add_parser("version", help="show version, commit, and build date")
    version.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    update = subparsers.add_parser("update", help="check GitHub Releases for a newer version")
    update.add_argument("--check", action="store_true", help="check now (default action)")
    update.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    update.add_argument("--config")

    completion = subparsers.add_parser("completion", help="print shell completion setup")
    completion.add_argument("shell", choices=("bash", "zsh", "fish"))

    purge = subparsers.add_parser("purge", help="delete selected local Ops state")
    purge.add_argument("--config")
    purge.add_argument("--logs", action="store_true", help="delete gateway and collector logs")
    purge.add_argument("--cache", action="store_true", help="delete update and research caches")
    purge.add_argument("--reports", action="store_true", help="delete reports and eval output")
    purge.add_argument(
        "--traces",
        action="store_true",
        help="delete explain/collector traces and logs",
    )
    purge.add_argument("--auth", action="store_true", help="delete local Studio accounts")
    purge.add_argument("--all", action="store_true", help="logs, cache, and reports (not auth)")
    purge.add_argument(
        "--older-than",
        type=float,
        metavar="DAYS",
        help="only delete files older than DAYS",
    )
    purge.add_argument("--yes", action="store_true", help="confirm deletion")
    purge.add_argument("--dry-run", action="store_true", help="list targets without deleting")

    init = subparsers.add_parser("init", help="create ops.project.yaml with inferred defaults")
    init.add_argument("--config")
    init.add_argument("--root", default=".")
    init.add_argument("--name")

    variables = subparsers.add_parser("vars", help="manage project and global variables")
    variable_sub = variables.add_subparsers(dest="vars_command", required=True)
    var_list = variable_sub.add_parser("list", help="list variable names and status")
    var_list.add_argument("--config")
    var_list.add_argument("--root", default=".")
    var_set = variable_sub.add_parser("set", help="set a variable value")
    var_set.add_argument("name")
    var_set.add_argument("value")
    var_set.add_argument("--config")
    var_set.add_argument("--root", default=".")
    var_set.add_argument("--secret", action="store_true")
    var_unset = variable_sub.add_parser("unset", help="remove a variable value")
    var_unset.add_argument("name")
    var_unset.add_argument("--config")
    var_unset.add_argument("--root", default=".")
    var_import = variable_sub.add_parser("import", help="import a restricted .env file")
    var_import.add_argument("path")
    var_import.add_argument("--config")
    var_import.add_argument("--root", default=".")
    var_import.add_argument("--confirm", action="store_true")
    var_import.add_argument("--dry-run", action="store_true")

    files = subparsers.add_parser("files", help="manage upload sessions")
    file_sub = files.add_subparsers(dest="files_command", required=True)
    file_sub.add_parser("list", help="list upload sessions").add_argument("--config")
    file_explain = file_sub.add_parser("explain", help="show an upload manifest")
    file_explain.add_argument("session_id")
    file_explain.add_argument("--config")
    file_delete = file_sub.add_parser("delete", help="delete an upload session")
    file_delete.add_argument("session_id")
    file_delete.add_argument("--config")

    index = subparsers.add_parser("index", help="manage the local repository index")
    index_sub = index.add_subparsers(dest="index_command", required=True)
    index_build = index_sub.add_parser("build", help="index files under a root")
    index_build.add_argument("--config")
    index_build.add_argument("--root", default=".")
    index_search = index_sub.add_parser("search", help="search indexed chunks")
    index_search.add_argument("query")
    index_search.add_argument("--config")
    index_search.add_argument("--top-k", type=int)
    index_sub.add_parser("stats", help="show index statistics").add_argument("--config")

    context = subparsers.add_parser("context", help="preview token-diet context")
    context_sub = context.add_subparsers(dest="context_command", required=True)
    context_preview = context_sub.add_parser("preview", help="build a context preview")
    context_preview.add_argument("task")
    context_preview.add_argument("--config")
    context_preview.add_argument("--root", default=".")
    context_preview.add_argument("--budget", type=int)

    task = subparsers.add_parser("task", help="submit and inspect tasks")
    task_sub = task.add_subparsers(dest="task_command", required=True)
    task_submit = task_sub.add_parser("submit", help="create a task from a prompt and local files")
    task_submit.add_argument("text")
    task_submit.add_argument("--config")
    task_submit.add_argument("--root", default=".")
    task_submit.add_argument("--files", nargs="*", default=[])
    task_submit.add_argument("--deadline")
    task_status = task_sub.add_parser("status", help="show task status")
    task_status.add_argument("task_id")
    task_status.add_argument("--config")

    explain = subparsers.add_parser("explain", help="inspect routing decisions")
    explain.add_argument("--last", action="store_true")
    explain.add_argument("--session")
    explain.add_argument("--request")
    explain.add_argument("--limit", type=int, default=5)
    explain.add_argument("--config")

    verify = subparsers.add_parser("verify", help="run project verification checks")
    verify.add_argument("--root", default=".")
    verify.add_argument("--check", action="append", default=[])
    verify.add_argument("--config")

    agent = subparsers.add_parser("agent", help="run and resume the agent orchestrator")
    agent_sub = agent.add_subparsers(dest="agent_command", required=True)
    agent_run = agent_sub.add_parser("run", help="run a multi-step agent task")
    agent_run.add_argument("text")
    agent_run.add_argument("--config")
    agent_run.add_argument("--root", default=".")
    agent_run.add_argument("--session")
    agent_run.add_argument("--verify", action="store_true")
    agent_run.add_argument("--mock", action="store_true")
    agent_resume = agent_sub.add_parser("resume", help="resume a session from its checkpoint")
    agent_resume.add_argument("session_id")
    agent_resume.add_argument("--config")
    agent_resume.add_argument("--verify", action="store_true")
    agent_resume.add_argument("--mock", action="store_true")
    agent_demo = agent_sub.add_parser("demo", help="run the forced-limit switch demo")
    agent_demo.add_argument("--config")
    agent_demo.add_argument("--root", default=".")
    agent_demo.add_argument("--session", default="demo-forced-limit")
    agent_demo.add_argument("--verify", action="store_true")
    agent_demo.add_argument("--mock", action="store_true")

    memory = subparsers.add_parser("memory", help="show or compact session memory files")
    memory_sub = memory.add_subparsers(dest="memory_command", required=True)
    memory_show = memory_sub.add_parser("show", help="show PLAN/MEMORY/DECISIONS/QUOTA")
    memory_show.add_argument("session_id")
    memory_show.add_argument("--config")
    memory_show.add_argument("--mock", action="store_true")
    memory_compact = memory_sub.add_parser("compact", help="deduplicate memory files")
    memory_compact.add_argument("session_id")
    memory_compact.add_argument("--config")
    memory_compact.add_argument("--mock", action="store_true")

    checkpoint = subparsers.add_parser("checkpoint", help="inspect session checkpoints")
    checkpoint_sub = checkpoint.add_subparsers(dest="checkpoint_command", required=True)
    checkpoint_list = checkpoint_sub.add_parser("list", help="list checkpoints")
    checkpoint_list.add_argument("--session")
    checkpoint_list.add_argument("--limit", type=int, default=20)
    checkpoint_list.add_argument("--config")
    checkpoint_show = checkpoint_sub.add_parser("show", help="show the latest checkpoint")
    checkpoint_show.add_argument("session_id")
    checkpoint_show.add_argument("--config")

    plan = subparsers.add_parser("plan", help="plan a task against a deadline")
    plan.add_argument("text")
    plan.add_argument("--deadline", required=True)
    plan.add_argument("--config")
    plan.add_argument("--root", default=".")
    plan.add_argument("--session")
    plan.add_argument("--private", action="store_true")
    plan.add_argument("--allow-paid", action="store_true")
    plan.add_argument("--mock", action="store_true")
    plan.add_argument("--files", nargs="*", default=[])

    forecast = subparsers.add_parser("forecast", help="forecast quota exhaustion")
    forecast.add_argument("--config")
    forecast.add_argument("--provider")
    forecast.add_argument("--model")

    private = subparsers.add_parser("private", help="show privacy policy and classify a path")
    private.add_argument("--config")
    private.add_argument("--path")
    private.add_argument("--root", default=".")

    report = subparsers.add_parser("report", help="show savings against a baseline model")
    report.add_argument("--config")
    report.add_argument("--days", type=int)
    report.add_argument("--limit", type=int, default=1000)

    eval_parser = subparsers.add_parser("eval", help="run an offline evaluation suite")
    eval_parser.add_argument("--suite", choices=("smoke", "router"), default="smoke")
    eval_parser.add_argument("--mock", action="store_true")
    eval_parser.add_argument("--output")
    eval_parser.add_argument("--config")

    gate = subparsers.add_parser("gate", help="inspect the cost gate")
    gate_sub = gate.add_subparsers(dest="gate_command", required=True)
    gate_sub.add_parser("status", help="show mode, spend, and consents").add_argument("--config")
    consent = gate_sub.add_parser("consent", help="grant paid consent for a session")
    consent.add_argument("session_id")
    consent.add_argument("--config")
    estimate = gate_sub.add_parser("estimate", help="estimate a model call and gate decision")
    estimate.add_argument("model")
    estimate.add_argument("--prompt-tokens", type=int, default=0)
    estimate.add_argument("--completion-tokens", type=int, default=0)
    estimate.add_argument("--session")
    estimate.add_argument("--config")

    auth = subparsers.add_parser("auth", help="manage local Studio accounts")
    auth_sub = auth.add_subparsers(dest="auth_command", required=True)
    auth_sub.add_parser("status", help="show account setup status").add_argument("--config")
    auth_reset = auth_sub.add_parser("reset", help="create or reset a local account password")
    auth_reset.add_argument("--email", default="admin@localhost")
    auth_reset.add_argument("--password")
    auth_reset.add_argument("--config")
    return parser


def _config_from_args(args: argparse.Namespace, *, mock: bool = False) -> AppConfig:
    if getattr(args, "config", None):
        config = load_config(args.config)
    else:
        config = default_config(mock=mock)
    if mock:
        config = merge_config(config, {"providers": {"mock": {"enabled": True}}})
    return config


def _close_registry(state: GatewayState) -> None:
    """Close provider clients, tolerating a client bound to a finished loop."""

    try:
        asyncio.run(state.registry.aclose())
    except RuntimeError:
        pass


def _state(args: argparse.Namespace, *, mock: bool = False) -> GatewayState:
    config = _config_from_args(args, mock=mock)
    state = GatewayState(config)
    host = getattr(args, "host", None)
    port = getattr(args, "port", None)
    if host:
        state.config.server.host = host
    if port:
        state.config.server.port = port
    return state


def _service(
    args: argparse.Namespace,
    *,
    mock: bool | None = None,
    host: str | None = None,
    port: int | None = None,
) -> GatewayService:
    mock_flag = bool(getattr(args, "mock", False)) if mock is None else mock
    config = _config_from_args(args, mock=mock_flag)
    return GatewayService(
        config,
        config_path=getattr(args, "config", None),
        mock=mock_flag,
        host=host if host is not None else getattr(args, "host", None),
        port=port if port is not None else getattr(args, "port", None),
    )


def _command_start(args: argparse.Namespace) -> None:
    service = _service(args)
    try:
        status = service.start()
    except ServiceError as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(status.as_dict(), indent=2, sort_keys=True))


def _command_stop(args: argparse.Namespace) -> None:
    service = _service(args)
    try:
        status = service.stop(force=bool(args.force))
    except ServiceError as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(status.as_dict(), indent=2, sort_keys=True))


def _command_restart(args: argparse.Namespace) -> None:
    probe = _service(args)
    current = probe.status()
    mock = bool(getattr(args, "mock", False)) or probe.recorded_mock()
    host = getattr(args, "host", None) or current.host
    port = getattr(args, "port", None) or current.port
    service = _service(args, mock=mock, host=host, port=port)
    try:
        status = service.restart(force=bool(getattr(args, "force", False)))
    except ServiceError as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(status.as_dict(), indent=2, sort_keys=True))


def _command_logs(args: argparse.Namespace) -> None:
    _service(args).logs(lines=max(1, args.lines), follow=bool(args.follow))


def _command_auth(args: argparse.Namespace) -> None:
    config = _config_from_args(args)
    store = AuthStore(
        config.storage.auth,
        iterations=config.auth.pbkdf2_iterations,
        max_failures=config.auth.max_failures,
        failure_window_seconds=config.auth.failure_window_seconds,
        lockout_seconds=config.auth.lockout_seconds,
        min_password_length=config.auth.min_password_length,
    )
    if args.auth_command == "status":
        print(
            json.dumps(
                {
                    "enabled": config.auth.enabled,
                    "has_users": store.has_users(),
                    "users": store.user_count(),
                },
                sort_keys=True,
            )
        )
        return
    if args.auth_command == "reset":
        password = args.password
        if not password:
            password = getpass.getpass(f"New password for {args.email}: ")
            confirmation = getpass.getpass("Confirm password: ")
            if password != confirmation:
                raise SystemExit("passwords do not match")
        try:
            user = store.set_password(args.email, password, is_admin=True)
        except AuthError as exc:
            raise SystemExit(str(exc)) from exc
        print(json.dumps({"email": user.email, "password_reset": True}, sort_keys=True))
        return
    raise SystemExit("unknown auth command")


def _db_database_url(config: AppConfig) -> str:
    override = os.environ.get("OPS_DATABASE_URL", "").strip()
    if override:
        return override
    database = Path(config.storage.sqlite).resolve()
    database.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{database.as_posix()}"


def _sqlite_database_path(database_url: str) -> Path | None:
    from sqlalchemy.engine import make_url

    try:
        url = make_url(database_url)
    except Exception as exc:
        raise SystemExit("invalid database URL") from exc
    if not url.drivername.startswith("sqlite"):
        return None
    database = url.database
    if not database or database == ":memory:":
        return None
    path = Path(database)
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    else:
        path = path.resolve()
    return path


def _require_sqlite_path(database_url: str, *, action: str) -> Path:
    path = _sqlite_database_path(database_url)
    if path is None:
        if database_url.startswith("sqlite"):
            raise SystemExit(f"ops db {action} does not support in-memory SQLite databases")
        raise SystemExit(f"ops db {action} currently supports SQLite databases only")
    return path


def _copy_sqlite_sidecars(source: Path, destination: Path) -> None:
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{source}{suffix}")
        target = Path(f"{destination}{suffix}")
        if sidecar.exists():
            shutil.copy2(sidecar, target)
        elif target.exists():
            target.unlink()


def _sqlite_integrity_errors(database: Path) -> list[str]:
    import tempfile

    with tempfile.TemporaryDirectory(prefix="ops-dbcheck-") as temp_dir:
        check_db = Path(temp_dir) / database.name
        shutil.copy2(database, check_db)
        connection = sqlite3.connect(f"file:{check_db.as_posix()}?mode=ro&immutable=1", uri=True)
        try:
            errors: list[str] = []
            for pragma in ("quick_check", "integrity_check", "foreign_key_check"):
                rows = connection.execute(f"PRAGMA {pragma}").fetchall()
                values = [str(row[0]) for row in rows]
                if pragma == "foreign_key_check":
                    if values:
                        errors.extend(f"{pragma}: {value}" for value in values)
                    continue
                if values != ["ok"]:
                    errors.extend(f"{pragma}: {value}" for value in values)
            return errors
        finally:
            connection.close()


def _assert_sqlite_integrity(database: Path, *, label: str) -> None:
    try:
        errors = _sqlite_integrity_errors(database)
    except sqlite3.Error as exc:
        raise SystemExit(f"{label} integrity check failed: {exc}") from exc
    if errors:
        details = "; ".join(errors[:5])
        raise SystemExit(f"{label} integrity check failed: {details}")


def _verify_backup_file(backup: Path) -> None:
    if not backup.exists():
        raise SystemExit(f"backup not found: {backup}")
    if not backup.is_file():
        raise SystemExit(f"backup is not a file: {backup}")
    if backup.stat().st_size == 0:
        raise SystemExit(f"backup is empty: {backup}")
    _assert_sqlite_integrity(backup, label="backup")


def _backup_sqlite_database(database: Path, *, verify: bool = True) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    backup = database.with_name(f"{database.name}.bak-{stamp}")
    shutil.copy2(database, backup)
    _copy_sqlite_sidecars(database, backup)
    if verify:
        _verify_backup_file(backup)
    return backup


def _safe_db_detail(exc: Exception) -> str:
    detail = str(exc).strip() or exc.__class__.__name__
    detail = detail.replace("\n", " ").replace("\r", " ")
    if "://" in detail:
        from sqlalchemy.engine import make_url

        try:
            url = make_url(detail)
            if url.password:
                detail = detail.replace(url.password, "***")
        except Exception:
            detail = "database operation error"
    if len(detail) > 200:
        detail = detail[:200] + "..."
    return detail


def _safe_db_call(action: str, func: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return func(*args, **kwargs)
    except SystemExit:
        raise
    except Exception as exc:
        raise SystemExit(f"db {action} failed: {_safe_db_detail(exc)}") from None


def _command_db(args: argparse.Namespace) -> None:
    from alembic import command
    from alembic.config import Config

    config = _config_from_args(args)
    alembic_config = Config(str(resource_path("alembic.ini")))
    alembic_config.set_main_option("script_location", str(resource_path("migrations")))
    database_url = _db_database_url(config)
    alembic_config.attributes["ops_database_url"] = database_url
    sqlite_path = _sqlite_database_path(database_url)

    if args.db_command == "backup":
        database = _require_sqlite_path(database_url, action="backup")
        if not database.exists():
            raise SystemExit(f"database not found: {database}")
        backup = _backup_sqlite_database(database)
        print(json.dumps({"database": str(database), "backup": str(backup)}, sort_keys=True))
        return

    if args.db_command == "integrity-check":
        database = _require_sqlite_path(database_url, action="integrity-check")
        if not database.exists():
            raise SystemExit(f"database not found: {database}")
        try:
            errors = _sqlite_integrity_errors(database)
        except sqlite3.Error as exc:
            payload = {
                "database": str(database),
                "ok": False,
                "errors": [f"integrity_check: {exc.__class__.__name__}"],
            }
            print(json.dumps(payload, sort_keys=True))
            raise SystemExit(1) from None
        payload = {
            "database": str(database),
            "ok": not errors,
            "errors": errors,
        }
        print(json.dumps(payload, sort_keys=True))
        if errors:
            raise SystemExit(1)
        return

    if args.db_command == "restore":
        database = _require_sqlite_path(database_url, action="restore")
        if not args.yes:
            raise SystemExit("restore requires --yes after verifying the backup")
        backup = Path(args.backup_file)
        _verify_backup_file(backup)
        database.parent.mkdir(parents=True, exist_ok=True)
        safety_backup = (
            _backup_sqlite_database(database, verify=False) if database.exists() else None
        )
        shutil.copy2(backup, database)
        _copy_sqlite_sidecars(backup, database)
        _assert_sqlite_integrity(database, label="restored database")
        payload = {
            "database": str(database),
            "restored_from": str(backup),
            "safety_backup": str(safety_backup) if safety_backup else None,
        }
        print(json.dumps(payload, sort_keys=True))
        return

    if args.db_command == "upgrade":
        if sqlite_path is not None and sqlite_path.exists() and not args.no_backup:
            backup = _backup_sqlite_database(sqlite_path)
            print(json.dumps({"backup": str(backup)}, sort_keys=True))
        _safe_db_call("upgrade", command.upgrade, alembic_config, args.revision)
        return

    if args.db_command == "downgrade":
        if args.revision == "base" and not args.yes:
            raise SystemExit("downgrade to base requires --yes after taking a verified backup")
        if sqlite_path is not None and sqlite_path.exists() and not args.no_backup:
            backup = _backup_sqlite_database(sqlite_path)
            print(json.dumps({"backup": str(backup)}, sort_keys=True))
        _safe_db_call("downgrade", command.downgrade, alembic_config, args.revision)
        return

    if args.db_command == "current":
        _safe_db_call("current", command.current, alembic_config, verbose=True)
        return

    raise SystemExit("unknown db command")


def _command_serve(args: argparse.Namespace) -> None:
    import uvicorn

    state = _state(args, mock=args.mock)
    error = binding_error(state.config.server.host, state.config.server.password)
    if error:
        raise SystemExit(error)
    from ops.gateway.app import create_app

    app = create_app(state)
    uvicorn.run(app, host=state.config.server.host, port=state.config.server.port)


def _command_keys(args: argparse.Namespace) -> None:
    config = _config_from_args(args)
    secrets = SecretStore(config.storage.secret_store)
    if args.key_command == "set":
        env_name = config.providers.get(args.provider, None)
        env_var = args.from_env or (env_name.api_key_env if env_name else None)
        if args.from_env:
            value = os.environ.get(args.from_env)
            if not value:
                raise SystemExit(f"environment variable {args.from_env} is empty")
        elif env_var and os.environ.get(env_var):
            value = os.environ[env_var]
        else:
            value = getpass.getpass(f"Secret for {args.provider}: ")
        secrets.set(args.provider, value)
        print(f"stored secret for {args.provider}")
        return
    if args.key_command == "list":
        for provider in sorted(config.providers):
            env_config = config.providers[provider]
            status = "SET" if secrets.has(provider, env_config.api_key_env) else "MISSING"
            print(f"{provider}\t{status}")
        return
    if args.key_command == "remove":
        removed = secrets.delete(args.provider)
        print(
            f"removed secret for {args.provider}" if removed else f"no secret for {args.provider}"
        )
        return
    raise SystemExit("unknown keys command")


def _command_models(args: argparse.Namespace) -> None:
    state = _state(args)
    try:
        if args.model_command == "refresh":
            report = asyncio.run(refresh_catalog(state.registry, state.catalog, state.logger))
            print(json.dumps(report, indent=2))
            return
        models = state.catalog.list_models(args.provider)
        if not models:
            models = [
                model
                for model in state.registry.models()
                if not args.provider or model.provider == args.provider
            ]
        for model in models:
            print(
                json.dumps(
                    {
                        "id": model.id,
                        "provider": model.provider,
                        "free": model.free,
                        "tools": model.tools,
                        "context_window": model.context_window,
                        "fetched_at": model.fetched_at,
                        "source_url": model.source_url,
                    },
                    sort_keys=True,
                )
            )
        return
    finally:
        _close_registry(state)


def _command_smoke(args: argparse.Namespace) -> None:
    state = _state(args, mock=args.provider == "mock")
    try:
        provider = state.registry.get(args.provider)

        async def run_smoke() -> Any:
            model = args.model
            if not model:
                capabilities = provider.capabilities()
                if not capabilities:
                    capabilities = await provider.list_models()
                if not capabilities:
                    raise SystemExit(
                        f"no models configured for {args.provider}; "
                        "run 'ops models refresh' or pass --model"
                    )
                model = capabilities[0].id
            request = ChatRequest(
                model=model,
                messages=[ChatMessage(role="user", content="Say OK and nothing else.")],
            )
            return await provider.chat(request, model)

        try:
            response = asyncio.run(run_smoke())
        except ProviderError as exc:
            raise SystemExit(f"{args.provider}: {exc.message}") from exc
        message = response.choices[0].message if response.choices else {}
        print(
            json.dumps(
                {
                    "provider": response.provider,
                    "model": response.provider_model,
                    "answer": message,
                },
                indent=2,
            )
        )
    finally:
        _close_registry(state)


def _command_doctor(args: argparse.Namespace) -> None:
    import keyring

    state = _state(args)
    service = _service(args)
    service_status = service.status()
    versions: dict[str, str] = {"python": platform.python_version()}
    for name, command in {
        "opencode": ["opencode", "--version"],
        "ollama": ["ollama", "--version"],
    }.items():
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
            versions[name] = (
                (result.stdout or result.stderr).strip().splitlines()[0]
                if (result.stdout or result.stderr)
                else "unknown"
            )
        except (OSError, subprocess.SubprocessError):
            versions[name] = "not found"
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, str]] = []

    def add_check(name: str, status: str, detail: str, severity: str = "warning") -> None:
        checks.append({"name": name, "status": status, "detail": detail})
        if status == "fail":
            issues.append({"severity": "error", "check": name, "detail": detail})
        elif status == "warn":
            issues.append({"severity": severity, "check": name, "detail": detail})

    python_ok = platform.python_version_tuple() >= ("3", "12")
    add_check(
        "python",
        "ok" if python_ok else "fail",
        platform.python_version() if python_ok else "Ops requires Python 3.12+",
    )
    add_check("config", "ok", "configuration loaded")
    add_check(
        "service",
        "ok" if service_status.healthy else ("warn" if service_status.running else "ok"),
        service_status.detail,
    )
    if not service_status.running:
        port_free = service.port_available()
        add_check(
            "port",
            "ok" if port_free else "warn",
            f"{service.host}:{service.port} is {'available' if port_free else 'in use'}",
        )
    try:
        backend = keyring.get_keyring()
        add_check("keyring", "ok", type(backend).__name__)
    except Exception as exc:  # pragma: no cover - backend-specific failures
        add_check("keyring", "warn", f"keyring unavailable: {type(exc).__name__}")
    usage = shutil.disk_usage(Path.cwd())
    free_gib = usage.free / (1024**3)
    add_check(
        "disk",
        "warn" if free_gib < 1.0 else "ok",
        f"{free_gib:.1f} GiB free under {Path.cwd()}",
    )
    provider_health = state.registry.health()
    add_check(
        "providers",
        "ok" if state.config.enabled_providers() else "warn",
        f"enabled: {', '.join(state.config.enabled_providers()) or 'none'}; "
        "network probes are skipped by default",
    )
    stale_limits = state.limits.warnings()
    add_check(
        "limits",
        "warn" if stale_limits else "ok",
        f"{len(state.limits.all())} rules, {len(stale_limits)} warnings",
    )
    add_check(
        "clock",
        "ok",
        f"system UTC {datetime.now(UTC).isoformat()}; network clock skew not checked offline",
    )
    report: dict[str, Any] = {
        "version": __version__,
        "versions": versions,
        "checks": checks,
        "issues": issues,
        "config_providers": state.config.enabled_providers(),
        "provider_health": provider_health,
        "catalog_models": state.catalog.count(),
        "limit_rules": len(state.limits.all()),
        "limit_warnings": stale_limits,
        "secret_store": str(Path(state.config.storage.secret_store)),
        "keys": {
            provider: state.secrets.has(provider, state.config.providers[provider].api_key_env)
            for provider in state.config.providers
        },
        "service": service_status.as_dict(),
    }
    if getattr(args, "disk", False):
        report["disk"] = disk_audit(state.config)
    bundle_requested = getattr(args, "bundle", None) is not None
    files = collect_files(
        state.config,
        doctor_report=report,
        service_status=service_status.as_dict(),
    )
    if bundle_requested:
        destination = getattr(args, "bundle", "") or str(
            Path(state.config.service.pid_file).parent
            / f"diagnostics-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}.zip"
        )
        path = write_bundle(destination, files)
        report["bundle"] = {
            "path": str(path),
            "bytes": path.stat().st_size,
            "files": sorted(files),
            "redacted": True,
        }
    if getattr(args, "preview", False):
        report["bundle_preview"] = preview(files, chars=400).as_dict()
    print(json.dumps(report, indent=2, sort_keys=True))
    _close_registry(state)


def _command_status(args: argparse.Namespace) -> None:
    service = _service(args)
    status = service.status()
    state = _state(args, mock=bool(status.running and service.recorded_mock()))
    report = {
        "service": status.as_dict(),
        "providers": state.registry.health(),
        "quota": state.tracker.snapshot(),
        "catalog_models": state.catalog.count(),
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    _close_registry(state)


def _command_quota(args: argparse.Namespace) -> None:
    state = _state(args)
    rows: list[dict[str, Any]] = []
    for rule in state.limits.all():
        if args.provider and rule.provider != args.provider:
            continue
        if args.model and rule.model not in {args.model, "*"}:
            continue
        remaining = state.tracker.remaining(rule.provider, rule.model)
        rows.append(
            {
                **remaining,
                "reset_rule": rule.reset_rule,
                "source_url": rule.source_url,
                "verified_on": rule.verified_on,
                "confidence": rule.confidence,
                "forecasts": [
                    item.as_dict()
                    for item in forecast_exhaustion(rule.provider, rule.model, state.tracker, rule)
                ],
            }
        )
    print(json.dumps({"quota": rows}, indent=2, sort_keys=True))
    _close_registry(state)


def _command_hub(args: argparse.Namespace) -> None:
    service = HubService(_config_from_args(args))
    try:
        if args.hub_command in {"catalog", "limits", "price", "bench", "news"}:
            report = getattr(service, args.hub_command)()
            payload: dict[str, Any] | list[dict[str, Any]] = report.as_dict()
        elif args.hub_command == "priors":
            payload = service.priors().as_dict()
        elif args.hub_command == "show":
            payload = service.show(args.model)
        elif args.hub_command == "stale":
            payload = {"stale": service.stale()}
        elif args.hub_command == "schedule":
            command = args.schedule_command
            if command == "on":
                payload = service.schedule_on()
            elif command == "off":
                payload = service.schedule_off()
            elif command == "status":
                payload = service.schedule_status()
            else:
                payload = service.daemon(once=args.once)
        else:
            raise SystemExit(f"unknown hub command: {args.hub_command}")
        print(json.dumps(payload, indent=2, sort_keys=True))
    finally:
        asyncio.run(service.state.registry.aclose())


def _command_init(args: argparse.Namespace) -> None:
    state = _state(args)
    from ops.project.profile import init_project

    profile = init_project(Path(args.root), name=args.name, write=True)
    print(json.dumps(profile.as_dict(), indent=2, sort_keys=True))
    _close_registry(state)


def _command_vars(args: argparse.Namespace) -> None:
    state = _state(args)
    from ops.vars.manager import VariableManager

    manager = VariableManager(state.config, project_root=args.root, secrets=state.secrets)
    if args.vars_command == "list":
        payload: Any = [item.as_dict() for item in manager.list()]
    elif args.vars_command == "set":
        manager.set(args.name, args.value, secret=True if args.secret else None)
        payload = {"name": args.name, "status": "SET", "secret": bool(args.secret)}
    elif args.vars_command == "unset":
        payload = {"name": args.name, "removed": manager.unset(args.name)}
    elif args.vars_command == "import":
        confirm = bool(args.confirm) and not args.dry_run
        payload = manager.import_env(args.path, confirm=confirm).as_dict()
    else:
        raise SystemExit(f"unknown vars command: {args.vars_command}")
    print(json.dumps(payload, indent=2, sort_keys=True))
    _close_registry(state)


def _command_files(args: argparse.Namespace) -> None:
    state = _state(args)
    if args.files_command == "list":
        payload: Any = {"sessions": state.uploads.list_sessions()}
    elif args.files_command == "explain":
        manifest = state.uploads.explain(args.session_id)
        if manifest is None:
            raise SystemExit(f"upload session not found: {args.session_id}")
        payload = manifest.as_dict()
    elif args.files_command == "delete":
        deleted = state.uploads.delete_session(args.session_id)
        payload = {"session_id": args.session_id, "deleted": deleted}
    else:
        raise SystemExit(f"unknown files command: {args.files_command}")
    print(json.dumps(payload, indent=2, sort_keys=True))
    _close_registry(state)


def _command_index(args: argparse.Namespace) -> None:
    state = _state(args)
    if args.index_command == "stats":
        payload: Any = state.index.stats()
    elif args.index_command == "search":
        payload = [
            item.as_dict()
            for item in state.index.search(args.query, top_k=args.top_k or state.config.index.top_k)
        ]
    elif args.index_command == "build":
        root = Path(args.root).resolve()
        from ops.index.retrieve import discover_index_paths
        from ops.project.profile import init_project, load_profile

        profile_path = root / "ops.project.yaml"
        profile = load_profile(root) if profile_path.exists() else init_project(root, write=False)
        paths = discover_index_paths(root, profile.index.exclude_globs)
        report = state.index.index(root, paths, exclude_globs=profile.index.exclude_globs)
        payload = report.as_dict()
    else:
        raise SystemExit(f"unknown index command: {args.index_command}")
    print(json.dumps(payload, indent=2, sort_keys=True))
    _close_registry(state)


def _command_context(args: argparse.Namespace) -> None:
    state = _state(args)
    root = state.tasks.resolve_project_root(args.root)
    if state.config.index.enabled:
        from ops.index.retrieve import discover_index_paths

        paths = discover_index_paths(root, state.config.index.exclude_globs)
        state.index.index(root, paths, exclude_globs=state.config.index.exclude_globs)
    context = state.context.build(args.task, token_budget=args.budget)
    print(json.dumps(context.as_dict() | {"project_root": str(root)}, indent=2, sort_keys=True))
    _close_registry(state)


def _command_task(args: argparse.Namespace) -> None:
    state = _state(args)
    if args.task_command == "status":
        payload: Any = state.tasks.get(args.task_id).as_dict()
    elif args.task_command == "submit":
        import base64

        from ops.tasks.api import TaskCreate, UploadPayload

        files = []
        for name in args.files:
            path = Path(name)
            files.append(
                UploadPayload(
                    name=path.name,
                    content_base64=base64.b64encode(path.read_bytes()).decode("ascii"),
                )
            )
        payload = state.tasks.submit(
            TaskCreate(
                text=args.text,
                project_root=args.root,
                files=files,
                deadline=args.deadline,
            )
        ).as_dict()
    else:
        raise SystemExit(f"unknown task command: {args.task_command}")
    print(json.dumps(payload, indent=2, sort_keys=True))
    _close_registry(state)


def _command_explain(args: argparse.Namespace) -> None:
    state = _state(args)
    if args.session:
        entries = state.decisions.session(args.session, limit=args.limit)
    elif args.request:
        entries = state.decisions.request(args.request)
    else:
        entries = state.decisions.latest(count=args.limit)
    print(json.dumps({"decisions": entries}, indent=2, sort_keys=True))
    _close_registry(state)


def _command_verify(args: argparse.Namespace) -> None:
    state = _state(args)
    checks = args.check or state.config.verifier.default_checks
    report = state.verifier.verify_project(args.root, checks=checks)
    print(json.dumps(report.as_dict(), indent=2, sort_keys=True))
    _close_registry(state)


def _command_agent(args: argparse.Namespace) -> None:
    from ops.agents.demo import run_forced_limit_demo

    state = _state(args, mock=bool(getattr(args, "mock", False)))
    try:
        if args.agent_command == "run":
            orchestrator = state.build_orchestrator(with_verifier=bool(args.verify))
            run = asyncio.run(
                orchestrator.run(
                    args.text,
                    project_root=args.root,
                    session_id=args.session,
                )
            )
            state.agent_runs[agent_run_key(run.workspace_id, run.session_id)] = orchestrator
            payload: Any = run.as_dict()
        elif args.agent_command == "resume":
            orchestrator = state.agent_runs.get(
                agent_run_key(DEFAULT_WORKSPACE_ID, args.session_id)
            ) or state.build_orchestrator(with_verifier=bool(args.verify))
            run = asyncio.run(orchestrator.resume(args.session_id))
            state.agent_runs[agent_run_key(run.workspace_id, run.session_id)] = orchestrator
            payload = run.as_dict()
        elif args.agent_command == "demo":
            verifier = state._agent_verifier if args.verify else None
            payload = asyncio.run(
                run_forced_limit_demo(
                    state.config,
                    project_root=args.root,
                    session_id=args.session,
                    verifier=verifier,
                )
            )
        else:
            raise SystemExit(f"unknown agent command: {args.agent_command}")
        print(json.dumps(payload, indent=2, sort_keys=True))
    finally:
        _close_registry(state)


def _command_memory(args: argparse.Namespace) -> None:
    state = _state(args, mock=bool(getattr(args, "mock", False)))
    try:
        if args.memory_command == "show":
            payload: Any = {
                "session_id": args.session_id,
                "files": state.memory_store.show(args.session_id),
            }
        elif args.memory_command == "compact":
            payload = state.memory_store.compact(args.session_id).as_dict()
        else:
            raise SystemExit(f"unknown memory command: {args.memory_command}")
        print(json.dumps(payload, indent=2, sort_keys=True))
    finally:
        _close_registry(state)


def _command_checkpoint(args: argparse.Namespace) -> None:
    state = _state(args)
    try:
        if args.checkpoint_command == "list":
            checkpoints = state.checkpoints.list(args.session, limit=args.limit)
            payload: Any = {
                "session_id": args.session,
                "checkpoints": [checkpoint.as_dict() for checkpoint in checkpoints],
            }
        elif args.checkpoint_command == "show":
            checkpoint = state.checkpoints.latest(args.session_id)
            if checkpoint is None:
                raise SystemExit(f"no checkpoint for session: {args.session_id}")
            payload = checkpoint.as_dict()
        else:
            raise SystemExit(f"unknown checkpoint command: {args.checkpoint_command}")
        print(json.dumps(payload, indent=2, sort_keys=True))
    finally:
        _close_registry(state)


def _command_plan(args: argparse.Namespace) -> None:
    state = _state(args, mock=bool(getattr(args, "mock", False)))
    now = time.time()
    try:
        deadline = deadline_epoch(args.deadline, now=now)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    files_meta: list[dict[str, object]] = []
    for name in args.files:
        path = Path(name)
        if not path.is_absolute():
            path = Path(args.root) / name
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        files_meta.append({"path": name, "size": size})
    payload: dict[str, Any] = {
        "project_root": args.root,
        "files": files_meta,
        "private": bool(args.private),
        "session_id": args.session,
    }
    files = _files_for_plan(state, payload)
    settings = state.config.planner
    steps = estimate_steps(
        args.text,
        files=files,
        max_steps=settings.max_steps,
        safety_multiplier=settings.safety_multiplier,
        tokens_per_file_kib=settings.tokens_per_file_kib,
        base_step_seconds=settings.base_step_seconds,
        seconds_per_1k_tokens=settings.seconds_per_1k_tokens,
        p90_spread=settings.p90_spread,
    )
    policy = _plan_policy(state, payload)
    if args.allow_paid and state.cost_gate.mode != GateMode.FREE_ONLY:
        policy = replace(policy, paid_consent=True, require_paid_consent=False)
    plan = plan_schedule(
        args.text,
        steps,
        _capacities(state, now=now),
        now=now,
        deadline=deadline,
        policy=policy,
    )
    print(json.dumps(plan.as_dict(), indent=2, sort_keys=True))
    _close_registry(state)


def _command_forecast(args: argparse.Namespace) -> None:
    state = _state(args)
    now = time.time()
    horizon = state.config.forecast.horizon_hours * 3600.0
    rows: list[dict[str, Any]] = []
    for rule in state.limits.all():
        if args.provider and rule.provider != args.provider:
            continue
        if args.model and rule.model not in {args.model, "*"}:
            continue
        events = state.quota_store.events_since(
            rule.provider, rule.model, now - max(horizon, 86400.0)
        )
        samples = [
            UsageSample(float(item["occurred_at"]), int(item.get("request_count") or 0))
            for item in events
        ]
        settings = state.config.forecast
        rows.extend(
            item.as_dict()
            for item in forecast_exhaustion(
                rule.provider,
                rule.model,
                state.tracker,
                rule,
                now=datetime.fromtimestamp(now, tz=UTC),
                samples=samples,
                alpha=settings.alpha,
                min_samples=settings.min_samples,
                prior_rate_per_hour=settings.prior_rate_per_hour,
                p90_rate_factor=settings.p90_rate_factor,
            )
        )
    print(json.dumps({"forecasts": rows, "is_estimate": True}, indent=2, sort_keys=True))
    _close_registry(state)


def _command_private(args: argparse.Namespace) -> None:
    state = _state(args)
    result: dict[str, Any] = state.privacy.as_dict()
    if args.path:
        path = Path(args.path)
        root = Path(args.root) if path.is_absolute() else None
        result["path"] = classify_path(
            path, patterns=state.privacy.private_patterns, root=root
        ).as_dict()
    print(json.dumps(result, indent=2, sort_keys=True))
    _close_registry(state)


def _command_report(args: argparse.Namespace) -> None:
    state = _state(args)
    settings = state.config.report
    days = args.days or settings.default_days
    report = build_savings_report(
        state.decisions.all(limit=max(1, args.limit)),
        state.catalog,
        days=days,
        baseline_model=settings.baseline_model,
        baseline_price_in_usd_per_1k=settings.baseline_price_in_usd_per_1k,
        baseline_price_out_usd_per_1k=settings.baseline_price_out_usd_per_1k,
        seconds_saved_per_switch=settings.seconds_saved_per_switch,
    )
    print(json.dumps(report.as_dict(), indent=2, sort_keys=True))
    _close_registry(state)


def _command_gate(args: argparse.Namespace) -> None:
    state = _state(args)
    gate = state.cost_gate
    if args.gate_command == "consent":
        try:
            consent = gate.grant_consent(args.session_id)
        except GateError as exc:
            raise SystemExit(str(exc)) from exc
        payload: Any = consent.as_dict()
    elif args.gate_command == "estimate":
        info = state.catalog.get(args.model) or state.registry.find_model(args.model)
        if info is None:
            raise SystemExit(f"model not found: {args.model}")
        estimate = gate.estimate(
            info.provider,
            args.model,
            prompt_tokens=args.prompt_tokens,
            completion_tokens=args.completion_tokens,
            price_in_usd_per_1k=info.price_in,
            price_out_usd_per_1k=info.price_out,
            free=bool(info.free),
        )
        decision = gate.decide(estimate, session_id=args.session)
        payload = {"estimate": estimate.as_dict(), "decision": decision.as_dict()}
    else:
        payload = gate.snapshot()
    print(json.dumps(payload, indent=2, sort_keys=True))
    _close_registry(state)


def _command_version(args: argparse.Namespace) -> None:
    info = build_info()
    if args.json:
        print(json.dumps(info, indent=2, sort_keys=True))
        return
    print(f"Ops {info['version']}")
    print(f"commit: {info['commit']}")
    print(f"build:  {info['build_date']}")
    print(f"python: {info['python']}")
    print(f"system: {info['platform']}")


def _command_update(args: argparse.Namespace) -> None:
    config = _config_from_args(args)
    result = ReleaseClient(config.storage.update_cache).check()
    if args.json:
        print(json.dumps(result.as_dict(), indent=2, sort_keys=True))
        return
    if result.warning:
        print(f"warning: {result.warning}")
    print(f"current: {result.current_version}")
    print(f"latest:  {result.latest_version or 'unknown'}")
    print(f"update:  {'available' if result.update_available else 'not available'}")
    if result.release_url:
        print(f"release: {result.release_url}")
    if result.notes:
        print()
        print(result.notes)
    print()
    print("Ops never downloads or installs updates automatically.")


def _command_completion(args: argparse.Namespace) -> None:
    from ops.cli.completion import script

    print(script(args.shell), end="")


def _mtime_before(path: Path, cutoff: float) -> bool:
    try:
        return path.stat().st_mtime < cutoff
    except OSError:
        return False


def _filters_older_than(targets: list[Path], days: float) -> list[Path]:
    cutoff = time.time() - days * 86_400
    filtered: list[Path] = []
    for target in targets:
        if target.is_dir():
            filtered.extend(
                child
                for child in sorted(target.rglob("*"))
                if child.is_file() and _mtime_before(child, cutoff)
            )
        elif target.exists() and _mtime_before(target, cutoff):
            filtered.append(target)
    return filtered


def _command_purge(args: argparse.Namespace) -> None:
    config = _config_from_args(args)
    service = _service(args)
    status = service.status()
    selected = {
        "logs": bool(args.logs or args.all),
        "cache": bool(args.cache or args.all),
        "reports": bool(args.reports or args.all),
        "traces": bool(args.traces),
        "auth": bool(args.auth),
    }
    if not any(selected.values()):
        raise SystemExit(
            "choose --logs, --cache, --reports, --traces, --auth, or --all; "
            "use --dry-run to inspect the target list"
        )
    older_than = getattr(args, "older_than", None)
    if older_than is not None and not selected["traces"]:
        raise SystemExit("--older-than requires --traces")
    if older_than is not None and older_than < 0:
        raise SystemExit("--older-than must be zero or greater")
    targets: list[Path] = []
    if selected["logs"]:
        log = Path(config.service.log_file)
        targets.extend([log, Path(config.storage.collector_log)])
        targets.extend(sorted(log.parent.glob(f"{log.name}.*")))
    if selected["traces"]:
        targets.extend(trace_paths(config))
    if selected["cache"]:
        targets.extend(
            [
                Path(config.storage.update_cache),
                Path(config.storage.research_cache),
            ]
        )
    if selected["reports"]:
        targets.extend([Path(config.storage.reports), Path(config.storage.eval_reports)])
    if selected["auth"]:
        auth = Path(config.storage.auth)
        targets.extend([auth, Path(f"{auth}-wal"), Path(f"{auth}-shm")])
    unique: list[Path] = []
    for target in targets:
        if target not in unique:
            unique.append(target)
    if older_than is not None:
        unique = _filters_older_than(unique, older_than)
    existing = [target for target in unique if target.exists()]
    if status.running and existing:
        raise SystemExit("stop the gateway with `ops stop` before purging runtime data")
    payload: dict[str, Any] = {
        "dry_run": bool(args.dry_run),
        "older_than_days": older_than,
        "targets": [str(target) for target in unique],
        "deleted": [],
        "missing": [str(target) for target in unique if not target.exists()],
    }
    if args.dry_run:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return
    if not args.yes:
        print(json.dumps(payload, indent=2, sort_keys=True))
        raise SystemExit("refusing to delete without --yes")
    deleted: list[str] = []
    for target in existing:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink(missing_ok=True)
        deleted.append(str(target))
    payload["deleted"] = deleted
    print(json.dumps(payload, indent=2, sort_keys=True))


def _command_eval(args: argparse.Namespace) -> None:
    from ops.eval.run import main as eval_main

    argv = ["--suite", args.suite]
    if args.mock:
        argv.append("--mock")
    if args.output:
        argv.extend(["--output", args.output])
    eval_main(argv)


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return
    handlers = {
        "serve": _command_serve,
        "start": _command_start,
        "stop": _command_stop,
        "restart": _command_restart,
        "logs": _command_logs,
        "doctor": _command_doctor,
        "version": _command_version,
        "update": _command_update,
        "completion": _command_completion,
        "purge": _command_purge,
        "eval": _command_eval,
        "auth": _command_auth,
        "keys": _command_keys,
        "db": _command_db,
        "models": _command_models,
        "smoke": _command_smoke,
        "quota": _command_quota,
        "hub": _command_hub,
        "status": _command_status,
        "init": _command_init,
        "vars": _command_vars,
        "files": _command_files,
        "index": _command_index,
        "context": _command_context,
        "task": _command_task,
        "explain": _command_explain,
        "verify": _command_verify,
        "agent": _command_agent,
        "memory": _command_memory,
        "checkpoint": _command_checkpoint,
        "plan": _command_plan,
        "forecast": _command_forecast,
        "private": _command_private,
        "report": _command_report,
        "gate": _command_gate,
    }
    try:
        handlers[args.command](args)
    except (ConfigError, ServiceError) as exc:
        raise SystemExit(f"error: {exc}") from None


if __name__ == "__main__":
    main()
