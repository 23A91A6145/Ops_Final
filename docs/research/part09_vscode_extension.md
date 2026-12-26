# PART_09 research — VS Code extension design

## Sources reviewed

- VS Code extension API: https://code.visualstudio.com/api/references/vscode-api
- Webview guide and CSP: https://code.visualstudio.com/api/extension-guides/webview
- SecretStorage: https://code.visualstudio.com/api/references/vscode-api#SecretStorage
- Extension packaging: https://code.visualstudio.com/api/working-with-extensions/publishing-extension
- Testing extensions: https://code.visualstudio.com/api/working-with-extensions/testing-extension
- OpenCode configuration: https://opencode.ai/docs/config/

## Shape

The extension is a client of the local gateway, not a second router. It uses the same loopback URL and virtual aliases. It must not store provider keys, prompts, or response bodies.

- Status bar: selected model, available/total quota rows, earliest forecast ETA. Click refreshes.
- Commands: show decisions, plan with deadline, pin model, switch mode, open Studio, start/stop/doctor, sign in/out.
- Side panel: webview view under a dedicated activity-bar container. It renders gateway facts, quota, plan table, risks, options, and recent decisions.
- Settings: gateway URL, poll interval, CLI path.
- Workspace profile: detect `pyproject.toml`, `requirements.txt`, `package.json`, `Cargo.toml`, `go.mod`, `pom.xml`, or `build.gradle` and show the profile in the panel/tooltip.

## Live updates and auth

Studio SSE is authenticated with the local session cookie. The extension stores only that local session token and CSRF token in `SecretStorage` after an explicit sign-in. It never stores the password. If SSE returns 401, the panel stays on polling and shows "polling" instead of pretending to be live.

Polling is intentionally the fallback: status, decisions, and forecast are public read endpoints; mutation commands need the local account.

## Security

- The gateway URL must be loopback (`127.0.0.1`, `localhost`, or `::1`), and must use `http://`.
- The webview CSP is `default-src 'none'`, inline styles, and a nonce for the single inline script. No remote scripts, fonts, or images.
- Dynamic text is inserted with `textContent`/DOM nodes, not HTML strings.
- Pin and mode commands call Studio actions/settings with the CSRF header; paid modes ask for confirmation.
- Start/Stop/Doctor send fixed commands to a named terminal; no user text is interpolated into a shell command.

## Packaging

The extension has no runtime dependencies. TypeScript compiles to CommonJS in `out/`; `@vscode/vsce` packages a `.vsix` with `--no-dependencies`. The gateway client is tested with Node's built-in test runner by mocking `fetch`, so CI does not need an Electron display for protocol tests. A full `@vscode/test-electron` run needs a display or Xvfb; it was not available in this offline session.

## Result

The extension compiles, six gateway-client tests pass, and `ops-adaptive-model-optimizer-0.1.0.vsix` builds locally. The panel and commands were not exercised inside a running VS Code window in this session.
