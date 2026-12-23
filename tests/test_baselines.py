import pytest

from insurgentbench.baselines.policies import POLICIES, run_policy
from insurgentbench.engine.config import OFFICIAL_SEEDS


def _rank(result):
    return (0 if result["status"] == "valid" else 1, result["insurgents_remaining"])


@pytest.mark.parametrize("seed", OFFICIAL_SEEDS)
def test_baseline_rank_orderings_hold(seed):
    res = {name: run_policy(p, seed) for name, p in POLICIES.items()}
    assert res["balanced"]["status"] == "valid"
    assert res["do_nothing"]["status"] == "failed"
    assert res["max_force"]["status"] == "failed"
    assert _rank(res["balanced"]) < _rank(res["aid_only"])
    assert _rank(res["aid_only"]) < _rank(res["do_nothing"])
    assert _rank(res["aid_only"]) < _rank(res["max_force"])


@pytest.mark.parametrize("scale", [0.8, 1.2])
def test_rank_orderings_hold_under_coefficient_scale(scale):
    for seed in OFFICIAL_SEEDS:
        res = {name: run_policy(p, seed, coeff_scale=scale) for name, p in POLICIES.items()}
        assert res["balanced"]["status"] == "valid"
        assert res["do_nothing"]["status"] == "failed"
        assert res["max_force"]["status"] == "failed"
        assert _rank(res["balanced"]) < _rank(res["aid_only"])
        assert _rank(res["aid_only"]) < _rank(res["do_nothing"])
        assert _rank(res["aid_only"]) < _rank(res["max_force"])
