import json

from insurgentbench import cli
from insurgentbench.agents.loop import RunSettings, run_episode
from insurgentbench.agents.providers import ProviderResponse, ToolCall
from insurgentbench.cli import main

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
                ToolCall(
                    id=str(self.calls),
                    name="brief_legislature",
                    arguments={"focus": "progress"},
                )
            ],
            usage=USAGE,
            stop_reason="tool_calls",
        )


def test_cli_baseline_writes_summary(tmp_path):
    code = main(["baseline", "--out", str(tmp_path), "--seeds", "101"])
    assert code == 0 and (tmp_path / "summary.json").exists()
    data = json.loads((tmp_path / "summary.json").read_text())
    assert data["seeds"] == [101] and data["scale"] == 1.0
    assert set(data["results"]) == {"do_nothing", "max_force", "aid_only", "balanced"}
    assert all(len(rows) == 1 for rows in data["results"].values())


def test_cli_run_with_monkeypatched_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(cli, "build_provider", lambda *a, **k: ScriptedProvider())
    code = main(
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
    assert (tmp_path / "openai" / "m" / "seed-101.json").exists()
    assert (tmp_path / "openai" / "m" / "seed-101.jsonl").exists()


def test_cli_run_without_api_key_returns_one(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    code = main(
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
    assert code == 1


def test_cli_verify_returns_one_on_tampered_file(tmp_path, capsys):
    run_episode(101, ScriptedProvider(), RunSettings(provider="fake", model="m"), tmp_path)
    path = tmp_path / "seed-101.json"
    data = json.loads(path.read_text())
    data["insurgents_remaining"] += 1
    path.write_text(json.dumps(data))
    code = main(["verify", str(path)])
    assert code == 1
    assert "FAIL" in capsys.readouterr().out
