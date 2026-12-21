import pytest

from insurgentbench.engine.config import Coeffs
from insurgentbench.engine.models import GameState
from insurgentbench.engine.scoring import state_hash


def test_state_hash_is_stable_and_sensitive():
    a, b = GameState(seed=1), GameState(seed=1)
    assert state_hash(a) == state_hash(b)
    b.budget -= 1
    assert state_hash(a) != state_hash(b)


def test_coeffs_scale():
    c = Coeffs()
    assert c.scaled(0.8).attack_base == pytest.approx(c.attack_base * 0.8)
