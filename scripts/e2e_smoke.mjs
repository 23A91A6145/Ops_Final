#!/usr/bin/env node
import { execFileSync, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const ROOT = resolve(fileURLToPath(new URL("..", import.meta.url)));
const PORT = Number(process.env.OPS_E2E_PORT ?? 4321);
const DEVTOOLS_PORT = Number(process.env.OPS_E2E_DEVTOOLS_PORT ?? 9322);
const REPORT = join(ROOT, "build", "e2e", "report.json");
const EMAIL = `e2e-${Date.now()}@example.com`;
const PASSWORD = "correct horse battery staple";

function chromeBin() {
  const override = process.env.CHROME_BIN ?? process.env.CHROME_PATH;
  if (override) return override;
  for (const name of ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]) {
    try { return execFileSync("which", [name], { encoding: "utf8" }).trim(); } catch {}
  }
  for (const path of ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"]) {
    if (existsSync(path)) return path;
  }
  throw new Error("Chrome/Chromium not found; set CHROME_BIN");
}

async function waitFor(url, attempts = 120) {
  let last;
  for (let i = 0; i < attempts; i += 1) {
    try {
      const r = await fetch(url);
      if (r.status < 500) return r;
      last = new Error(`status ${r.status}`);
    } catch (e) { last = e; }
    await sleep(250);
  }
  throw new Error(`Timed out waiting for ${url}: ${last}`);
}

class Cdp {
  constructor(socket) {
    this.socket = socket; this.nextId = 0; this.pending = new Map(); this.listeners = new Map();
    socket.addEventListener("message", (event) => {
      const message = JSON.parse(event.data);
      if (message.id) {
        const entry = this.pending.get(message.id);
        if (!entry) return;
        this.pending.delete(message.id);
        message.error ? entry.reject(new Error(`${entry.method}: ${message.error.message}`)) : entry.resolve(message.result);
        return;
      }
      for (const listener of this.listeners.get(message.method) ?? []) listener(message.params);
    });
  }
  static async connect(url) {
    const socket = new WebSocket(url);
    await new Promise((resolveOpen, rejectOpen) => {
      socket.addEventListener("open", resolveOpen, { once: true });
      socket.addEventListener("error", rejectOpen, { once: true });
    });
    return new Cdp(socket);
  }
  send(method, params = {}) {
    const id = (this.nextId += 1);
    this.socket.send(JSON.stringify({ id, method, params }));
    return new Promise((resolveSend, rejectSend) => this.pending.set(id, { resolve: resolveSend, reject: rejectSend, method }));
  }
  on(method, listener) {
    const list = this.listeners.get(method) ?? [];
    list.push(listener);
    this.listeners.set(method, list);
  }
  close() { try { this.socket.close(); } catch {} }
}

async function evalJson(cdp, expression) {
  const result = await cdp.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (result.exceptionDetails) {
    const detail = result.exceptionDetails.exception?.description ?? result.exceptionDetails.text ?? JSON.stringify(result.exceptionDetails);
    throw new Error(detail);
  }
  return result.result?.value;
}

const tempRoot = join(tmpdir(), `ops-e2e-${Date.now()}`);
await mkdir(tempRoot, { recursive: true });
const configPath = join(tempRoot, "config.yaml");
await writeFile(configPath, `version: 1
server:
  host: 127.0.0.1
  port: ${PORT}
  password: null
  allowed_hosts: [127.0.0.1, localhost, test]
auth:
  enabled: true
  local_token_delivery: false
studio:
  enabled: true
storage:
  sqlite: ${join(tempRoot, "ops.db")}
  auth: ${join(tempRoot, "auth.db")}
  memory: ${join(tempRoot, "memory")}
  checkpoints: ${join(tempRoot, "checkpoints")}
  uploads: ${join(tempRoot, "uploads")}
  index: ${join(tempRoot, "index.sqlite")}
  data_hub: ${join(tempRoot, "hub.db")}
  router_lab: ${join(tempRoot, "router_lab.jsonl")}
  explain_log: ${join(tempRoot, "explain.jsonl")}
  bandit_stats: ${join(tempRoot, "bandit.json")}
  success_model: ${join(tempRoot, "success.json")}
  verification_log: ${join(tempRoot, "verify.jsonl")}
  eval_reports: ${join(tempRoot, "eval")}
  collector_log: ${join(tempRoot, "collector.jsonl")}
  variables: ${join(tempRoot, "vars.yaml")}
  research_cache: ${join(tempRoot, "research.json")}
  gate: ${join(tempRoot, "gate.json")}
  forecast_history: ${join(tempRoot, "forecast.jsonl")}
  reports: ${join(tempRoot, "reports")}
  priors: ${join(tempRoot, "priors.yaml")}
  secret_store: ${join(tempRoot, "secrets")}
  metadata_file: ${join(tempRoot, "secrets", "index.json")}
tasks:
  workspace_root: ${tempRoot}
providers:
  mock:
    enabled: true
    kind: mock
    free: true
`);

const opsCmd = existsSync(join(ROOT, ".venv/bin/ops")) ? join(ROOT, ".venv/bin/ops") : "ops";
const server = spawn(opsCmd, ["serve", "--config", configPath, "--host", "127.0.0.1", "--port", String(PORT)], {
  cwd: ROOT,
  env: { ...process.env, OPS_CONFIG_PATH: configPath },
  stdio: ["ignore", "pipe", "pipe"],
});
let serverLog = "";
server.stdout.on("data", (d) => { serverLog += d.toString(); });
server.stderr.on("data", (d) => { serverLog += d.toString(); });
const chromeProfile = join(tempRoot, "chrome");
const chrome = spawn(chromeBin(), [
  "--headless=new", "--disable-gpu", "--no-sandbox", `--remote-debugging-port=${DEVTOOLS_PORT}`,
  `--user-data-dir=${chromeProfile}`, "--window-size=1440,1200", "about:blank",
], { stdio: ["ignore", "pipe", "pipe"] });

const results = [];
const record = (step, ok, detail = {}) => { results.push({ step, ok, ...detail }); console.log(JSON.stringify({ step, ok, ...detail })); };
try {
  await waitFor(`http://127.0.0.1:${PORT}/healthz`);
  await waitFor(`http://127.0.0.1:${DEVTOOLS_PORT}/json/version`);
  const target = await fetch(`http://127.0.0.1:${DEVTOOLS_PORT}/json/new?about:blank`, { method: "PUT" }).then((r) => r.json());
  const cdp = await Cdp.connect(target.webSocketDebuggerUrl);
  await cdp.send("Runtime.enable");
  await cdp.send("Page.enable");

  const page = async (path) => {
    await cdp.send("Page.navigate", { url: `http://127.0.0.1:${PORT}${path}` });
    await sleep(1500);
  };

  await page("/app/#/home");
  const signup = await evalJson(cdp, `(async () => {
    const email = document.querySelector('#authForm input[name="email"]');
    const pass = document.querySelector('#authForm input[name="password"]');
    const confirm = document.querySelector('#authForm input[name="password2"]');
    if (!email || !pass || !confirm) return {ok:false, reason:'no signup form', text: document.body.innerText.slice(0,200)};
    email.value = ${JSON.stringify(EMAIL)}; email.dispatchEvent(new Event('input',{bubbles:true}));
    pass.value = ${JSON.stringify(PASSWORD)}; pass.dispatchEvent(new Event('input',{bubbles:true}));
    confirm.value = ${JSON.stringify(PASSWORD)}; confirm.dispatchEvent(new Event('input',{bubbles:true}));
    document.querySelector('#authForm button[type="submit"]').click();
    await new Promise(r=>setTimeout(r,1800));
    const text = document.body.innerText;
    return {ok: !text.includes('Create owner account') && !text.includes('Sign in to the local Ops Studio'), hash: location.hash};
  })()`);
  record("signup", !!signup.ok, signup);

  const onboarding = await evalJson(cdp, `(async () => {
    const session = await fetch('/v1/ops/auth/session', {credentials:'include'}).then(r=>r.json());
    const csrf = session.csrf;
    const r = await fetch('/v1/ops/studio/onboarding', {
      method:'PUT', credentials:'include',
      headers:{'content-type':'application/json','x-ops-csrf':csrf},
      body: JSON.stringify({completed:true, mode:'free_only', provider:'mock', model:'mock/fast'})
    });
    return {ok:r.ok, status:r.status, hasCsrf: !!csrf};
  })()`);
  record("onboarding_complete_api", !!onboarding.ok, onboarding);

  // Negative API checks from authenticated browser context.
  const negatives = await evalJson(cdp, `(async () => {
    const session = await fetch('/v1/ops/auth/session', {credentials:'include'}).then(r=>r.json());
    const csrf = session.csrf;
    const noCsrf = await fetch('/v1/ops/workflows', {method:'POST', credentials:'include', headers:{'content-type':'application/json'}, body: JSON.stringify({title:'x',goal:'y',root:'.'})});
    const invalid = await fetch('/v1/ops/workflows', {method:'POST', credentials:'include', headers:{'content-type':'application/json','x-ops-csrf':csrf}, body: JSON.stringify({title:'x',goal:'y',root:'.',bad:true})});
    return {noCsrf: noCsrf.status, invalid: invalid.status, invalidCode: (await invalid.clone().json()).error?.code};
  })()`);
  record("negative_csrf_and_invalid_payload", negatives.noCsrf === 403 && negatives.invalid === 400, negatives);

  await page("/app/#/workflows");
  const workflow = await evalJson(cdp, `(async () => {
    await new Promise(r=>setTimeout(r,1200));
    const form = document.querySelector('[data-action="workflow-create"]')?.closest('form') || document.querySelector('form');
    const title = form?.querySelector('[name="title"]');
    const goal = form?.querySelector('[name="goal"]');
    if (!title || !goal) return {ok:false, reason:'no workflow form', hash:location.hash, text:document.body.innerText.slice(0,220)};
    title.value = 'P13 smoke workflow'; title.dispatchEvent(new Event('input',{bubbles:true}));
    goal.value = 'Verify workflow UI'; goal.dispatchEvent(new Event('input',{bubbles:true}));
    form.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));
    await new Promise(r=>setTimeout(r,1800));
    const text = document.body.innerText;
    return {ok: text.includes('P13 smoke workflow') && (text.includes('Planned') || text.includes('planned') || text.toLowerCase().includes('release readiness')), hash:location.hash};
  })()`);
  record("workflow_create_ui", !!workflow.ok, workflow);

  // Workflow CRUD via authenticated API (same browser session) for deterministic negative/positive coverage.
  const workflowCrud = await evalJson(cdp, `(async () => {
    const session = await fetch('/v1/ops/auth/session', {credentials:'include'}).then(r=>r.json());
    const csrf = session.csrf;
    const list = await fetch('/v1/ops/workflows', {credentials:'include'}).then(r=>r.json());
    const id = list.workflows?.[0]?.workflow_id;
    if (!id) return {ok:false, reason:'no workflow id'};
    const task = await fetch('/v1/ops/workflows/'+id+'/tasks', {method:'POST',credentials:'include',headers:{'content-type':'application/json','x-ops-csrf':csrf},body:JSON.stringify({title:'smoke task',stage:'implementation'})});
    const cite = await fetch('/v1/ops/workflows/'+id+'/citations', {method:'POST',credentials:'include',headers:{'content-type':'application/json','x-ops-csrf':csrf},body:JSON.stringify({claim:'fact',label:'fact',source_url:'https://example.com',excerpt:'evidence'})});
    const badFact = await fetch('/v1/ops/workflows/'+id+'/citations', {method:'POST',credentials:'include',headers:{'content-type':'application/json','x-ops-csrf':csrf},body:JSON.stringify({claim:'bad fact',label:'fact'})});
    const gate = await fetch('/v1/ops/workflows/'+id+'/gates', {method:'POST',credentials:'include',headers:{'content-type':'application/json','x-ops-csrf':csrf},body:JSON.stringify({name:'release',risk:'high',summary:'ship?'})}).then(r=>r.json());
    const gateId = gate.gate?.gate_id;
    const decision = await fetch('/v1/ops/workflows/'+id+'/gates/'+gateId+'/decision', {method:'POST',credentials:'include',headers:{'content-type':'application/json','x-ops-csrf':csrf},body:JSON.stringify({decision:'approve',note:'ok'})});
    const conflict = await fetch('/v1/ops/workflows/'+id+'/gates/'+gateId+'/decision', {method:'POST',credentials:'include',headers:{'content-type':'application/json','x-ops-csrf':csrf},body:JSON.stringify({decision:'reject',note:'late'})});
    const ready = await fetch('/v1/ops/workflows/'+id+'/release-readiness', {credentials:'include'}).then(r=>r.json());
    return {ok: task.status===200 && cite.status===200 && badFact.status===422 && decision.status===200 && conflict.status===409 && ready.deployment_executed===false, statuses:{task:task.status,cite:cite.status,badFact:badFact.status,decision:decision.status,conflict:conflict.status}, ready: ready.deployment_executed};
  })()`);
  record("workflow_crud_api", !!workflowCrud.ok, workflowCrud);

  await page("/app/#/memory");
  const memory = await evalJson(cdp, `(async () => {
    await new Promise(r=>setTimeout(r,1200));
    const text = document.body.innerText;
    const hasMemory = text.includes('Memory') || text.includes('Project memory') || text.toLowerCase().includes('memory');
    return {ok: hasMemory && !text.includes('Create owner account'), hash:location.hash};
  })()`);
  record("memory_page", !!memory.ok, memory);

  const memoryCrud = await evalJson(cdp, `(async () => {
    const session = await fetch('/v1/ops/auth/session', {credentials:'include'}).then(r=>r.json());
    const csrf = session.csrf;
    const root = ${JSON.stringify(tempRoot)};
    const add = await fetch('/v1/ops/memory/entries', {method:'POST',credentials:'include',headers:{'content-type':'application/json','x-ops-csrf':csrf},body:JSON.stringify({root, content:'remember the safe default', kind:'note', source:'user'})});
    const addBody = await add.json();
    const listed = await fetch('/v1/ops/memory/entries?root='+encodeURIComponent(root), {credentials:'include'}).then(r=>r.json());
    const bad = await fetch('/v1/ops/memory/entries', {method:'POST',credentials:'include',headers:{'content-type':'application/json','x-ops-csrf':csrf},body:JSON.stringify({root, content:'policy', kind:'policy'})});
    const del = await fetch('/v1/ops/memory/entries/'+encodeURIComponent(addBody.entry?.entry_id), {method:'DELETE',credentials:'include',headers:{'x-ops-csrf':csrf,'content-type':'application/json'},body:JSON.stringify({root})});
    const after = await fetch('/v1/ops/memory/entries?root='+encodeURIComponent(root), {credentials:'include'}).then(r=>r.json());
    return {ok: add.status===200 && listed.entries?.length>=1 && bad.status===422 && del.status===200 && (after.entries?.length===0), statuses:{add:add.status,bad:bad.status,del:del.status}, count: listed.entries?.length, after: after.entries?.length};
  })()`);
  record("memory_crud_api", !!memoryCrud.ok, memoryCrud);

  // React app smoke (served at /next) - authenticated session cookie is shared.
  await page("/next/workflows");
  const reactWorkflows = await evalJson(cdp, `(async () => {
    const waitFor = async (sel, ms=8000) => { const start=Date.now(); while(Date.now()-start<ms){ const el=document.querySelector(sel); if(el) return el; await new Promise(r=>setTimeout(r,200)); } return null; };
    const title = await waitFor('[data-testid="workflow-title"]');
    const goal = document.querySelector('[data-testid="workflow-goal"]');
    const submit = document.querySelector('[data-testid="workflow-create-submit"]');
    if (!title || !goal || !submit) {
      const text = document.body.innerText.toLowerCase();
      return {ok:false, path: location.pathname, reason:'no form', sample: text.slice(0,120)};
    }
    const setVal = (el, val) => { const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype; const setter = Object.getOwnPropertyDescriptor(proto,'value')?.set; setter?.call(el,val); el.dispatchEvent(new Event('input',{bubbles:true})); el.dispatchEvent(new Event('change',{bubbles:true})); };
    setVal(title, 'React P13 workflow');
    setVal(goal, 'Created by e2e smoke');
    submit.click();
    await new Promise(r=>setTimeout(r,2200));
    const text = document.body.innerText;
    return {ok: text.includes('React P13 workflow'), path: location.pathname};
  })()`);
  record("react_workflows_page", !!reactWorkflows.ok, reactWorkflows);

  await page("/next/memory");
  const reactMemory = await evalJson(cdp, `(async () => {
    const waitFor = async (sel, ms=8000) => { const start=Date.now(); while(Date.now()-start<ms){ const el=document.querySelector(sel); if(el) return el; await new Promise(r=>setTimeout(r,200)); } return null; };
    const content = await waitFor('[data-testid="memory-content"]');
    const submit = document.querySelector('[data-testid="memory-add-submit"]');
    if (!content || !submit) {
      const text = document.body.innerText.toLowerCase();
      return {ok:false, path: location.pathname, reason:'no form', sample: text.slice(0,120)};
    }
    const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value')?.set;
    setter?.call(content,'React E2E memory note'); content.dispatchEvent(new Event('input',{bubbles:true})); content.dispatchEvent(new Event('change',{bubbles:true}));
    submit.click();
    await new Promise(r=>setTimeout(r,2200));
    const text = document.body.innerText;
    return {ok: text.includes('React E2E memory note'), path: location.pathname};
  })()`);
  record("react_memory_page", !!reactMemory.ok, reactMemory);

  await page("/next/projects");
  const reactProjects = await evalJson(cdp, `(async () => {
    const waitFor = async (sel, ms=8000) => { const start=Date.now(); while(Date.now()-start<ms){ const el=document.querySelector(sel); if(el) return el; await new Promise(r=>setTimeout(r,200)); } return null; };
    const name = await waitFor('[data-testid="project-name"]');
    const root = document.querySelector('[data-testid="project-root"]');
    const description = document.querySelector('[data-testid="project-description"]');
    const submit = document.querySelector('[data-testid="project-create-submit"]');
    if (!name || !root || !description || !submit) {
      const text = document.body.innerText.toLowerCase();
      return {ok:false, path: location.pathname, reason:'no project form', sample: text.slice(0,120)};
    }
    const setVal = (el, val) => { const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype; const setter = Object.getOwnPropertyDescriptor(proto,'value')?.set; setter?.call(el,val); el.dispatchEvent(new Event('input',{bubbles:true})); el.dispatchEvent(new Event('change',{bubbles:true})); };
    setVal(name, 'React E2E project');
    setVal(root, '.');
    setVal(description, 'Created by e2e smoke');
    submit.click();
    await new Promise(r=>setTimeout(r,2400));
    const text = document.body.innerText;
    return {ok: text.includes('React E2E project') && text.includes('Preserved'), path: location.pathname};
  })()`);
  record("react_projects_page", !!reactProjects.ok, reactProjects);

  // Logout/login flow + unauthenticated API guard.
  const logout = await evalJson(cdp, `(async () => {
    const session = await fetch('/v1/ops/auth/session', {credentials:'include'}).then(r=>r.json());
    const r = await fetch('/v1/ops/auth/logout', {method:'POST',credentials:'include',headers:{'x-ops-csrf':session.csrf,'content-type':'application/json'},body:'{}'});
    const after = await fetch('/v1/ops/auth/session', {credentials:'include'});
    const workflowAfter = await fetch('/v1/ops/workflows', {credentials:'include'});
    return {ok: r.status===200 && after.status===401 && workflowAfter.status===401, logout:r.status, after:after.status, workflowAfter: workflowAfter.status};
  })()`);
  await page("/next/workflows");
  const loggedOutUi = await evalJson(cdp, `(async () => {
    await new Promise(r=>setTimeout(r,2200));
    const text = document.body.innerText.toLowerCase();
    return {path: location.pathname, onOnboarding: location.pathname.includes('/onboarding'), hasWorkflowForm: !!document.querySelector('[data-testid="workflow-create-form"]'), hasOnboardingHeading: text.includes('onboarding')};
  })()`);
  record("logout", !!logout.ok && !!loggedOutUi.onOnboarding && !loggedOutUi.hasWorkflowForm, { ...logout, ui: loggedOutUi });

  const login = await evalJson(cdp, `(async () => {
    const r = await fetch('/v1/ops/auth/login', {method:'POST',credentials:'include',headers:{'content-type':'application/json'},body:JSON.stringify({email:${JSON.stringify(EMAIL)},password:${JSON.stringify(PASSWORD)}})});
    const session = await fetch('/v1/ops/auth/session', {credentials:'include'});
    return {ok: r.status===200 && session.status===200, login:r.status, session:session.status};
  })()`);
  record("login", !!login.ok, login);

  const ok = results.every((r) => r.ok);
  await mkdir(join(ROOT, "build", "e2e"), { recursive: true });
  await writeFile(REPORT, JSON.stringify({ ok, results, serverLogTail: serverLog.slice(-4000) }, null, 2));
  console.log(`E2E report: ${REPORT}`);
  if (!ok) process.exitCode = 1;
  cdp.close();
} finally {
  chrome.kill("SIGTERM");
  server.kill("SIGTERM");
  await rm(tempRoot, { recursive: true, force: true }).catch(() => {});
}
