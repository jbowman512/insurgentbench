from insurgentbench.agents.cost import compute_cost


class TotalsTracker:
    def __init__(self, model: str, prices: dict | None):
        self.model = model
        self.prices = prices
        self.input_tokens = 0
        self.output_tokens = 0
        self.cache_read_tokens = 0
        self.tool_calls = 0

    def update(self, entry: dict) -> dict | None:
        entry_type = entry.get("type")
        if entry_type == "message":
            usage = entry.get("usage")
            if isinstance(usage, dict):
                self.input_tokens += int(usage.get("input_tokens", 0) or 0)
                self.output_tokens += int(usage.get("output_tokens", 0) or 0)
                self.cache_read_tokens += int(usage.get("cache_read_tokens", 0) or 0)
            return self.snapshot()
        if entry_type == "tool_result":
            self.tool_calls += 1
        return None

    def snapshot(self) -> dict:
        usage = {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_read_tokens": self.cache_read_tokens,
        }
        cost = compute_cost(self.model, usage, self.prices)
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cost_usd": cost,
            "cost_known": cost is not None,
            "tool_calls": self.tool_calls,
        }
