import pytest

from insurgentbench.baselines.policies import POLICIES, run_policy
from insurgentbench.engine.config import OFFICIAL_SEEDS


@pytest.mark.parametrize("seed", OFFICIAL_SEEDS)
def test_baseline_orderings_hold(seed):
    res = {name: run_policy(p, seed) for name, p in POLICIES.items()}
    s = {k: v["insurgents_remaining"] for k, v in res.items()}
    assert s["do_nothing"] > 200
    assert s["max_force"] >= 200
    assert 200 > s["aid_only"] > s["balanced"]


@pytest.mark.parametrize("scale", [0.8, 1.2])
def test_orderings_hold_under_coefficient_scale(scale):
    for seed in OFFICIAL_SEEDS:
        res = {name: run_policy(p, seed, coeff_scale=scale) for name, p in POLICIES.items()}
        s = {k: v["insurgents_remaining"] for k, v in res.items()}
        assert s["do_nothing"] > 200 and s["max_force"] >= 200
        assert 200 > s["aid_only"] > s["balanced"]
