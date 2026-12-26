# PART_06 research — tool-call formats

## Sources reviewed

- Gemini API function calling:
  https://ai.google.dev/gemini-api/docs/interactions/function-calling
- OpenAI-compatible function calling fixture:
  `tests/fixtures/opencode_tool_call_request.json`
- Hugging Face function-calling guide:
  https://huggingface.co/docs/inference-providers/guides/function-calling

## Normal form

Ops converts every inbound tool definition, call, and result into one internal form:

- `ToolDefinition(name, description, parameters)`;
- `ToolCall(id, name, arguments: dict)`;
- `ToolResult(call_id, name, content, is_error)`.

The normal form is then rendered for the target provider. Arguments are always parsed
to a mapping; malformed JSON is rejected rather than executed. Missing ids are
generated deterministically from name and argument digest so A->B->A round trips keep
call identity stable.

## Supported shapes

1. **OpenAI-style** — tools under `type=function`; calls under
   `tool_calls[*].function.{name,arguments}`; results as `role=tool`.
2. **Gemini-style** — declarations under `functionDeclarations` with `parameters`;
   calls under `functionCall` / `function_calls` with `args`; results as
   `functionResponse`.
3. **Text-JSON fallback** — a fenced or bare JSON object
   `{"tool":"name","arguments":{...}}`. This is used only when the selected model
   has `tools=false`. The model can never execute a command directly; the
   orchestrator validates the call against its permission policy first.

## Tests

The fixture directory `tests/fixtures/conversations/` contains ten sanitised
conversations spanning OpenAI, Gemini, and text-JSON shapes. Property-style tests
round trip each definition/call/result A->B->A and assert names, arguments, and ids
are preserved or deterministically repaired.
