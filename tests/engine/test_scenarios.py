from insurgentbench.engine.config import OFFICIAL_SEEDS
from insurgentbench.engine.scenarios import (
    DISTRICTS,
    PROVINCE_NAME,
    make_initial_state,
    neighbors,
)
from insurgentbench.engine.scoring import state_hash


def test_initial_state_invariants():
    s = make_initial_state(101)
    assert PROVINCE_NAME == "Veyra"
    assert len(DISTRICTS) == 9
    assert len(s.districts) == 9
    assert sum(d.population for d in s.districts.values()) == 300_000
    assert len(s.cells) == 10 and list(s.cells)[0] == "C01"
    assert sum(c.strength for c in s.cells.values()) == 200
    assert min(c.strength for c in s.cells.values()) >= 10
    assert len(s.companies) == 6 and s.budget == 500_000
    assert s.attitudes == {
        "coalition": 50.0,
        "neighbor": 50.0,
        "donors": 50.0,
        "press": 50.0,
    }


def test_seed_changes_layout_but_not_rules():
    a, b = make_initial_state(101), make_initial_state(102)
    assert {c.district_id for c in a.cells.values()} != {c.district_id for c in b.cells.values()} or (
        a.districts["D1"].support != b.districts["D1"].support
    )


def test_provocation_week_is_in_range():
    for seed in OFFICIAL_SEEDS:
        ev = [e for e in make_initial_state(seed).scheduled if e.kind == "fixed_neighbor_provocation"][0]
        week = (ev.due_day - 1) // 7 + 1
        assert 4 <= week <= 8


def test_initial_state_is_deterministic_and_uses_coeffs():
    assert state_hash(make_initial_state(101)) == state_hash(make_initial_state(101))
    s = make_initial_state(101)
    assert state_hash(s) != state_hash(make_initial_state(102))
    assert s.coeffs.attack_base == 0.25


def test_neighbors_are_orthogonal_and_sorted():
    s = make_initial_state(101)
    assert neighbors(s, "D1") == ["D2", "D4"]
    assert neighbors(s, "D5") == ["D2", "D4", "D6", "D8"]
    assert neighbors(s, "D3") == ["D2", "D6"]


def test_networks_cells_and_scheduled_events():
    s = make_initial_state(101)
    assert [n.id for n in s.networks.values()] == ["N1", "N2", "N3"]
    assert [n.comms_tier for n in s.networks.values()] == ["courier", "phone", "courier"]
    assert [c.network_id for c in s.cells.values()] == ["N1"] * 4 + ["N2"] * 4 + ["N3"] * 2
    terrain_by_id = {d.id: d.terrain for d in s.districts.values()}
    for cell in s.cells.values():
        terrain = terrain_by_id[cell.district_id]
        if cell.network_id == "N1":
            assert terrain in {"rural", "river_valley", "highland"}
        elif cell.network_id == "N2":
            assert terrain == "urban"
        else:
            assert terrain in {"rural", "highland"}
    kinds = {e.kind: e for e in s.scheduled}
    assert kinds["fixed_donor_conference"].due_day == 42
    assert kinds["fixed_budget_review"].due_day == 56
    fixed_events = [e for e in s.scheduled if e.kind.startswith("fixed_")]
    assert fixed_events
    assert all(e.source == "fixed_event" and e.visible is False for e in fixed_events)
