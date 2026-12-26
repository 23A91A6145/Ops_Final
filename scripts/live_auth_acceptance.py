#!/usr/bin/env python3
"""Live isolated acceptance run for the local auth/account journey.

Spawns a disposable gateway (temp config + SQLite DB on a free port), exercises signup,
email verification, out-of-band password recovery, CLI password reset/change, re-signin,
and restart persistence. Exits non-zero on any failed check.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
EMAIL = "owner@example.com"
PASSWORD = "correct horse battery staple"
NEW_PASSWORD = "new correct horse battery"


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


def write_config(root: Path, port: int) -> Path:
    cfg = root / "config.yaml"
    cfg.write_text(
        f"""version: 1
server:
  host: 127.0.0.1
  port: {port}
  password: null
  allowed_hosts: [127.0.0.1, localhost, test]
auth:
  enabled: true
  local_token_delivery: true
studio:
  enabled: true
storage:
  sqlite: {root}/ops.db
  auth: {root}/auth.db
  memory: {root}/memory
  checkpoints: {root}/checkpoints
  uploads: {root}/uploads
  index: {root}/index.sqlite
  data_hub: {root}/hub.db
  router_lab: {root}/router_lab.jsonl
  explain_log: {root}/explain.jsonl
  bandit_stats: {root}/bandit.json
  success_model: {root}/success.json
  verification_log: {root}/verify.jsonl
  eval_reports: {root}/eval
  collector_log: {root}/collector.jsonl
  variables: {root}/vars.yaml
  research_cache: {root}/research.json
  gate: {root}/gate.json
  forecast_history: {root}/forecast.jsonl
  reports: {root}/reports
  priors: {root}/priors.yaml
  secret_store: {root}/secrets
  metadata_file: {root}/secrets/index.json
tasks:
  workspace_root: {root}
providers:
  mock:
    enabled: true
    kind: mock
    free: true
""",
        encoding="utf-8",
    )
    return cfg


def spawn(cfg: Path, port: int) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [
            PY,
            "-m",
            "ops.cli.main",
            "serve",
            "--config",
            str(cfg),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env={**os.environ, "OPS_CONFIG_PATH": str(cfg)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def wait_health(port: int, attempts: int = 120) -> None:
    for _ in range(attempts):
        try:
            response = httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=1.0)
            if response.status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise SystemExit("gateway did not become healthy")


def run_journey() -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, condition: object, detail: str = "") -> None:
        ok = bool(condition)
        results.append((name, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")

    root = Path(tempfile.mkdtemp(prefix="ops-live-"))
    port = free_port()
    cfg = write_config(root, port)
    proc = spawn(cfg, port)
    try:
        wait_health(port)
        base = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base, timeout=10.0) as client:
            status = client.get("/v1/ops/auth/status").json()
            check(
                "auth_status_enabled_no_users",
                status["enabled"] and status["has_users"] is False,
                json.dumps(status),
            )

            signup = client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
            check(
                "signup_owner",
                signup.status_code == 200 and signup.json()["user"]["role"] == "owner",
                str(signup.status_code),
            )
            csrf = signup.json()["csrf"]

            session = client.get("/v1/ops/auth/session")
            check(
                "session_after_signup",
                session.status_code == 200 and session.json()["user"]["email"] == EMAIL,
            )

            project = client.post(
                "/v1/ops/projects",
                headers={"x-ops-csrf": csrf},
                json={"name": "Acceptance Project", "description": "live"},
            )
            check("project_create", project.status_code == 200, str(project.status_code))

            listing = client.get("/v1/ops/projects").json()
            check("project_listed", listing.get("count") == 1, json.dumps(listing.get("count")))

            verify = client.post("/v1/ops/auth/verify/request", headers={"x-ops-csrf": csrf})
            token = verify.json().get("token")
            check("verify_request_token", verify.status_code == 200 and bool(token))
            confirmed = client.post("/v1/ops/auth/verify/confirm", json={"token": token})
            check(
                "verify_confirm",
                confirmed.status_code == 200 and confirmed.json()["user"]["email_verified"] is True,
            )
            reused = client.post("/v1/ops/auth/verify/confirm", json={"token": token})
            check(
                "verify_token_single_use",
                reused.status_code == 409 and reused.json()["error"]["code"] == "token_used",
            )

            recovered = client.post("/v1/ops/auth/recover", json={"email": EMAIL})
            recovery_body = recovered.json()
            check(
                "forgot_password_out_of_band",
                recovered.status_code == 200
                and recovery_body.get("delivery") == "out_of_band"
                and "token" not in recovery_body,
                json.dumps(recovery_body),
            )

            reset = subprocess.run(
                [
                    PY,
                    "-m",
                    "ops.cli.main",
                    "auth",
                    "reset",
                    "--config",
                    str(cfg),
                    "--email",
                    EMAIL,
                    "--password",
                    NEW_PASSWORD,
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            check(
                "cli_password_reset",
                reset.returncode == 0 and "password_reset" in reset.stdout,
                (reset.stdout or reset.stderr).strip()[:120],
            )

            old = client.post("/v1/ops/auth/login", json={"email": EMAIL, "password": PASSWORD})
            check("old_password_rejected", old.status_code == 401, str(old.status_code))
            new = client.post("/v1/ops/auth/login", json={"email": EMAIL, "password": NEW_PASSWORD})
            check("signin_new_password", new.status_code == 200, str(new.status_code))

        proc.terminate()
        proc.wait(timeout=15)
        proc = spawn(cfg, port)
        wait_health(port)
        with httpx.Client(base_url=base, timeout=10.0) as client:
            login = client.post(
                "/v1/ops/auth/login", json={"email": EMAIL, "password": NEW_PASSWORD}
            )
            check("signin_after_restart", login.status_code == 200, str(login.status_code))
            listing = client.get("/v1/ops/projects").json()
            check(
                "project_persisted_after_restart",
                listing.get("count") == 1,
                json.dumps(listing.get("count")),
            )
            session = client.get("/v1/ops/auth/session").json()
            check(
                "email_verified_persisted",
                session["user"]["email_verified"] is True,
                json.dumps(session["user"]["email_verified"]),
            )
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=15)
        except Exception:
            proc.kill()
        shutil.rmtree(root, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\nLIVE SUMMARY: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(run_journey())
