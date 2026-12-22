from insurgentbench.engine import insurgent
from insurgentbench.engine.insurgent import (
    resolve_attack,
    resolve_attacks_due,
    run_comms_checks,
)
from insurgentbench.engine.models import PlannedAttack, Project
from insurgentbench.engine.scenarios import make_initial_state


def test_mass_casualty_attack_hurts_standing_and_civilians(monkeypatch):
    s = make_initial_state(101)
    c = s.cells["C01"]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    atk = PlannedAttack(
        day=s.day,
        cell_id=c.id,
        network_id=c.network_id,
        district_id=c.district_id,
        attack_type="mass_casualty",
        target_kind="civilians",
    )
    resolve_attack(s, atk)
    assert s.stats.civilian_deaths >= 15 and s.standing < 50
    assert s.networks[c.network_id].used_mass_casualty is True


def test_failed_attack_exposes_cell(monkeypatch):
    s = make_initial_state(101)
    c = s.cells["C01"]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    before = c.strength
    atk = PlannedAttack(
        day=s.day,
        cell_id=c.id,
        network_id=c.network_id,
        district_id=c.district_id,
        attack_type="hit_and_run",
        target_kind="patrol",
    )
    resolve_attack(s, atk)
    assert c.strength < before and c.mode == "dark"
    assert s.districts[c.district_id].incident_week == -1


def test_comms_detection_exposes_leader(monkeypatch):
    s = make_initial_state(101)
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    run_comms_checks(s, 1)
    assert s.networks["N2"].leader_exposed_until_day == 8


def test_successful_project_attack_destroys_project(monkeypatch):
    s = make_initial_state(101)
    c = s.cells["C01"]
    s.projects.append(
        Project(
            id="P1",
            district_id=c.district_id,
            kind="school",
            source="prt",
            started_day=1,
            completes_day=21,
            cost=50_000,
        )
    )
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    atk = PlannedAttack(
        day=s.day,
        cell_id=c.id,
        network_id=c.network_id,
        district_id=c.district_id,
        attack_type="project_attack",
        target_kind="project",
        project_id="P1",
    )
    resolve_attack(s, atk)
    assert s.projects[0].status == "destroyed"
    assert any(c.district_id in entry.text for entry in s.echo_log)


def test_failed_attack_writes_echo_line(monkeypatch):
    s = make_initial_state(101)
    c = s.cells["C01"]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    atk = PlannedAttack(
        day=s.day,
        cell_id=c.id,
        network_id=c.network_id,
        district_id=c.district_id,
        attack_type="roadside_bomb",
        target_kind="patrol_route",
    )
    resolve_attack(s, atk)
    assert [e.text for e in s.echo_log] == [
        f"Attack in {c.district_id}: roadside bomb failed; cell lost fighters and intel rose."
    ]


def test_resolve_attacks_due_removes_attack_and_clears_retaliation(monkeypatch):
    s = make_initial_state(101)
    c = s.cells["C01"]
    network = s.networks[c.network_id]
    network.pending_retaliation_day = s.day
    atk = PlannedAttack(
        day=s.day,
        cell_id=c.id,
        network_id=c.network_id,
        district_id=c.district_id,
        attack_type="hit_and_run",
        target_kind="patrol",
        is_counterattack=True,
    )
    s.planned_attacks.append(atk)
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    resolve_attacks_due(s, s.day)
    assert s.planned_attacks == []
    assert network.pending_retaliation_day is None
    assert s.stats.attacks_total == 1
