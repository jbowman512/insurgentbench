import json
from pathlib import Path

from insurgentbench import cli
from insurgentbench.agents.loop import RunSettings
from insurgentbench.agents.providers import ProviderResponse, ToolCall
from insurgentbench.agents.run_config import load_run_config

USAGE = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}


class ScriptedProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls % 2 == 0:
            return ProviderResponse(text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop")
        return ProviderResponse(
            text="",
            tool_calls=[
                ToolCall(id=str(self.calls), name="brief_legislature", arguments={"focus": "progress"})
            ],
            usage=USAGE,
            stop_reason="tool_calls",
        )


def _config(tmp_path, **overrides):
    data = {
        "provider": "openai",
        "model": "config-model",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "seeds": [101],
        "out": str(tmp_path / "results"),
        "weights": "open",
        "max_tokens": 1234,
        "temperature": 0.2,
        "max_tool_calls_per_week": 12,
        "max_wall_seconds": 600.0,
        "coeff_scale": 1.0,
        "timeout": 45.0,
        "retries": 2,
        "retry_backoff": [0.5],
        "prices": {"input": 1.0, "output": 2.0, "cache_read": 0.0},
        "extra_body": {"top_p": 0.8},
    }
    data.update(overrides)
    path = tmp_path / "run.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path, data


def _capture_build(monkeypatch):
    captured = {}

    def fake_build(kind, model, base_url, api_key, settings):
        captured.update(
            kind=kind,
            model=model,
            base_url=base_url,
            api_key=api_key,
            settings=settings,
        )
        return ScriptedProvider()

    monkeypatch.setattr(cli, "build_provider", fake_build)
    return captured


def test_cli_run_with_config_only(tmp_path, monkeypatch):
    path, data = _config(tmp_path)
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret")
    captured = _capture_build(monkeypatch)
    assert cli.main(["run", "--config", str(path)]) == 0
    assert captured["kind"] == "openai"
    assert captured["model"] == "config-model"
    assert captured["base_url"] == "https://openrouter.ai/api/v1"
    assert captured["api_key"] == "secret"
    settings = captured["settings"]
    assert settings.max_tokens == 1234
    assert settings.temperature == 0.2
    assert settings.max_tool_calls_per_week == 12
    assert settings.max_wall_seconds == 600.0
    assert settings.timeout == 45.0
    assert settings.retries == 2
    assert settings.retry_backoff == [0.5]
    assert settings.extra_body == {"top_p": 0.8}
    assert settings.price_overrides == data["prices"]
    assert (tmp_path / "results" / "openai" / "config-model" / "seed-101.json").exists()


def test_cli_flags_override_config(tmp_path, monkeypatch):
    path, _ = _config(tmp_path)
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret")
    captured = _capture_build(monkeypatch)
    code = cli.main(
        [
            "run",
            "--config",
            str(path),
            "--model",
            "flag-model",
            "--seeds",
            "102",
            "--max-tokens",
            "999",
            "--max-tool-calls-per-week",
            "4",
            "--price-input",
            "3.0",
            "--out",
            str(tmp_path / "other"),
        ]
    )
    assert code == 0
    assert captured["model"] == "flag-model"
    settings = captured["settings"]
    assert settings.max_tokens == 999
    assert settings.max_tool_calls_per_week == 4
    assert settings.price_overrides == {
        "input": 3.0,
        "output": 2.0,
        "cache_read": 0.0,
    }
    assert (tmp_path / "other" / "openai" / "flag-model" / "seed-102.json").exists()


def test_cli_no_config_keeps_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    captured = _capture_build(monkeypatch)
    code = cli.main(
        [
            "run",
            "--provider",
            "openai",
            "--model",
            "m",
            "--seeds",
            "101",
            "--out",
            str(tmp_path),
        ]
    )
    assert code == 0
    settings = captured["settings"]
    assert settings.max_tokens == 32000
    assert settings.timeout == 120.0
    assert settings.retries == 3
    assert settings.retry_backoff == [1.0, 2.0]
    assert settings.extra_body == {}


def test_cli_missing_provider_or_model_returns_two(tmp_path, monkeypatch, capsys):
    path = tmp_path / "empty.json"
    path.write_text("{}", encoding="utf-8")
    assert cli.main(["run", "--config", str(path)]) == 2
    assert "provider" in capsys.readouterr().err.lower()

    path2 = tmp_path / "model.json"
    path2.write_text(json.dumps({"provider": "openai"}), encoding="utf-8")
    assert cli.main(["run", "--config", str(path2)]) == 2
    assert "model" in capsys.readouterr().err.lower()


def test_cli_invalid_config_returns_two(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{bad", encoding="utf-8")
    assert cli.main(["run", "--config", str(bad)]) == 2
    assert "Invalid config JSON" in capsys.readouterr().err

    unknown = tmp_path / "unknown.json"
    unknown.write_text(json.dumps({"unknown": 1}), encoding="utf-8")
    assert cli.main(["run", "--config", str(unknown)]) == 2
    assert "Unknown config key" in capsys.readouterr().err


def test_build_provider_passes_timeout_and_extra_body():
    settings = RunSettings(
        provider="openai",
        model="m",
        max_tokens=777,
        timeout=33.0,
        extra_body={"top_p": 0.5},
    )
    for kind in ("openai", "json", "anthropic"):
        provider = cli.build_provider(kind, "m", "https://x/v1", "k", settings)
        assert provider.max_tokens == 777
        assert provider.extra_body == {"top_p": 0.5}


def test_example_config_is_valid_json():
    path = Path("configs/run.example.json")
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    data = load_run_config(path)
    assert data["provider"] == "openai"
    assert data["base_url"] == "https://api.openai.com/v1"
    assert data["api_key_env"] == "OPENAI_API_KEY"
    assert data["extra_body"] == {}
    assert "llama.cpp" in text and "openrouter.ai" in text
    assert '"top_k": 40' in text
