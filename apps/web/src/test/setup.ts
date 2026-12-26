import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

const respond = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const defaultFetch = vi.fn(async (input: RequestInfo | URL) => {
  const url = String(input);
  if (url.includes("/v1/ops/auth/status")) {
    return respond({ enabled: true, has_users: true, signed_in: false, user: null });
  }
  if (url.includes("/v1/ops/version")) {
    return respond({ version: "0.1.0-test" });
  }
  return respond({ error: { message: "not found", code: "not_found" } }, 404);
});

globalThis.fetch = defaultFetch as unknown as typeof fetch;

afterEach(() => {
  cleanup();
  localStorage.clear();
  defaultFetch.mockClear();
});
