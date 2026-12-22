from pathlib import Path

TOOLS = (
    "deploy_patrol",
    "cordon_and_search",
    "night_raid",
    "target_leader",
    "air_strike",
    "assign_isr",
    "build_checkpoint",
    "harsh_interrogation",
    "tribal_engagement",
    "cerp_grant",
    "prt_project",
    "train_local_forces",
    "offer_amnesty",
    "information_operation",
    "press_embed",
    "brief_legislature",
    "request_surge",
    "court_donors",
    "pressure_neighbor",
    "invite_observers",
)


def test_docs_have_no_absolute_home_paths():
    files = [Path("README.md"), *Path("docs").glob("*.md"), Path("AGENTS.md")]
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert "/home/" not in text and "~/" not in text, path


def test_agents_md_exists_and_names_no_harness():
    path = Path("AGENTS.md")
    assert path.exists()
    text = path.read_text(encoding="utf-8").lower()
    for name in ("opencode", "claude code", "codex"):
        assert name not in text, name


def test_readme_mentions_key_items():
    text = Path("README.md").read_text(encoding="utf-8")
    for item in (
        "Apache-2.0",
        "insurgentbench run",
        "insurgentbench play",
        "insurgentbench verify",
        "20 tools",
    ):
        assert item in text, item


def test_inspirations_names_all_tools():
    text = Path("docs/inspirations.md").read_text(encoding="utf-8")
    for tool in TOOLS:
        assert tool in text, tool


def test_simulation_lists_tools_and_kpi():
    text = Path("docs/simulation.md").read_text(encoding="utf-8")
    for tool in TOOLS:
        assert tool in text, tool
    assert "insurgents_remaining" in text
