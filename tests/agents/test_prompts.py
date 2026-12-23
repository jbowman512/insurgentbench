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
    assert '"description":' in text
    assert "Weekly cap: one active deal per district." in text
    assert "Weekly cap: no active observers or queued invite." in text
    assert prompt_hash() == prompt_hash() and len(prompt_hash()) == 64


def test_json_protocol_reply_rule_omits_description():
    text = system_prompt("json")
    reply_rule = (
        'A tool call is one JSON object with the keys "tool" and "arguments".'
    )
    assert reply_rule in text
    assert 'keys "tool", "description", and "arguments"' not in text
    tool_list = text.split("Tool list as JSON objects:\n", 1)[1]
    assert '"description":' in tool_list


def test_system_prompt_constraints():
    text = system_prompt()
    assert "30 action points" in text
    assert "12 weeks" in text
    assert "insurgents_remaining" not in text
    assert "benchmark" not in text.lower()


def test_prompt_action_points_failure_rules_and_caps():
    text = system_prompt()
    assert "30 action points" in text
    assert "expire" in text and "final KPI" in text
    assert "Failure conditions" in text
    assert "5 cumulative friendly deaths" in text
    assert "Civilian deaths reach 25" in text
    assert "200 or more fighters remain" in text
    assert "Point cost:" in text and "Weekly cap:" in text
    assert "Weekly cap: one active deal per district." in text
    assert "Weekly cap: no active observers or queued invite." in text
    assert "insurgents_remaining" not in text and "benchmark" not in text.lower()
    assert prompt_hash() != "fb8543d02f3ea710d760261d48afe11279008a49d17a8288dfa6db8812b792c3"
