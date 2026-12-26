# PART_06 research — researcher safety

## Sources reviewed

- RFC 9309, Robots Exclusion Protocol: https://www.rfc-editor.org/rfc/rfc9309
- OWASP LLM01:2026 prompt injection:
  https://genai.owasp.org/llm2026/llm012026-prompt-injection/
- Ops `AGENTS.md` network and untrusted-input rules.

## Policy

- Fetch only `http` or `https` URLs whose host is on the configured allow-list.
  Subdomains are allowed only when explicitly listed.
- Block credentials in URLs, non-default unsafe schemes, and redirects. A redirect is
  never followed automatically because it can escape the allow-list.
- Fetch and honour `robots.txt` for the Ops user agent. Use the longest matching
  allow/disallow rule; 4xx robots means allow, 5xx/unreachable robots means deny.
- Rate-limit per host and cache responses for 24 hours, keyed by URL and user agent.
- Cap response bytes and extraction size. Ignore links inside pages.
- Treat fetched text as untrusted data. Remove lines that look like instructions
  (`ignore previous`, `system prompt`, `execute`, `run command`, `reveal`, etc.) and
  report how many lines were removed.
- Return short snippets with source URL and fetch date; never return a whole page.
- Never grant tools, permissions, or secrets from fetched text.

## Tests

Unit tests inject a fake fetcher to prove:

- allow-listed pages return snippets with URL/date;
- blocked domains are rejected before fetch;
- robots disallow blocks the fetch;
- redirect/malformed URLs are rejected;
- instruction-like lines are stripped;
- a 24h cache hit avoids a second network call.
