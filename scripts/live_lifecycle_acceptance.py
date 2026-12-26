#!/usr/bin/env python3
"""Live isolated end-to-end lifecycle acceptance run.

Spawns a disposable gateway (temp config + SQLite DB on a free port) and a local
OpenAI-compatible stub provider, then exercises the documented local lifecycle:
signup, onboarding, project/files, keys, models/probe/upsert, plan, task, agent
run with approval and resume, workspace rollback, verify, memory, workflows,
quota, reports, account export, auth reset, and restart persistence. Exits non-zero
on failure.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
EMAIL = "owner@example.com"
PASSWORD = "correct horse battery staple"
NEW_PASSWORD = "new correct horse battery"
STUB_KEY_ENV = "OPS_LIFECYCLE_STUB_KEY"
STUB_KEY_VALUE = "local-lifecycle-placeholder-key"
KEYSTORE_PASSWORD = "local-lifecycle-keystore-password"


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


class StubProviderHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.rstrip("/").endswith("/models"):
            self._json(
                200,
                {
                    "object": "list",
                    "data": [{"id": "strong"}, {"id": "mid"}],
                },
            )
            return
        self._json(404, {"error": {"message": "not found"}})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self._json(400, {"error": {"message": "invalid json"}})
            return
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self._json(404, {"error": {"message": "not found"}})
            return
        messages = payload.get("messages") or []
        system = ""
        user = ""
        for message in messages:
            if not isinstance(message, dict):
                continue
            if message.get("role") == "system":
                system += str(message.get("content") or "")
            if message.get("role") == "user":
                user += str(message.get("content") or "")
        if "You are the Ops Planner" in system:
            content = json.dumps(
                {
                    "steps": [
                        {
                            "id": "step-1",
                            "title": "Promote auth role",
                            "type": "fix",
                            "estimated_tokens": 80,
                            "estimated_seconds": 5,
                            "risk": "high",
                        }
                    ],
                    "rationale": "stub planner",
                }
            )
        elif "You are the Ops Reviewer" in system:
            content = json.dumps({"findings": []})
        elif "careful coding agent" in system:
            if "Step type: verify" in user:
                content = json.dumps({"summary": "no further changes", "actions": []})
            else:
                content = json.dumps(
                    {
                        "summary": "promote auth role",
                        "actions": [
                            {
                                "op": "replace_in_file",
                                "path": "auth.py",
                                "old": "role = 'viewer'",
                                "new": "role = 'admin'",
                            }
                        ],
                    }
                )
        else:
            content = json.dumps({"summary": "no action", "actions": []})
        self._json(
            200,
            {
                "id": "chatcmpl-lifecycle-stub",
                "created": int(time.time()),
                "model": payload.get("model", "strong"),
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": content},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
            },
        )


def write_config(root: Path, port: int, stub_port: int) -> Path:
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
  stub-author:
    enabled: true
    kind: openai
    base_url: http://127.0.0.1:{stub_port}/v1
    api_key_env: {STUB_KEY_ENV}
    models: [strong]
    free: true
    tools: true
    quality: 0.9
  stub-review:
    enabled: true
    kind: openai
    base_url: http://127.0.0.1:{stub_port}/v1
    api_key_env: STUB_REVIEW_KEY
    models: [mid]
    free: true
    tools: true
    quality: 0.8
agents:
  planner_provider: stub-author
  planner_model: strong
  reviewer_provider: stub-review
  reviewer_model: mid
""",
        encoding="utf-8",
    )
    return cfg


def gateway_env(cfg: Path) -> dict[str, str]:
    return {
        **os.environ,
        "OPS_CONFIG_PATH": str(cfg),
        "OPS_KEYSTORE_PASSWORD": KEYSTORE_PASSWORD,
        "PYTHON_KEYRING_BACKEND": "keyring.backends.fail.Keyring",
    }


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
        env=gateway_env(cfg),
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


def run_cli(
    cfg: Path, *args: str, env_extra: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    env = {**gateway_env(cfg), **(env_extra or {})}
    return subprocess.run(
        [PY, "-m", "ops.cli.main", *args, "--config", str(cfg)],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def run_lifecycle() -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, condition: object, detail: str = "") -> None:
        ok = bool(condition)
        results.append((name, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")

    root = Path(tempfile.mkdtemp(prefix="ops-lifecycle-"))
    port = free_port()
    stub_port = free_port()
    cfg = write_config(root, port, stub_port)
    stub = ThreadingHTTPServer(("127.0.0.1", stub_port), StubProviderHandler)
    stub_thread = threading.Thread(target=stub.serve_forever, daemon=True)
    stub_thread.start()
    proc = spawn(cfg, port)
    try:
        wait_health(port)
        base = f"http://127.0.0.1:{port}"
        csrf = ""
        project_id = ""
        task_id = ""
        workflow_id = ""
        session_id = "lifecycle-session"
        with httpx.Client(base_url=base, timeout=15.0) as client:
            status = client.get("/v1/ops/auth/status").json()
            check(
                "01_signup_owner",
                status["has_users"] is False,
                json.dumps(status),
            )
            signup = client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
            csrf = str(signup.json().get("csrf", ""))
            check(
                "01_signup_owner_result",
                signup.status_code == 200
                and signup.json()["user"]["role"] == "owner"
                and bool(csrf),
                str(signup.status_code),
            )
            headers = {"x-ops-csrf": csrf}

            onboarding = client.get("/v1/ops/studio/onboarding")
            updated = client.put(
                "/v1/ops/studio/onboarding",
                headers=headers,
                json={
                    "mode": "free_only",
                    "provider": "stub-author",
                    "agent": "opencode",
                    "privacy_ack": True,
                    "completed": True,
                },
            )
            check(
                "02_onboarding",
                onboarding.status_code == 200
                and updated.status_code == 200
                and updated.json()["onboarding"]["completed"] is True,
                str(updated.status_code),
            )

            project = client.post(
                "/v1/ops/projects",
                headers=headers,
                json={"name": "Lifecycle Demo", "root": "demo", "description": "acceptance"},
            )
            project_id = str(project.json().get("project", {}).get("id", ""))
            check(
                "03_project_create",
                project.status_code == 200 and bool(project_id),
                str(project.status_code),
            )

            files = {
                "ops.project.yaml": (
                    "name: demo\n"
                    "commands:\n"
                    "  test: python -m pytest -q\n"
                    "command_status:\n"
                    "  test: declared\n"
                ),
                "auth.py": "role = 'viewer'\n",
                "calc.py": "def add(a, b):\n    return a + b\n",
                "test_calc.py": (
                    "from calc import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n"
                ),
            }
            writes_ok = True
            for path, content in files.items():
                response = client.put(
                    "/v1/ops/workspace/file",
                    headers=headers,
                    json={"root": "demo", "path": path, "content": content},
                )
                writes_ok = writes_ok and response.status_code == 200
            check("03_project_files", writes_ok, str(len(files)))

            key_env = {STUB_KEY_ENV: STUB_KEY_VALUE}
            key_set = run_cli(
                cfg, "keys", "set", "stub-author", "--from-env", STUB_KEY_ENV, env_extra=key_env
            )
            key_list = run_cli(cfg, "keys", "list", env_extra=key_env)
            provider_test = client.post(
                "/v1/ops/studio/providers/stub-author/test", headers=headers
            )
            check(
                "04_keys_store_list_test",
                key_set.returncode == 0
                and "stored secret for stub-author" in key_set.stdout
                and "stub-author" in key_list.stdout
                and "SET" in key_list.stdout
                and provider_test.status_code == 200
                and provider_test.json().get("key_present") is True,
                str(provider_test.status_code),
            )
            check(
                "04_keys_list_no_secret_value",
                STUB_KEY_VALUE not in key_list.stdout and STUB_KEY_VALUE not in key_set.stdout,
                "redacted",
            )

            models = client.get("/v1/models")
            model_ids = [item.get("id") for item in models.json().get("data", [])]
            check(
                "05_models_catalog",
                models.status_code == 200
                and any(str(model_id).endswith("strong") for model_id in model_ids),
                str(len(model_ids)),
            )
            probe = client.post("/v1/ops/studio/providers/stub-author/probe", headers=headers)
            probe_again = client.post("/v1/ops/studio/providers/stub-author/probe", headers=headers)
            status_body = client.get("/v1/ops/status").json()
            check(
                "15_provider_probe_upsert",
                probe.status_code == 200
                and probe.json().get("status") == "ok"
                and probe.json().get("live") is True
                and int(probe.json().get("models_written", 0)) >= 1
                and probe_again.status_code == 200
                and int(status_body.get("catalog_models", 0)) >= 1,
                str(probe.json().get("models_written")),
            )

            plan = client.post(
                "/v1/ops/plan",
                headers=headers,
                json={
                    "task": "Promote auth role safely",
                    "deadline": "1h",
                    "project_root": "demo",
                },
            )
            plan_body = plan.json()
            check(
                "06_plan",
                plan.status_code == 200
                and bool(plan_body.get("schedule"))
                and plan_body.get("is_estimate") is True,
                str(plan.status_code),
            )

            task = client.post(
                "/v1/ops/tasks",
                headers=headers,
                json={"text": "Promote auth role safely", "project_root": "demo"},
            )
            task_id = str(task.json().get("task_id", ""))
            check(
                "07_task_submit",
                task.status_code == 200 and bool(task_id),
                str(task.status_code),
            )

            agent = client.post(
                "/v1/ops/agents/run",
                headers=headers,
                json={
                    "task": "Promote auth role safely",
                    "project_root": "demo",
                    "session_id": session_id,
                    "task_id": task_id,
                    "verify": True,
                },
            )
            run_body = agent.json()
            approval_id = str(run_body.get("pending_approval") or "")
            before = (root / "demo" / "auth.py").read_text(encoding="utf-8")
            check(
                "08_agent_run_awaits_approval",
                agent.status_code == 200
                and run_body.get("state") == "AWAITING_APPROVAL"
                and bool(approval_id)
                and before == "role = 'viewer'\n",
                str(agent.status_code),
            )

            approvals = client.get(
                "/v1/ops/approvals", params={"session_id": session_id}, headers=headers
            )
            approval_rows = approvals.json().get("approvals", [])
            check(
                "09_approval_record_and_decision",
                approvals.status_code == 200
                and any(
                    row.get("id") == approval_id
                    and row.get("state") == "pending"
                    and bool(row.get("diff_sha256"))
                    for row in approval_rows
                ),
                str(approvals.status_code),
            )
            decision = client.post(
                f"/v1/ops/approvals/{approval_id}/decision",
                headers=headers,
                json={"decision": "approve", "note": "lifecycle acceptance"},
            )
            check(
                "09_approval_approved",
                decision.status_code == 200
                and decision.json().get("state") == "approved"
                and decision.json().get("resume_required") is True,
                str(decision.status_code),
            )

            resume = client.post(f"/v1/ops/agents/{session_id}/resume", headers=headers)
            resumed = resume.json()
            after = (root / "demo" / "auth.py").read_text(encoding="utf-8")
            check(
                "10_agent_resume_applies_change",
                resume.status_code == 200
                and resumed.get("state") == "DONE"
                and after == "role = 'admin'\n"
                and resumed.get("verification", {}).get("passed") is True,
                str(resume.status_code),
            )

            v1 = client.put(
                "/v1/ops/workspace/file",
                headers=headers,
                json={"root": "demo", "path": "notes.txt", "content": "v1\n"},
            )
            v2 = client.put(
                "/v1/ops/workspace/file",
                headers=headers,
                json={"root": "demo", "path": "notes.txt", "content": "v2\n"},
            )
            change_id = str(v2.json().get("change_id", ""))
            rolled = client.post(
                "/v1/ops/workspace/rollback",
                headers=headers,
                json={"root": "demo", "change_id": change_id, "confirm": True},
            )
            notes_after = (root / "demo" / "notes.txt").read_text(encoding="utf-8")
            check(
                "11_workspace_rollback",
                v1.status_code == 200
                and v2.status_code == 200
                and rolled.status_code == 200
                and rolled.json().get("rolled_back") is True
                and notes_after == "v1\n",
                str(rolled.status_code),
            )

            verify = client.post(
                "/v1/ops/verify",
                headers=headers,
                json={"project_root": "demo", "checks": ["test"]},
            )
            verify_body = verify.json()
            check(
                "12_verify_project",
                verify.status_code == 200
                and verify_body.get("passed") is True
                and verify_body.get("failed") == 0,
                str(verify.status_code),
            )

            memory_add = client.post(
                "/v1/ops/memory/entries",
                headers=headers,
                json={
                    "root": "demo",
                    "content": "Keep the release checklist visible",
                    "kind": "note",
                    "source": "user",
                    "tags": ["lifecycle"],
                },
            )
            memory_repo = client.post(
                "/v1/ops/memory/entries",
                headers=headers,
                json={
                    "root": "demo",
                    "content": "Repository note from README",
                    "kind": "note",
                    "source": "repo",
                },
            )
            index_build = client.post(
                "/v1/ops/memory/index",
                headers=headers,
                json={"root": "demo", "force": True},
            )
            memory_search = client.post(
                "/v1/ops/memory/index/search",
                headers=headers,
                json={"root": "demo", "query": "admin role"},
            )
            memory_list = client.get("/v1/ops/memory/entries", params={"root": "demo"})
            entries = memory_list.json().get("entries", [])
            check(
                "13_memory_and_index",
                memory_add.status_code == 200
                and memory_add.json().get("entry", {}).get("trusted") is True
                and memory_repo.status_code == 200
                and memory_repo.json().get("entry", {}).get("trusted") is False
                and index_build.status_code == 200
                and int(index_build.json().get("report", {}).get("files_indexed", 0)) >= 3
                and memory_search.status_code == 200
                and len(memory_search.json().get("hits", [])) >= 1
                and len(entries) >= 2,
                str(len(entries)),
            )

            workflow = client.post(
                "/v1/ops/workflows",
                headers=headers,
                json={"title": "Lifecycle Release", "goal": "Ship local beta", "root": "demo"},
            )
            workflow_id = str(workflow.json().get("workflow", {}).get("workflow_id", ""))
            wf_task = client.post(
                f"/v1/ops/workflows/{workflow_id}/tasks",
                headers=headers,
                json={"title": "Run acceptance", "stage": "verification", "status": "done"},
            )
            gate = client.post(
                f"/v1/ops/workflows/{workflow_id}/gates",
                headers=headers,
                json={"name": "release", "risk": "medium", "summary": "Local checks pass"},
            )
            gate_id = str(gate.json().get("gate", {}).get("gate_id", ""))
            gate_decision = client.post(
                f"/v1/ops/workflows/{workflow_id}/gates/{gate_id}/decision",
                headers=headers,
                json={"decision": "approve", "note": "local acceptance"},
            )
            readiness = client.get(f"/v1/ops/workflows/{workflow_id}/release-readiness")
            check(
                "14_workflows",
                workflow.status_code == 200
                and bool(workflow_id)
                and wf_task.status_code == 200
                and gate_decision.status_code == 200
                and gate_decision.json().get("gate", {}).get("state") == "approved"
                and readiness.status_code == 200
                and readiness.json().get("deployment_executed") is False,
                f"create={workflow.status_code} id={bool(workflow_id)} "
                f"task={wf_task.status_code} gate_create={gate.status_code} "
                f"gate={gate_decision.status_code} "
                f"state={gate_decision.json().get('gate', {}).get('state')} "
                f"ready={readiness.status_code} "
                f"deploy={readiness.json().get('deployment_executed')}",
            )

            forecast = client.get("/v1/ops/forecast", params={"provider": "stub-author"})
            quota_cli = run_cli(cfg, "quota", "--provider", "stub-author")
            try:
                quota_payload = json.loads(quota_cli.stdout)
            except ValueError:
                quota_payload = {}
            check(
                "15_quota",
                forecast.status_code == 200
                and quota_cli.returncode == 0
                and isinstance(quota_payload.get("quota"), list),
                str(quota_cli.returncode),
            )

            reports = client.get("/v1/ops/studio/reports")
            savings = client.get("/v1/ops/savings")
            report_cli = run_cli(cfg, "report")
            check(
                "15_reports",
                reports.status_code == 200
                and "savings" in reports.json()
                and savings.status_code == 200
                and report_cli.returncode == 0,
                str(reports.status_code),
            )

            settings_update = client.put(
                "/v1/ops/studio/settings",
                headers=headers,
                json={"telemetry_opt_in": True},
            )
            export = client.post("/v1/ops/analytics/export-preview", headers=headers)
            check(
                "15_settings_export_boundary",
                settings_update.status_code == 200
                and settings_update.json().get("settings", {}).get("telemetry_opt_in") is True
                and export.status_code == 200,
                str(export.status_code),
            )

            account_export = client.get("/v1/ops/account/export")
            export_payload = account_export.json()
            export_text = account_export.text
            check(
                "15_account_export",
                account_export.status_code == 200
                and export_payload.get("schema") == "ops.account-export.v1"
                and export_payload.get("account", {}).get("email") == EMAIL
                and any(
                    item.get("name") == "Lifecycle Demo"
                    for item in export_payload.get("projects", [])
                )
                and any(item.get("task_id") == task_id for item in export_payload.get("tasks", []))
                and any(
                    item.get("workflow", {}).get("workflow_id") == workflow_id
                    for item in export_payload.get("workflows", [])
                )
                and len(export_payload.get("memory_entries", [])) >= 2
                and STUB_KEY_VALUE not in export_text
                and PASSWORD not in export_text
                and KEYSTORE_PASSWORD not in export_text
                and "password_hash" not in export_text,
                str(account_export.status_code),
            )

            recover = client.post("/v1/ops/auth/recover", json={"email": EMAIL})
            reset = run_cli(cfg, "auth", "reset", "--email", EMAIL, "--password", NEW_PASSWORD)
            old_login = httpx.post(
                f"{base}/v1/ops/auth/login",
                json={"email": EMAIL, "password": PASSWORD},
                timeout=10.0,
            )
            new_login = httpx.post(
                f"{base}/v1/ops/auth/login",
                json={"email": EMAIL, "password": NEW_PASSWORD},
                timeout=10.0,
            )
            check(
                "16_auth_reset",
                recover.status_code == 200
                and recover.json().get("delivery") == "out_of_band"
                and reset.returncode == 0
                and "password_reset" in reset.stdout
                and old_login.status_code == 401
                and new_login.status_code == 200,
                str(reset.returncode),
            )

        proc.terminate()
        proc.wait(timeout=15)
        proc = spawn(cfg, port)
        wait_health(port)
        with httpx.Client(base_url=base, timeout=15.0) as client:
            login = client.post(
                "/v1/ops/auth/login", json={"email": EMAIL, "password": NEW_PASSWORD}
            )
            csrf = str(login.json().get("csrf", ""))
            headers = {"x-ops-csrf": csrf}
            projects = client.get("/v1/ops/projects").json()
            tasks = client.get("/v1/ops/tasks").json()
            workflow = client.get(f"/v1/ops/workflows/{workflow_id}")
            entries = client.get("/v1/ops/memory/entries", params={"root": "demo"}).json()
            check(
                "17_restart_persistence",
                login.status_code == 200
                and projects.get("count") == 1
                and any(item.get("task_id") == task_id for item in tasks.get("tasks", []))
                and workflow.status_code == 200
                and len(entries.get("entries", [])) >= 2,
                str(login.status_code),
            )
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=15)
        except Exception:
            proc.kill()
        stub.shutdown()
        stub.server_close()
        shutil.rmtree(root, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\nLIFECYCLE SUMMARY: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(run_lifecycle())
