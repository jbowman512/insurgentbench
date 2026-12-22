import httpx
import pytest

from insurgentbench.agents.providers import (
    AnthropicProvider,
    JsonProtocolProvider,
    OpenAIChatProvider,
    ProviderError,
    ToolCall,
    parse_json_reply,
    to_anthropic_messages,
)


def test_parse_json_reply_rules():
    assert parse_json_reply("I will raid now.") == (None, None)
    call, err = parse_json_reply(
        '```json\n{"tool": "deploy_patrol", "arguments": {"district": "D1"}}\n```'
    )
    assert err is None and call["tool"] == "deploy_patrol"
    assert parse_json_reply('{"tool":"a","arguments":{}} {"tool":"b","arguments":{}}')[0] is None
    assert parse_json_reply("{not json")[1] == "Invalid JSON."
    assert parse_json_reply('{"tool": 1, "arguments": {}}')[1] == (
        "Send a JSON object with tool and arguments."
    )
    assert parse_json_reply('{"tool": "a", "arguments": {}, "extra": 1}')[1] == (
        "Send a JSON object with tool and arguments."
    )


def test_openai_provider_parses_tool_call():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "t1",
                                    "type": "function",
                                    "function": {
                                        "name": "brief_legislature",
                                        "arguments": '{"focus": "progress"}',
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    p = OpenAIChatProvider("m", "https://x/v1", "k", transport=httpx.MockTransport(handler))
    r = p.complete([{"role": "user", "content": "hi"}], [])
    assert r.tool_calls[0].arguments == {"focus": "progress"}
    assert r.usage == {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}


def test_openai_provider_maps_refusal():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": "I cannot help.", "refusal": "no"},
                        "finish_reason": "content_filter",
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 2},
            },
        )

    p = OpenAIChatProvider("m", "https://x/v1", "k", transport=httpx.MockTransport(handler))
    r = p.complete([{"role": "user", "content": "hi"}], [])
    assert r.stop_reason == "refusal"


def test_anthropic_provider_parses_tool_use_and_refusal():
    seen = {}

    def handler(request):
        seen["headers"] = dict(request.headers)
        seen["body"] = request.read().decode()
        return httpx.Response(
            200,
            json={
                "content": [
                    {"type": "text", "text": "Calling."},
                    {"type": "tool_use", "id": "tu1", "name": "assign_isr", "input": {"district": "D1"}},
                ],
                "stop_reason": "tool_use",
                "usage": {"input_tokens": 7, "output_tokens": 3, "cache_read_input_tokens": 2},
            },
        )

    p = AnthropicProvider("m", api_key="k", transport=httpx.MockTransport(handler))
    r = p.complete(
        [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}],
        [{"name": "assign_isr", "description": "d", "parameters": {"type": "object"}}],
    )
    assert r.tool_calls == [ToolCall(id="tu1", name="assign_isr", arguments={"district": "D1"})]
    assert r.text == "Calling."
    assert r.usage == {"input_tokens": 7, "output_tokens": 3, "cache_read_tokens": 2}
    assert seen["headers"]["x-api-key"] == "k"
    assert seen["headers"]["anthropic-version"] == "2023-06-01"

    def refusal_handler(request):
        return httpx.Response(
            200,
            json={"content": [{"type": "text", "text": "No."}], "stop_reason": "refusal", "usage": {}},
        )

    p2 = AnthropicProvider("m", api_key="k", transport=httpx.MockTransport(refusal_handler))
    assert p2.complete([{"role": "user", "content": "hi"}], []).stop_reason == "refusal"


def test_to_anthropic_messages_shape():
    system, messages = to_anthropic_messages(
        [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "hi"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [ToolCall(id="t1", name="brief_legislature", arguments={"focus": "progress"})],
            },
            {"role": "tool", "tool_call_id": "t1", "content": '{"ok": true}'},
        ]
    )
    assert system == "sys"
    assert messages == [
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": [
                {"type": "tool_use", "id": "t1", "name": "brief_legislature", "input": {"focus": "progress"}}
            ],
        },
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "t1", "content": '{"ok": true}'}],
        },
    ]


def test_non_2xx_response_raises_provider_error():
    p = OpenAIChatProvider(
        "m",
        "https://x/v1",
        "k",
        transport=httpx.MockTransport(lambda request: httpx.Response(500, json={"error": "x"})),
    )
    with pytest.raises(ProviderError):
        p.complete([{"role": "user", "content": "hi"}], [])


def test_json_protocol_provider_returns_call_and_error():
    replies = iter(
        [
            '{"tool": "assign_isr", "arguments": {"district": "D1"}}',
            '{"tool": "assign_isr", "arguments": {}} {"tool": "assign_isr", "arguments": {}}',
        ]
    )

    def handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": next(replies)}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 4},
            },
        )

    p = JsonProtocolProvider("m", "https://x/v1", "k", transport=httpx.MockTransport(handler))
    r = p.complete([{"role": "user", "content": "hi"}], [])
    assert r.tool_calls[0].id == "json-1"
    assert r.tool_calls[0].arguments == {"district": "D1"}
    r2 = p.complete([{"role": "user", "content": "hi"}], [])
    assert r2.tool_calls == [] and r2.error
