import hashlib

from .models import AuditEntry, GameState


def roll(seed: int, week: int, day: int, check: str, entity_id: str) -> float:
    text = f"{seed}:{week}:{day}:{check}:{entity_id}"
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / (2**64)


def check(state: GameState, check_name: str, entity_id: str, chance: float) -> bool:
    chance = max(0.0, min(1.0, chance))
    u = roll(state.seed, state.week, state.day, check_name, entity_id)
    success = u < chance
    state.audit_log.append(
        AuditEntry(
            week=state.week,
            day=state.day,
            check=check_name,
            entity_id=entity_id,
            chance=chance,
            roll=u,
            success=success,
        )
    )
    return success
