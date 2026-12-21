import json
import re
from dataclasses import dataclass
from typing import Protocol

import httpx


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class ProviderResponse:
    text: str
    tool_calls: list[ToolCall]
    usage: dict
    stop_reason: str | None
    error: str | None = None


class ProviderError(RuntimeError):
    pass


class Provider(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> ProviderResponse:
        ...


def _usage_int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError) as exc:
        raise ProviderError("Invalid usage data.") from exc


def _normalize_usage(usage: dict | None, style: str = "openai") -> dict:
    if usage is None:
        usage = {}
    if not isinstance(usage, dict):
        raise ProviderError("Invalid usage data.")
    if style == "anthropic":
        return {
            "input_tokens": _usage_int(usage.get("input_tokens", 0)),
            "output_tokens": _usage_int(usage.get("output_tokens", 0)),
            "cache_read_tokens": _usage_int(usage.get("cache_read_input_tokens", 0)),
        }
    details = usage.get("prompt_tokens_details") or {}
    if not isinstance(details, dict):
        details = {}
    cache = (
        details.get("cached_tokens")
        or usage.get("cache_read_tokens")
        or usage.get("cache_read_input_tokens")
        or 0
    )
    return {
        "input_tokens": _usage_int(
            usage.get("prompt_tokens", usage.get("input_tokens", 0))
        ),
        "output_tokens": _usage_int(
            usage.get("completion_tokens", usage.get("output_tokens", 0))
        ),
        "cache_read_tokens": _usage_int(cache),
    }


def _openai_tools(tools: list[dict]) -> list[dict]:
    converted = []
    for tool in tools:
        converted.append(
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool.get("parameters", {"type": "object", "properties": {}}),
                },
            }
        )
    return converted


def _anthropic_tools(tools: list[dict]) -> list[dict]:
    return [
        {
            "name": tool["name"],
            "description": tool.get("description", ""),
            "input_schema": tool.get("parameters", {"type": "object", "properties": {}}),
        }
        for tool in tools
    ]


class _OpenAIBase:
    def __init__(
        self,
        model: str,
        base_url: str,
        api_key: str,
        max_tokens: int = 32000,
        temperature: float = 0.0,
        timeout: float = 120.0,
        transport=None,
        extra_body: dict | None = None,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.extra_body = dict(extra_body or {})
        self.client = httpx.Client(timeout=timeout, transport=transport)

    def _post(self, body: dict) -> dict:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            response = self.client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=body,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Transport error: {type(exc).__name__}.") from exc
        if response.status_code < 200 or response.status_code >= 300:
            raise ProviderError(f"HTTP error {response.status_code}.")
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError("Invalid JSON response.") from exc
        if not isinstance(data, dict):
            raise ProviderError("Invalid JSON response.")
        return data

    def _parse_choice(self, data: dict) -> tuple[str, list[ToolCall], str | None, dict]:
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError("Invalid response.")
        choice = choices[0]
        if not isinstance(choice, dict):
            raise ProviderError("Invalid response.")
        message = choice.get("message") or {}
        if not isinstance(message, dict):
            raise ProviderError("Invalid response.")
        text = message.get("content") or ""
        if not isinstance(text, str):
            text = str(text)
        raw_tool_calls = message.get("tool_calls") or []
        if not isinstance(raw_tool_calls, list):
            raise ProviderError("Invalid response.")
        tool_calls = []
        for raw in raw_tool_calls:
            if not isinstance(raw, dict):
                raise ProviderError("Invalid response.")
            function = raw.get("function") or {}
            if not isinstance(function, dict):
                raise ProviderError("Invalid response.")
            arguments = function.get("arguments")
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments) if arguments.strip() else {}
                except json.JSONDecodeError:
                    arguments = {}
            if not isinstance(arguments, dict):
                arguments = {}
            tool_calls.append(
                ToolCall(
                    id=str(raw.get("id", "")),
                    name=str(function.get("name", "")),
                    arguments=arguments,
                )
            )
        finish_reason = choice.get("finish_reason")
        if finish_reason == "content_filter" or message.get("refusal"):
            stop_reason = "refusal"
        else:
            stop_reason = finish_reason
        return text, tool_calls, stop_reason, _normalize_usage(data.get("usage"))


class OpenAIChatProvider(_OpenAIBase):
    def complete(self, messages: list[dict], tools: list[dict]) -> ProviderResponse:
        body = {
            "model": self.model,
            "messages": messages,
            "tools": _openai_tools(tools),
            "tool_choice": "auto",
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        body.update(self.extra_body)
        data = self._post(body)
        text, tool_calls, stop_reason, usage = self._parse_choice(data)
        return ProviderResponse(
            text=text,
            tool_calls=tool_calls,
            usage=usage,
            stop_reason=stop_reason,
        )


class JsonProtocolProvider(_OpenAIBase):
    def __init__(
        self,
        model: str,
        base_url: str,
        api_key: str,
        max_tokens: int = 32000,
        temperature: float = 0.0,
        timeout: float = 120.0,
        transport=None,
        extra_body: dict | None = None,
    ):
        super().__init__(
            model,
            base_url,
            api_key,
            max_tokens=max_tokens,
            temperature=temperature,
            timeout=timeout,
            transport=transport,
            extra_body=extra_body,
        )
        self._counter = 0

    def complete(self, messages: list[dict], tools: list[dict]) -> ProviderResponse:
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        body.update(self.extra_body)
        data = self._post(body)
        text, _ignored, stop_reason, usage = self._parse_choice(data)
        if stop_reason == "refusal":
            return ProviderResponse(
                text=text,
                tool_calls=[],
                usage=usage,
                stop_reason="refusal",
            )
        call, error = parse_json_reply(text)
        if call is not None:
            self._counter += 1
            return ProviderResponse(
                text=text,
                tool_calls=[
                    ToolCall(
                        id=f"json-{self._counter}",
                        name=call["tool"],
                        arguments=call["arguments"],
                    )
                ],
                usage=usage,
                stop_reason="tool_calls",
            )
        if error is not None:
            return ProviderResponse(
                text=text,
                tool_calls=[],
                usage=usage,
                stop_reason=stop_reason,
                error=error,
            )
        return ProviderResponse(
            text=text,
            tool_calls=[],
            usage=usage,
            stop_reason=stop_reason,
        )


def _tool_call_parts(call):
    if isinstance(call, ToolCall):
        return call.id, call.name, call.arguments
    if isinstance(call, dict) and "function" in call:
        function = call.get("function") or {}
        arguments = function.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments) if arguments.strip() else {}
            except json.JSONDecodeError:
                arguments = {}
        if not isinstance(arguments, dict):
            arguments = {}
        return (
            str(call.get("id", "")),
            str(function.get("name", "")),
            arguments,
        )
    if isinstance(call, dict):
        return (
            str(call.get("id", "")),
            str(call.get("name", "")),
            call.get("arguments") if isinstance(call.get("arguments"), dict) else {},
        )
    return "", "", {}


def to_anthropic_messages(messages: list[dict]) -> tuple[str, list[dict]]:
    system_parts = [
        message.get("content", "")
        for message in messages
        if message.get("role") == "system"
    ]
    system_text = "\n".join(part for part in system_parts if part)
    converted: list[dict] = []
    index = 0
    while index < len(messages):
        message = messages[index]
        role = message.get("role")
        if role == "system":
            index += 1
            continue
        if role == "tool":
            blocks = []
            while index < len(messages) and messages[index].get("role") == "tool":
                tool_message = messages[index]
                content = tool_message.get("content", "")
                if not isinstance(content, str):
                    content = json.dumps(content)
                blocks.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tool_message.get("tool_call_id", ""),
                        "content": content,
                    }
                )
                index += 1
            converted.append({"role": "user", "content": blocks})
            continue
        if role == "assistant":
            tool_calls = message.get("tool_calls") or []
            if tool_calls:
                blocks = []
                if message.get("content"):
                    blocks.append({"type": "text", "text": message["content"]})
                for call in tool_calls:
                    call_id, name, arguments = _tool_call_parts(call)
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": call_id,
                            "name": name,
                            "input": arguments,
                        }
                    )
                converted.append({"role": "assistant", "content": blocks})
            else:
                converted.append(
                    {"role": "assistant", "content": message.get("content", "")}
                )
            index += 1
            continue
        converted.append({"role": role, "content": message.get("content", "")})
        index += 1
    return system_text, converted


class AnthropicProvider:
    def __init__(
        self,
        model: str,
        base_url: str = "https://api.anthropic.com",
        api_key: str = "",
        max_tokens: int = 32000,
        temperature: float = 0.0,
        timeout: float = 120.0,
        transport=None,
        extra_body: dict | None = None,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.extra_body = dict(extra_body or {})
        self.client = httpx.Client(timeout=timeout, transport=transport)

    def complete(self, messages: list[dict], tools: list[dict]) -> ProviderResponse:
        system_text, converted = to_anthropic_messages(messages)
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": converted,
            "tools": _anthropic_tools(tools),
        }
        if system_text:
            body["system"] = system_text
        body.update(self.extra_body)
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        try:
            response = self.client.post(
                f"{self.base_url}/v1/messages",
                headers=headers,
                json=body,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Transport error: {type(exc).__name__}.") from exc
        if response.status_code < 200 or response.status_code >= 300:
            raise ProviderError(f"HTTP error {response.status_code}.")
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError("Invalid JSON response.") from exc
        if not isinstance(data, dict):
            raise ProviderError("Invalid JSON response.")
        text_parts = []
        tool_calls = []
        content = data.get("content") or []
        if not isinstance(content, list):
            raise ProviderError("Invalid response.")
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                text_parts.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                arguments = block.get("input", {})
                if not isinstance(arguments, dict):
                    arguments = {}
                tool_calls.append(
                    ToolCall(
                        id=str(block.get("id", "")),
                        name=str(block.get("name", "")),
                        arguments=arguments,
                    )
                )
        stop_reason = data.get("stop_reason")
        if stop_reason == "refusal":
            stop_reason = "refusal"
        return ProviderResponse(
            text="".join(text_parts),
            tool_calls=tool_calls,
            usage=_normalize_usage(data.get("usage"), style="anthropic"),
            stop_reason=stop_reason,
        )


def parse_json_reply(text: str) -> tuple[dict | None, str | None]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped).strip()
    decoder = json.JSONDecoder()
    objects = []
    index = 0
    while True:
        start = stripped.find("{", index)
        if start == -1:
            break
        try:
            obj, end = decoder.raw_decode(stripped, start)
        except json.JSONDecodeError:
            if stripped[start:].lstrip().startswith("{"):
                return None, "Invalid JSON."
            index = start + 1
            continue
        objects.append(obj)
        index = end
    if len(objects) == 0:
        return None, None
    if len(objects) > 1:
        return None, "Send one JSON object only."
    obj = objects[0]
    if (
        not isinstance(obj, dict)
        or set(obj.keys()) != {"tool", "arguments"}
        or not isinstance(obj.get("tool"), str)
        or not isinstance(obj.get("arguments"), dict)
    ):
        return None, "Send a JSON object with tool and arguments."
    return obj, None
