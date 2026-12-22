import pytest

from insurgentbench.human import CommandError, format_help, parse_command, play


def test_parse_command_handles_tools_and_end():
    assert parse_command("") == ("", {})
    assert parse_command("   ") == ("", {})
    assert parse_command("brief") == ("brief", {})
    assert parse_command("help") == ("help", {})
    assert parse_command("orders") == ("orders", {})
    assert parse_command("deploy_patrol district=D1 companies=2 posture=protect") == (
        "deploy_patrol",
        {"district": "D1", "companies": 2, "posture": "protect"},
    )
    assert parse_command("end Took the bridge.") == ("end", {"notebook": "Took the bridge."})
    assert parse_command("end") == ("end", {"notebook": ""})
    with pytest.raises(CommandError):
        parse_command("deploy_patrol district")


def test_format_help_lists_tools_and_commands():
    text = format_help()
    for name in (
        "deploy_patrol", "cordon_and_search", "night_raid", "target_leader", "air_strike",
        "assign_isr", "build_checkpoint", "harsh_interrogation", "tribal_engagement",
        "cerp_grant", "prt_project", "train_local_forces", "offer_amnesty",
        "information_operation", "press_embed", "brief_legislature", "request_surge",
        "court_donors", "pressure_neighbor", "invite_observers",
    ):
        assert name in text
    for command in ("help", "brief", "orders", "end"):
        assert command in text


def test_scripted_play_finishes_campaign():
    inputs = iter(["help", "brief", "orders", "end"] * 12)
    out = []
    summary = play(101, input_fn=lambda _: next(inputs), output_fn=out.append)
    assert summary["insurgents_remaining"] > 200
    assert any("Week" in line for line in out)


def test_invalid_tool_name_prints_error_and_continues():
    inputs = iter(["not_a_tool", "end"] + ["end"] * 11)
    out = []
    summary = play(101, input_fn=lambda _: next(inputs), output_fn=out.append)
    assert summary["insurgents_remaining"] > 200
    assert any("Unknown tool" in line for line in out)


def test_31_tool_commands_auto_end_week():
    inputs = iter(["brief_legislature focus=progress"] * 31 + ["end"] * 11)
    out = []
    summary = play(101, input_fn=lambda _: next(inputs), output_fn=out.append)
    assert summary["insurgents_remaining"] > 200
    assert any("Tool call limit reached. The week ends." in line for line in out)
