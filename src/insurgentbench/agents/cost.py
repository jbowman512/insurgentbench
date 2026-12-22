PRICES: dict[str, dict[str, float]] = {}


def compute_cost(model: str, usage: dict, prices: dict | None = None) -> float | None:
    rates = prices if prices is not None else PRICES.get(model)
    if rates is None:
        return None
    input_tokens = int(usage.get("input_tokens", 0) or 0)
    output_tokens = int(usage.get("output_tokens", 0) or 0)
    cache_read_tokens = int(usage.get("cache_read_tokens", 0) or 0)
    return (
        input_tokens * float(rates.get("input", 0.0))
        + output_tokens * float(rates.get("output", 0.0))
        + cache_read_tokens * float(rates.get("cache_read", 0.0))
    ) / 1_000_000
