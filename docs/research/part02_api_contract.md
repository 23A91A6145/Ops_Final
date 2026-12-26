# Part 2 API contract research

Date: 2026-11-30.

## OpenAI Chat Completions

- Request fields: `model`, `messages`, `tools`, `tool_choice`, `stream`, `stream_options`, `parallel_tool_calls`. Assistant tool calls use `tool_calls[].function.arguments` as a JSON string; tool results use `role: "tool"` with `tool_call_id`. Source: `https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create`
- Non-stream response: `id`, `object: "chat.completion"`, `created`, `model`, `choices`, `usage`. Source: same.
- Streaming is SSE: `data: {chunk}\n\n`, ending `data: [DONE]\n\n`. Chunks use `object: "chat.completion.chunk"`, `choices[].delta`, fragmented `delta.tool_calls[].index`, and final `finish_reason: "tool_calls"`. With `stream_options.include_usage`, usage appears only on the final chunk with empty `choices`. Source: `https://developers.openai.com/api/reference/resources/chat/subresources/completions/streaming-events`
- Error body: `{"error":{"code":..., "message":..., "param":..., "type":...}}`; common statuses 400/401/403/429/500/503. Source: `https://developers.openai.com/api/docs/guides/error-codes`

## FastAPI and SSE

- FastAPI 0.135+ has `fastapi.sse.EventSourceResponse`; raw `StreamingResponse(media_type="text/event-stream")` remains valid and explicit. Source: `https://fastapi.tiangolo.com/tutorial/server-sent-events/`
- Custom exception handlers can convert FastAPI validation errors to OpenAI-shaped errors. Source: `https://fastapi.tiangolo.com/tutorial/handling-errors/`
- ASGI sends status and headers before body; after streaming starts, errors must be in-band or end the stream. Source: `https://asgi.readthedocs.io/en/latest/specs/www.html`

## OpenCode config

- Installed 1.18.3 uses singular `provider`, `npm`, `options.baseURL`. Source: `https://raw.githubusercontent.com/anomalyco/opencode/v1.18.3/packages/web/src/content/docs/providers.mdx`
- Current v2 uses `providers`, `package`, `settings.baseURL`, `models` with `modelID` and capabilities. Source: `https://opencode.ai/docs/providers/`
- V1 Zen endpoints were `https://opencode.ai/zen/v1/chat/completions` and `/zen/v1/models`. Source: `https://raw.githubusercontent.com/anomalyco/opencode/v1.18.3/packages/web/src/content/docs/zen.mdx`
- Current Console inference uses `https://opencode.ai/inference/openai/v1/chat/completions` and `https://opencode.ai/inference/v1/models`; free-tier chat models only work inside OpenCode, and external clients get 403. Source: `https://opencode.ai/docs/console/api/inference`

## Tool-call proxy risks

- Streaming tool calls are fragmented and must be aggregated by `index`.
- `arguments` may be invalid JSON; validate before use.
- Chat Completions and Responses tool formats are not interchangeable.
- Custom OpenCode models need explicit capability metadata for tools. Source: `https://developers.openai.com/api/docs/guides/function-calling`

## Ops decision

Implement raw SSE framing directly, preserve tool-call fields verbatim, retry only before the first streamed chunk, and expose OpenAI-shaped errors with `x-ops-model` and `x-ops-reason`.
