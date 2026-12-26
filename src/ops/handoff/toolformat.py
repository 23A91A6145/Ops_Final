"""Tool definition, call, and result normalisation across provider formats."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any


class ToolFormatError(ValueError):
    pass


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    name: str
    content: str
    is_error: bool = False


def _stable_id(name: str, arguments: dict[str, Any]) -> str:
    payload = json.dumps({"name": name, "arguments": arguments}, sort_keys=True, default=str)
    return "call_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _arguments(value: Any) -> dict[str, Any]:
    if value is None or value == "":
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError as exc:
            raise ToolFormatError("tool arguments are not valid JSON") from exc
        if not isinstance(parsed, dict):
            raise ToolFormatError("tool arguments must be a JSON object")
        return parsed
    raise ToolFormatError("tool arguments must be a mapping or JSON object string")


def _name(value: Any) -> str:
    name = str(value or "").strip()
    if not name:
        raise ToolFormatError("tool call is missing a name")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}", name):
        raise ToolFormatError(f"invalid tool name: {name}")
    return name


def definition_to_openai(definition: ToolDefinition) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": definition.name,
            "description": definition.description,
            "parameters": definition.parameters or {"type": "object", "properties": {}},
        },
    }


def definitions_to_openai(definitions: list[ToolDefinition]) -> list[dict[str, Any]]:
    return [definition_to_openai(item) for item in definitions]


def definition_from_openai(raw: dict[str, Any]) -> ToolDefinition:
    function = raw.get("function") if isinstance(raw.get("function"), dict) else raw
    if not isinstance(function, dict):
        raise ToolFormatError("invalid OpenAI tool definition")
    return ToolDefinition(
        name=_name(function.get("name")),
        description=str(function.get("description", "")),
        parameters=_arguments(function.get("parameters")) if function.get("parameters") else {},
    )


def definitions_from_openai(value: Any) -> list[ToolDefinition]:
    if isinstance(value, dict):
        value = value.get("tools") if "tools" in value else [value]
    if not isinstance(value, list):
        raise ToolFormatError("OpenAI tools must be a list")
    return [definition_from_openai(item) for item in value if isinstance(item, dict)]


def definition_to_gemini(definition: ToolDefinition) -> dict[str, Any]:
    result: dict[str, Any] = {"name": definition.name}
    if definition.description:
        result["description"] = definition.description
    if definition.parameters:
        result["parameters"] = definition.parameters
    return result


def definitions_to_gemini(definitions: list[ToolDefinition]) -> dict[str, Any]:
    return {"functionDeclarations": [definition_to_gemini(item) for item in definitions]}


def definition_from_gemini(raw: dict[str, Any]) -> ToolDefinition:
    return ToolDefinition(
        name=_name(raw.get("name")),
        description=str(raw.get("description", "")),
        parameters=_arguments(raw.get("parameters")) if raw.get("parameters") else {},
    )


def definitions_from_gemini(value: Any) -> list[ToolDefinition]:
    if isinstance(value, dict):
        items = value.get("functionDeclarations") or value.get("function_declarations") or value
        if isinstance(items, dict):
            items = [items]
    else:
        items = value
    if not isinstance(items, list):
        raise ToolFormatError("Gemini tools must contain functionDeclarations")
    return [definition_from_gemini(item) for item in items if isinstance(item, dict)]


def normalize_definitions(value: Any, *, style: str = "auto") -> list[ToolDefinition]:
    if style == "openai":
        return definitions_from_openai(value)
    if style == "gemini":
        return definitions_from_gemini(value)
    if isinstance(value, dict) and (
        "functionDeclarations" in value or "function_declarations" in value
    ):
        return definitions_from_gemini(value)
    if isinstance(value, list) and value and isinstance(value[0], dict):
        first = value[0]
        if "functionDeclarations" in first or "function_declarations" in first:
            return definitions_from_gemini(value)
        if first.get("type") == "function" or "function" in first:
            return definitions_from_openai(value)
        if "name" in first:
            return definitions_from_gemini(value)
    if isinstance(value, dict):
        return definitions_from_openai(value)
    raise ToolFormatError("unsupported tool definition format")


def _call_from_openai(raw: dict[str, Any]) -> ToolCall:
    function = raw.get("function") if isinstance(raw.get("function"), dict) else raw
    if not isinstance(function, dict):
        raise ToolFormatError("invalid OpenAI tool call")
    name = _name(function.get("name"))
    arguments = _arguments(function.get("arguments", function.get("parameters")))
    raw_id = str(raw.get("id") or function.get("id") or "").strip()
    return ToolCall(id=raw_id or _stable_id(name, arguments), name=name, arguments=arguments)


def _call_from_gemini(raw: dict[str, Any]) -> ToolCall:
    inner = raw.get("functionCall") or raw.get("function_call")
    if not isinstance(inner, dict):
        inner = raw
    if not isinstance(inner, dict):
        raise ToolFormatError("invalid Gemini tool call")
    name = _name(inner.get("name"))
    arguments = _arguments(inner.get("args", inner.get("arguments", inner.get("parameters"))))
    raw_id = str(raw.get("id") or inner.get("id") or "").strip()
    return ToolCall(id=raw_id or _stable_id(name, arguments), name=name, arguments=arguments)


def _call_from_text_item(raw: dict[str, Any]) -> ToolCall:
    name = _name(raw.get("tool") or raw.get("name"))
    arguments = _arguments(raw.get("arguments", raw.get("args", raw.get("parameters"))))
    raw_id = str(raw.get("id") or raw.get("call_id") or "").strip()
    return ToolCall(id=raw_id or _stable_id(name, arguments), name=name, arguments=arguments)


def _parse_text_payload(text: str) -> Any:
    stripped = text.strip()
    blocks = re.findall(r"```(?:json)?\s*(.*?)```", stripped, flags=re.IGNORECASE | re.DOTALL)
    candidates = blocks or [stripped]
    parsed: list[Any] = []
    for chunk in candidates:
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            parsed.append(json.loads(chunk))
            continue
        except ValueError:
            pass
        decoder = json.JSONDecoder()
        for match in re.finditer(r"[\[{]", chunk):
            try:
                value, _ = decoder.raw_decode(chunk[match.start() :])
            except ValueError:
                continue
            parsed.append(value)
            break
    if not parsed:
        raise ToolFormatError("text fallback did not contain JSON")
    if len(parsed) == 1:
        return parsed[0]
    return parsed


def _iter_call_payload(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, str):
        value = _parse_text_payload(value)
    if isinstance(value, list):
        items: list[dict[str, Any]] = []
        for item in value:
            items.extend(_iter_call_payload(item))
        return items
    if not isinstance(value, dict):
        return []
    for key in ("tool_calls", "functionCalls", "function_calls", "calls", "tools"):
        if isinstance(value.get(key), list):
            return _iter_call_payload(value[key])
    if isinstance(value.get("content"), str):
        return _iter_call_payload(value["content"])
    if isinstance(value.get("message"), dict):
        return _iter_call_payload(value["message"])
    return [value]


def normalize_calls(value: Any, *, style: str = "auto") -> list[ToolCall]:
    calls: list[ToolCall] = []
    for item in _iter_call_payload(value):
        if style == "openai" or (style == "auto" and "function" in item):
            calls.append(_call_from_openai(item))
        elif style == "gemini" or (
            style == "auto" and ("functionCall" in item or "function_call" in item)
        ):
            calls.append(_call_from_gemini(item))
        else:
            calls.append(_call_from_text_item(item))
    return calls


def tools_to_openai(definitions: list[ToolDefinition]) -> list[dict[str, Any]]:
    return definitions_to_openai(definitions)


def tools_to_gemini(definitions: list[ToolDefinition]) -> dict[str, Any]:
    return definitions_to_gemini(definitions)


def call_to_openai(call: ToolCall) -> dict[str, Any]:
    return {
        "id": call.id,
        "type": "function",
        "function": {
            "name": call.name,
            "arguments": json.dumps(call.arguments, sort_keys=True),
        },
    }


def calls_to_openai(calls: list[ToolCall]) -> list[dict[str, Any]]:
    return [call_to_openai(call) for call in calls]


def call_to_gemini(call: ToolCall) -> dict[str, Any]:
    return {
        "id": call.id,
        "functionCall": {"name": call.name, "args": call.arguments},
    }


def calls_to_gemini(calls: list[ToolCall]) -> list[dict[str, Any]]:
    return [call_to_gemini(call) for call in calls]


def call_to_text(call: ToolCall) -> str:
    return json.dumps(
        {"id": call.id, "tool": call.name, "arguments": call.arguments},
        sort_keys=True,
    )


def calls_to_text(calls: list[ToolCall]) -> str:
    return json.dumps(
        [{"id": call.id, "tool": call.name, "arguments": call.arguments} for call in calls],
        sort_keys=True,
    )


def result_to_openai(result: ToolResult) -> dict[str, Any]:
    return {
        "role": "tool",
        "tool_call_id": result.call_id,
        "name": result.name,
        "content": result.content,
        "is_error": result.is_error,
    }


def result_from_openai(raw: dict[str, Any]) -> ToolResult:
    return ToolResult(
        call_id=str(raw.get("tool_call_id") or raw.get("id") or ""),
        name=str(raw.get("name") or "tool"),
        content=str(raw.get("content", "")),
        is_error=bool(raw.get("is_error", False)),
    )


def result_to_gemini(result: ToolResult) -> dict[str, Any]:
    return {
        "id": result.call_id,
        "functionResponse": {
            "name": result.name,
            "response": {"content": result.content, "error": result.is_error},
        },
    }


def result_from_gemini(raw: dict[str, Any]) -> ToolResult:
    inner = raw.get("functionResponse") or raw.get("function_response")
    if not isinstance(inner, dict):
        inner = raw
    response = inner.get("response")
    if isinstance(response, dict):
        content = str(response.get("content", response.get("result", "")))
        is_error = bool(response.get("error", False))
    else:
        content = str(response or "")
        is_error = False
    return ToolResult(
        call_id=str(raw.get("id") or inner.get("id") or ""),
        name=str(inner.get("name") or "tool"),
        content=content,
        is_error=is_error,
    )


def result_to_text(result: ToolResult) -> str:
    return json.dumps(
        {
            "id": result.call_id,
            "tool": result.name,
            "content": result.content,
            "error": result.is_error,
        },
        sort_keys=True,
    )


def normalize_results(value: Any, *, style: str = "auto") -> list[ToolResult]:
    items = value if isinstance(value, list) else [value]
    results: list[ToolResult] = []
    for item in items:
        if isinstance(item, ToolResult):
            results.append(item)
            continue
        if isinstance(item, str):
            item = _parse_text_payload(item)
        if isinstance(item, list):
            results.extend(normalize_results(item, style=style))
            continue
        if not isinstance(item, dict):
            continue
        if style == "openai" or (style == "auto" and item.get("role") == "tool"):
            results.append(result_from_openai(item))
        elif style == "gemini" or (
            style == "auto" and ("functionResponse" in item or "function_response" in item)
        ):
            results.append(result_from_gemini(item))
        else:
            inner_value = item.get("result")
            inner: dict[str, Any] = inner_value if isinstance(inner_value, dict) else item
            results.append(
                ToolResult(
                    call_id=str(inner.get("id") or inner.get("call_id") or ""),
                    name=str(inner.get("tool") or inner.get("name") or "tool"),
                    content=str(inner.get("content", "")),
                    is_error=bool(inner.get("error", False)),
                )
            )
    return results


def text_tool_protocol(definitions: list[ToolDefinition]) -> str:
    schema = [
        {
            "name": item.name,
            "description": item.description,
            "parameters": item.parameters or {"type": "object", "properties": {}},
        }
        for item in definitions
    ]
    return (
        "Tools are unavailable as native calls. To call a tool, return JSON only:\n"
        '{"tool":"tool_name","arguments":{}}\n'
        "Do not wrap the JSON in prose. Multiple calls may be returned as a JSON list.\n"
        f"Available tools: {json.dumps(schema, sort_keys=True)}"
    )
