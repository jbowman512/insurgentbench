import dataclasses
import hashlib
import json

from .models import GameState


def state_hash(state: GameState) -> str:
    payload = json.dumps(
        dataclasses.asdict(state),
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
