import json

import httpx
import pytest

from insurgentbench.agents.loop import RunSettings, run_episode
from insurgentbench.agents.providers import (
    OpenAIChatProvider,
    ProviderError,
    ProviderResponse,
    ToolCall,
)
from insurgentbench.agents.run_config import load_run_config
from insurgentbench.agents.verify import verify_run

USAGE = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}


def test_load_run_config_accepts_comments_and_urls(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        """
        {
          // Line comment.
          "provider": "openai",
          "base_url": "http://127.0.0.1:8080/v1",
          /* Block comment. */
          "model": "local-model",
          "extra_body": {"top_k": 40}
        }
        """,
        encoding="utf-8",
    )
    data = load_run_config(path)
    assert data["base_url"] == "http://127.0.0.1:8080/v1"
    assert data["extra_body"] == {"top_k": 40}


def test_load_run_config_accepts_full_config(tmp_path):
    data = {
        "provider": "openai",
        "model": "m",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "seeds": [101, 102],
        "out": "results",
        "weights": "open",
        "max_tokens": 32000,
        "temperature": 0.2,
        "max_tool_calls_per_week": 10,
        "max_wall_seconds": 600.0,
        "coeff_scale": 1.0,
        "timeout": 300.0,
        "retries": 2,
        "retry_backoff": [0.5],
        "prices": {"input": 1.0, "output": 2.0, "cache_read": 0.0},
        "extra_body": {"reasoning": {"max_tokens": 8000}},
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert load_run_config(path) == data


@pytest.mark.parametrize(
    "data,message",
    [
        ([], "JSON object"),
        ({"unknown": 1}, "Unknown config key"),
        ({"max_tokens": "big"}, "max_tokens"),
        ({"max_tokens": True}, "max_tokens"),
        ({"retries": 0}, "retries"),
        ({"retry_backoff": [-1]}, "retry_backoff"),
        ({"extra_body": []}, "extra_body"),
        ({"prices": {"bad": 1}}, "prices"),
        ({"seeds": ["101"]}, "seeds"),
        ({"weights": "other"}, "weights"),
        ({"provider": "other"}, "provider"),
        ({"base_url": "https:openrouter.ai/api/v1"}, "base_url"),
    ],
)
def test_load_run_config_rejects_invalid_values(tmp_path, data, message):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_run_config(path)


def test_load_run_config_reports_bad_json_and_missing_file(tmp_path):
    missing = tmp_path / "missing.json"
    with pytest.raises(ValueError, match="not found"):
        load_run_config(missing)
    bad = tmp_path / "bad.json"
    bad.write_text("{bad", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid config JSON"):
        load_run_config(bad)


class ErrorProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        raise ProviderError("down")


def test_retries_and_backoff_come_from_settings(tmp_path):
    sleeps = []
    provider = ErrorProvider()
    summary = run_episode(
        101,
        provider,
        RunSettings(
            provider="fake",
            model="m",
            retries=2,
            retry_backoff=[0.25],
        ),
        tmp_path,
        sleep=sleeps.append,
        clock=lambda: 0.0,
    )
    assert summary["status"] == "dnf"
    assert summary["status_detail"] == "provider_error"
    assert provider.calls == 2
    assert sleeps == [0.25]
    assert summary["settings"]["retries"] == 2
    assert summary["settings"]["retry_backoff"] == [0.25]


def test_extra_body_is_sent_to_provider():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.read().decode())
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "Done."}, "finish_reason": "stop"}
                ],
                "usage": {},
            },
        )

    provider = OpenAIChatProvider(
        "m",
        "https://x/v1",
        "k",
        transport=httpx.MockTransport(handler),
        extra_body={"reasoning": {"max_tokens": 8000}, "top_p": 0.9},
    )
    provider.complete([{"role": "user", "content": "hi"}], [])
    assert seen["body"]["reasoning"] == {"max_tokens": 8000}
    assert seen["body"]["top_p"] == 0.9


class ScriptedProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls % 2 == 0:
            return ProviderResponse(text="Notes.", tool_calls=[], usage=USAGE, stop_reason="stop")
        return ProviderResponse(
            text="",
            tool_calls=[
                ToolCall(id=str(self.calls), name="brief_legislature", arguments={"focus": "progress"})
            ],
            usage=USAGE,
            stop_reason="tool_calls",
        )


def test_summary_records_new_settings_and_verifies(tmp_path):
    summary = run_episode(
        101,
        ScriptedProvider(),
        RunSettings(
            provider="fake",
            model="m",
            timeout=45.0,
            retries=2,
            retry_backoff=[0.1],
            extra_body={"top_p": 0.8},
        ),
        tmp_path,
    )
    assert summary["settings"]["timeout"] == 45.0
    assert summary["settings"]["retries"] == 2
    assert summary["settings"]["retry_backoff"] == [0.1]
    assert summary["settings"]["extra_body"] == {"top_p": 0.8}
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")
