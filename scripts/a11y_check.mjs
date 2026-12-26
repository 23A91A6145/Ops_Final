#!/usr/bin/env node
import { execFileSync, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const ROOT = resolve(fileURLToPath(new URL("..", import.meta.url)));
const ROUTES = [
  "/",
  "/projects",
  "/workspace",
  "/sessions",
  "/tasks",
  "/agents",
  "/workflows",
  "/optimizer",
  "/models",
  "/providers",
  "/benchmarks",
  "/research",
  "/usage",
  "/activity",
  "/memory",
  "/settings",
  "/security",
  "/planner",
  "/extensions",
  "/onboarding",
];
const WIDTHS = [360, 768, 1280, 1440];
const PORT = Number(process.env.OPS_A11Y_PORT ?? 4319);
const DEVTOOLS_PORT = Number(process.env.OPS_A11Y_DEVTOOLS_PORT ?? 9321);
const REPORT = join(ROOT, "build", "a11y", "report.json");

function chromeBin() {
  const override = process.env.CHROME_BIN ?? process.env.CHROME_PATH;
  if (override) {
    return override;
  }
  for (const name of ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]) {
    try {
      return execFileSync("which", [name], { encoding: "utf8" }).trim();
    } catch {
      // try next
    }
  }
  for (const path of ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"]) {
    if (existsSync(path)) {
      return path;
    }
  }
  throw new Error("Chrome/Chromium not found; set CHROME_BIN");
}

async function waitFor(url, attempts = 80) {
  for (let i = 0; i < attempts; i += 1) {
    try {
      const response = await fetch(url);
      if (response.ok) {
        return response;
      }
    } catch {
      // retry
    }
    await sleep(250);
  }
  throw new Error(`Timed out waiting for ${url}`);
}

class Cdp {
  constructor(socket) {
    this.socket = socket;
    this.nextId = 0;
    this.pending = new Map();
    this.listeners = new Map();
    socket.addEventListener("message", (event) => {
      const message = JSON.parse(event.data);
      if (message.id) {
        const entry = this.pending.get(message.id);
        if (!entry) {
          return;
        }
        this.pending.delete(message.id);
        if (message.error) {
          entry.reject(new Error(`${entry.method}: ${message.error.message}`));
        } else {
          entry.resolve(message.result);
        }
        return;
      }
      for (const listener of this.listeners.get(message.method) ?? []) {
        listener(message.params);
      }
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
    return new Promise((resolveSend, rejectSend) => {
      this.pending.set(id, { resolve: resolveSend, reject: rejectSend, method });
    });
  }

  on(method, listener) {
    if (!this.listeners.has(method)) {
      this.listeners.set(method, []);
    }
    this.listeners.get(method).push(listener);
  }

  wait(method, timeout = 15000) {
    return new Promise((resolveWait, rejectWait) => {
      const timer = setTimeout(() => rejectWait(new Error(`Timed out waiting for ${method}`)), timeout);
      this.on(method, (params) => {
        clearTimeout(timer);
        resolveWait(params);
      });
    });
  }

  close() {
    this.socket.close();
  }
}

async function evaluate(cdp, expression, { awaitPromise = false } = {}) {
  const result = await cdp.send("Runtime.evaluate", {
    expression,
    awaitPromise,
    returnByValue: true,
    userGesture: true,
  });
  if (result.exceptionDetails) {
    throw new Error(result.exceptionDetails.exception?.description ?? "Evaluation failed");
  }
  return result.result.value;
}

async function waitForRoot(cdp) {
  for (let i = 0; i < 100; i += 1) {
    const ready = await evaluate(
      cdp,
      "Boolean(document.querySelector('#root')?.children.length || document.querySelector('main'))",
    );
    if (ready) {
      await sleep(350);
      return;
    }
    await sleep(100);
  }
  throw new Error("React app did not mount");
}

const OVERFLOW_SCRIPT = `(() => {
  const width = window.innerWidth;
  const doc = document.documentElement;
  const offenders = [];
  for (const el of document.querySelectorAll("body *")) {
    if (el.closest(".monaco-editor")) continue;
    const style = getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") continue;
    const rect = el.getBoundingClientRect();
    if (rect.width === 0 && rect.height === 0) continue;
    if (style.position === "fixed" && (rect.right > width + 1 || rect.left < -1)) {
      offenders.push({ tag: el.tagName, cls: String(el.className).slice(0, 120), left: Math.round(rect.left), right: Math.round(rect.right) });
      continue;
    }
    if (rect.right > width + 1 || rect.left < -1) {
      offenders.push({ tag: el.tagName, cls: String(el.className).slice(0, 120), left: Math.round(rect.left), right: Math.round(rect.right) });
    }
  }
  return {
    viewport: width,
    scrollWidth: doc.scrollWidth,
    documentOverflow: doc.scrollWidth > width + 1,
    offenders: doc.scrollWidth > width + 1 ? offenders.slice(0, 12) : [],
  };
})()`;

async function auditPage(cdp, axeSource, url) {
  await cdp.send("Page.navigate", { url });
  await waitForRoot(cdp);
  await evaluate(cdp, axeSource);
  const axe = await evaluate(
    cdp,
    `axe.run({ include: [document.body], exclude: [[".monaco-editor"]] }, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }).then((r) => ({
      violations: r.violations.map((v) => ({
        id: v.id, impact: v.impact, help: v.help,
        nodes: v.nodes.slice(0, 3).map((n) => ({ target: n.target, summary: n.failureSummary }))
      }))
    }))`,
    { awaitPromise: true },
  );
  const overflow = await evaluate(cdp, OVERFLOW_SCRIPT);
  return { url, axe: axe.violations, overflow };
}

async function main() {
  const base = `http://127.0.0.1:${PORT}/next`;
  const gatewayPort = Number(process.env.OPS_A11Y_GATEWAY_PORT ?? PORT + 1);
  const gatewayUrl = `http://127.0.0.1:${gatewayPort}`;
  const tempRoot = join(tmpdir(), `ops-a11y-${process.pid}-${Date.now()}`);
  const profile = join(tempRoot, "chrome-profile");
  const configPath = join(tempRoot, "config.yaml");
  await mkdir(tempRoot, { recursive: true });
  await writeFile(
    configPath,
    `version: 1
server:
  host: 127.0.0.1
  port: ${gatewayPort}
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
    model: mock-model
    models: [mock-model]
`,
  );

  const gateway = spawn(
    join(ROOT, ".venv", "bin", "python"),
    [
      "-m",
      "ops.cli.main",
      "serve",
      "--config",
      configPath,
      "--host",
      "127.0.0.1",
      "--port",
      String(gatewayPort),
    ],
    {
      cwd: ROOT,
      env: { ...process.env, OPS_CONFIG_PATH: configPath },
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  let gatewayLog = "";
  gateway.stdout.on("data", (data) => {
    gatewayLog += data.toString();
  });
  gateway.stderr.on("data", (data) => {
    gatewayLog += data.toString();
  });

  let server;
  let browser;
  let cdp;
  try {
    await waitFor(`${gatewayUrl}/healthz`, 120);
    process.env.OPS_GATEWAY_URL = gatewayUrl;
    const { preview } = await import("vite");
    server = await preview({
      root: join(ROOT, "apps", "web"),
      configFile: join(ROOT, "apps", "web", "vite.config.ts"),
      preview: { host: "127.0.0.1", port: PORT, strictPort: true },
      logLevel: "error",
    });

    await mkdir(profile, { recursive: true });
    browser = spawn(
      chromeBin(),
      [
        "--headless=new",
        "--no-sandbox",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        `--remote-debugging-port=${DEVTOOLS_PORT}`,
        `--user-data-dir=${profile}`,
        "about:blank",
      ],
      { stdio: "ignore" },
    );

    await waitFor(`http://127.0.0.1:${DEVTOOLS_PORT}/json/version`);
    const target = await fetch(`http://127.0.0.1:${DEVTOOLS_PORT}/json/new?about:blank`, {
      method: "PUT",
    }).then((response) => response.json());
    cdp = await Cdp.connect(target.webSocketDebuggerUrl);
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    const axeSource = await readFile(join(ROOT, "node_modules", "axe-core", "axe.min.js"), "utf8");

    await cdp.send("Page.navigate", { url: `${base}/` });
    await waitForRoot(cdp);
    const signup = await evaluate(
      cdp,
      `(async () => {
        const email = "a11y-${Date.now()}@example.com";
        const account = await fetch("/v1/ops/auth/signup", {
          method: "POST",
          credentials: "include",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ email, password: "a11y-correct-horse-staple" }),
        });
        if (!account.ok) {
          return { ok: false, step: "signup", status: account.status, body: (await account.text()).slice(0, 300) };
        }
        const grant = await account.json();
        const onboarding = await fetch("/v1/ops/studio/onboarding", {
          method: "PUT",
          credentials: "include",
          headers: { "content-type": "application/json", "x-ops-csrf": grant.csrf },
          body: JSON.stringify({ completed: true, mode: "free_only", provider: "mock" }),
        });
        return {
          ok: onboarding.ok,
          step: "onboarding",
          status: onboarding.status,
          csrf: Boolean(grant.csrf),
          body: onboarding.ok ? undefined : (await onboarding.text()).slice(0, 300),
        };
      })()`,
      { awaitPromise: true },
    );
    if (!signup?.ok) {
      throw new Error(`a11y authentication setup failed: ${JSON.stringify(signup)}`);
    }

    const results = [];
    for (const width of WIDTHS) {
      await cdp.send("Emulation.setDeviceMetricsOverride", {
        width,
        height: 900,
        deviceScaleFactor: 1,
        mobile: width < 768,
      });
      for (const route of ROUTES) {
        const result = await auditPage(cdp, axeSource, `${base}${route}`);
        results.push({ width, ...result });
      }
    }

    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 768,
      height: 900,
      deviceScaleFactor: 1,
      mobile: true,
    });
    await cdp.send("Page.navigate", { url: `${base}/` });
    await waitForRoot(cdp);
    await evaluate(cdp, axeSource);
    await evaluate(
      cdp,
      `window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", ctrlKey: true, bubbles: true }))`,
    );
    for (let i = 0; i < 40; i += 1) {
      if (await evaluate(cdp, "Boolean(document.querySelector('[role=dialog]'))")) {
        break;
      }
      await sleep(100);
    }
    const paletteAxe = await evaluate(
      cdp,
      `axe.run({ include: [document.querySelector('[role=dialog]')] }, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }).then((r) => ({
        violations: r.violations.map((v) => ({
          id: v.id, impact: v.impact, help: v.help,
          nodes: v.nodes.slice(0, 3).map((n) => ({ target: n.target, summary: n.failureSummary }))
        }))
      }))`,
      { awaitPromise: true },
    );
    const paletteOverflow = await evaluate(cdp, OVERFLOW_SCRIPT);
    results.push({
      width: 768,
      url: `${base}/#command-palette`,
      axe: paletteAxe.violations,
      overflow: paletteOverflow,
    });

    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 360,
      height: 900,
      deviceScaleFactor: 1,
      mobile: true,
    });
    await cdp.send("Page.navigate", { url: `${base}/` });
    await waitForRoot(cdp);
    await evaluate(cdp, axeSource);
    await evaluate(cdp, `document.querySelector('button[aria-label="Menu"]')?.click()`);
    for (let i = 0; i < 40; i += 1) {
      if (
        await evaluate(
          cdp,
          "Boolean(document.querySelector('[role=dialog][aria-label=Navigation]'))",
        )
      ) {
        break;
      }
      await sleep(100);
    }
    const drawerAxe = await evaluate(
      cdp,
      `axe.run({ include: [document.querySelector('[role=dialog][aria-label=Navigation]')] }, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }).then((r) => ({
        violations: r.violations.map((v) => ({
          id: v.id, impact: v.impact, help: v.help,
          nodes: v.nodes.slice(0, 3).map((n) => ({ target: n.target, summary: n.failureSummary }))
        }))
      }))`,
      { awaitPromise: true },
    );
    const drawerOverflow = await evaluate(cdp, OVERFLOW_SCRIPT);
    results.push({
      width: 360,
      url: `${base}/#navigation-drawer`,
      axe: drawerAxe.violations,
      overflow: drawerOverflow,
    });

    await mkdir(join(ROOT, "build", "a11y"), { recursive: true });
    await writeFile(REPORT, `${JSON.stringify(results, null, 2)}\n`);

    const violations = results.flatMap((entry) =>
      entry.axe.map((violation) => ({ width: entry.width, url: entry.url, ...violation })),
    );
    const overflow = results.filter(
      (entry) => entry.overflow.documentOverflow || entry.overflow.offenders.length,
    );

    console.log(`Checked ${results.length} authenticated page/width combinations. Report: ${REPORT}`);
    if (violations.length) {
      console.error(`Accessibility violations (${violations.length}):`);
      for (const violation of violations) {
        console.error(`  ${violation.width}px ${violation.url} [${violation.impact}] ${violation.id}: ${violation.help}`);
        for (const node of violation.nodes) {
          console.error(`    ${JSON.stringify(node.target)}`);
        }
      }
    }
    if (overflow.length) {
      console.error("Horizontal overflow detected:");
      for (const entry of overflow) {
        console.error(
          `  ${entry.width}px ${entry.url}: scrollWidth=${entry.overflow.scrollWidth} viewport=${entry.overflow.viewport}`,
        );
        for (const offender of entry.overflow.offenders) {
          console.error(`    <${offender.tag.toLowerCase()} class="${offender.cls}"> left=${offender.left} right=${offender.right}`);
        }
      }
    }
    if (violations.length || overflow.length) {
      process.exitCode = 1;
    } else {
      console.log("No accessibility violations or horizontal overflow.");
    }
  } catch (error) {
    if (gatewayLog) {
      console.error(`Gateway log:\n${gatewayLog}`);
    }
    throw error;
  } finally {
    cdp?.close();
    if (browser) {
      browser.kill("SIGKILL");
      await new Promise((resolveExit) => {
        if (browser.exitCode !== null) {
          resolveExit();
          return;
        }
        const timer = setTimeout(resolveExit, 1000);
        browser.once("exit", () => {
          clearTimeout(timer);
          resolveExit();
        });
      });
    }
    await server?.close();
    if (gateway.exitCode === null) {
      gateway.kill("SIGTERM");
      await new Promise((resolveExit) => {
        const timer = setTimeout(() => {
          if (gateway.exitCode === null) {
            gateway.kill("SIGKILL");
          }
          resolveExit();
        }, 2500);
        gateway.once("exit", () => {
          clearTimeout(timer);
          resolveExit();
        });
      });
    }
    for (let attempt = 0; attempt < 5; attempt += 1) {
      try {
        await rm(tempRoot, { recursive: true, force: true });
        break;
      } catch (error) {
        if (attempt === 4) {
          console.error(`Warning: could not remove temporary directory ${tempRoot}: ${error}`);
        } else {
          await sleep(100);
        }
      }
    }
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
