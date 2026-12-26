const test = require("node:test");
const assert = require("node:assert/strict");

const { GatewayClient, GatewayError, normalizeGatewayUrl } = require("../out/gateway.js");

function secrets(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    values,
    async get(key) {
      return values.get(key);
    },
    async store(key, value) {
      values.set(key, value);
    },
    async delete(key) {
      values.delete(key);
    },
  };
}

test("normalizes loopback gateway URLs", () => {
  assert.equal(normalizeGatewayUrl("http://127.0.0.1:8787/"), "http://127.0.0.1:8787");
  assert.equal(normalizeGatewayUrl("http://localhost:9000/app"), "http://localhost:9000");
  assert.equal(normalizeGatewayUrl("http://[::1]:8787"), "http://[::1]:8787");
});

test("rejects remote, https, and malformed gateway URLs", () => {
  assert.throws(() => normalizeGatewayUrl("http://example.com:8787"), /loopback/);
  assert.throws(() => normalizeGatewayUrl("https://127.0.0.1:8787"), /http/);
  assert.throws(() => normalizeGatewayUrl("not a url"), /Invalid/);
});

test("reads status and reports a network error with a hint", async (t) => {
  const original = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = original;
  });
  const client = new GatewayClient(() => "http://127.0.0.1:8787", secrets());
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ status: "ok", version: "0.1.0", quota: [] }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  const status = await client.status();
  assert.equal(status.version, "0.1.0");

  globalThis.fetch = async () => {
    throw new Error("connection refused");
  };
  await assert.rejects(client.status(), (error) => {
    assert.ok(error instanceof GatewayError);
    assert.equal(error.code, "network_error");
    assert.match(error.hint, /ops serve/);
    return true;
  });
});

test("surfaces gateway error codes and hints", async (t) => {
  const original = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = original;
  });
  const client = new GatewayClient(() => "http://127.0.0.1:8787", secrets());
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ error: { message: "local sign-in required", code: "unauthorized" } }), {
      status: 401,
      headers: { "content-type": "application/json" },
    });
  await assert.rejects(client.status(), (error) => {
    assert.equal(error.status, 401);
    assert.equal(error.code, "unauthorized");
    assert.match(error.hint, /Sign in/);
    return true;
  });
});

test("sign-in stores the local token and csrf, never provider keys", async (t) => {
  const original = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = original;
  });
  const store = secrets();
  const client = new GatewayClient(() => "http://127.0.0.1:8787", store);
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ csrf: "csrf-token", user: { email: "admin@localhost" } }), {
      status: 200,
      headers: {
        "content-type": "application/json",
        "set-cookie": "ops_session=session-token; Path=/; HttpOnly; SameSite=Lax",
      },
    });
  const session = await client.signIn("admin@localhost", "correct horse battery");
  assert.equal(session.user.email, "admin@localhost");
  assert.equal(store.values.get("ops.session"), "session-token");
  assert.equal(store.values.get("ops.csrf"), "csrf-token");
  assert.equal([...store.values.keys()].some((key) => /key|secret|password/i.test(key)), false);
});

test("mutations require a local session", async () => {
  const client = new GatewayClient(() => "http://127.0.0.1:8787", secrets());
  await assert.rejects(client.studioAction("pin", "mock/strong"), /Sign in/);
  await assert.rejects(client.setMode("free_only"), /Sign in/);
});
