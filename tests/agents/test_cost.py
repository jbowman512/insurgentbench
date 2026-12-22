from insurgentbench.agents.cost import compute_cost


def test_cost_per_million_tokens():
    usage = {"input_tokens": 1_000_000, "output_tokens": 500_000, "cache_read_tokens": 0}
    assert compute_cost("unknown-model", usage, {"input": 1.0, "output": 2.0, "cache_read": 0.0}) == 2.0
    assert compute_cost("unknown-model", usage) is None
