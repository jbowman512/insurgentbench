from insurgentbench.agents.prompts import prompt_hash, system_prompt, weekly_messages
from insurgentbench.engine.scenarios import make_initial_state


def test_weekly_messages_include_notebook_and_hide_truth():
    s = make_initial_state(101)
    s.notebook = "Remember the well in D4."
    s.report_history = ["Week 0 report."]
    s.districts["D1"].support = 0.123456
    msgs = weekly_messages(s)
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert "Remember the well in D4." in msgs[1]["content"]
    assert "Week 0 report." in msgs[1]["content"]
    assert "0.123456" not in msgs[0]["content"] + msgs[1]["content"]


def test_json_protocol_mentions_reply_rules():
    text = system_prompt("json")
    assert '"arguments"' in text and "no JSON object" in text
    assert prompt_hash() == prompt_hash() and len(prompt_hash()) == 64


def test_system_prompt_constraints():
    text = system_prompt()
    assert "30 tool calls" in text
    assert "12 weeks" in text
    assert "insurgents_remaining" not in text
    assert "benchmark" not in text.lower()
