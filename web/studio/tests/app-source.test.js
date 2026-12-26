import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../app.js", import.meta.url), "utf8");

test("active route marker does not shadow delegated clicks", () => {
  assert.match(source, /documentElement\.dataset\.activeRoute\s*=\s*state\.route/);
  assert.doesNotMatch(source, /documentElement\.dataset\.route\s*=/);
});

test("delegated click handler ignores the document element", () => {
  assert.match(source, /target\s*===\s*document\.documentElement/);
  assert.match(source, /target\.hasAttribute\("data-route"\)/);
});

test("auth forms submit through the delegated submit handler", () => {
  assert.match(source, /root\.addEventListener\("submit", handleSubmit\)/);
  assert.match(source, /form\.id === "authForm"/);
  assert.match(source, /\/v1\/ops\/auth\/signup/);
  assert.match(source, /\/v1\/ops\/auth\/login/);
});

test("live snapshots patch chrome instead of repainting the full view", () => {
  assert.match(source, /function liveSignature\(\)/);
  assert.match(source, /function patchStatusBar\(\)/);
  assert.match(source, /current\.dataset\.signature === html/);
  assert.match(source, /if \(liveDirty && !typing && !formDirty && !state\.paletteOpen\)/);
  assert.match(source, /let formDirty = false;/);
  assert.match(source, /event\.target instanceof HTMLElement && event\.target\.closest\("form"\)/);
  assert.match(source, /shellView\(state, viewForRoute\(state\), \{ animate: shouldAnimate \}\)/);
});

test("page transition animation is opt-in, not applied on every render", () => {
  const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
  const views = readFileSync(new URL("../views.js", import.meta.url), "utf8");
  assert.match(css, /\.view-enter\.is-animated \{ animation: view-in/);
  assert.doesNotMatch(css, /\.view-enter \{ max-width: 1500px; margin: 0 auto; animation: view-in/);
  assert.match(views, /animate \? "is-animated" : ""/);
});

test("live refresh cannot fire after sign-out", () => {
  assert.match(source, /function stopEvents\(\) \{[\s\S]*?window\.clearTimeout\(liveTimer\)/);
  assert.match(source, /if \(!state\.auth\.signed_in\) return;/);
});

test("plan toast uses a human summary instead of raw epoch values", () => {
  assert.doesNotMatch(source, /pushToast\("Plan generated\.", "ok", plan\.summary/);
  assert.match(source, /pushToast\("Plan generated\.", "ok", `\$\{plan\.feasible/);
  assert.match(source, /confidenceLabel\(plan\.confidence\)/);
});

test("theme cycle hint lists the high-contrast default first", () => {
  assert.match(source, /Cycle Obsidian, Aurora, Midnight, Graphite, Ember, Daylight/);
});

test("dark high-contrast theme and effects are the defaults", () => {
  const boot = readFileSync(new URL("../theme-boot.js", import.meta.url), "utf8");
  const state = readFileSync(new URL("../state.js", import.meta.url), "utf8");
  const index = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.match(boot, /theme: "obsidian"/);
  assert.match(boot, /effects: true/);
  assert.match(state, /obsidian: \{ label: "Obsidian", base: "dark"/);
  assert.match(index, /data-theme="obsidian"/);
  assert.match(index, /data-effects="on"/);
});
