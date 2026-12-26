let csrfToken = null;

export class ApiError extends Error {
  constructor(message, { status = 0, code = "request_failed" } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function setCsrf(token) {
  csrfToken = token || null;
}

export function getCsrf() {
  return csrfToken;
}

async function request(path, { method = "GET", body, headers = {} } = {}) {
  const requestHeaders = { Accept: "application/json", ...headers };
  if (body !== undefined) requestHeaders["Content-Type"] = "application/json";
  if (method !== "GET" && method !== "HEAD" && csrfToken) {
    requestHeaders["X-Ops-CSRF"] = csrfToken;
  }
  let response;
  try {
    response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: requestHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    throw new ApiError("Gateway is unreachable. Is `ops serve` running?", {
      code: "network_error",
    });
  }
  const text = await response.text();
  let payload = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }
  if (!response.ok) {
    const detail = payload?.error || {};
    if (response.status === 401 && !path.startsWith("/v1/ops/auth/") && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("ops:unauthorized"));
    }
    throw new ApiError(detail.message || `Request failed (${response.status})`, {
      status: response.status,
      code: detail.code || String(response.status),
    });
  }
  return payload;
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: "POST", body }),
  put: (path, body) => request(path, { method: "PUT", body }),
  patch: (path, body) => request(path, { method: "PATCH", body }),
  del: (path) => request(path, { method: "DELETE" }),
};

export function streamEvents({ onEvent, onError, onOpen }) {
  if (typeof EventSource === "undefined") return null;
  const source = new EventSource("/v1/ops/events");
  source.onopen = () => onOpen?.();
  source.onmessage = (message) => {
    try {
      onEvent?.(JSON.parse(message.data));
    } catch {
      onError?.(new Error("live event was not valid JSON"));
    }
  };
  source.onerror = () => onError?.(new Error("live connection interrupted"));
  return source;
}
