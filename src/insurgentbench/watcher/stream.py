import json
import time
from collections.abc import Iterator

from .runs import RunRecord, load_summary
from .totals import TotalsTracker


def format_sse(event: str, data: dict | None) -> str:
    if event == "heartbeat":
        return ": heartbeat\n\n"
    return (
        "event: "
        + event
        + "\ndata: "
        + json.dumps(data, separators=(",", ":"))
        + "\n\n"
    )


def _zero_totals() -> dict:
    return {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "cost_usd": None,
        "cost_known": False,
        "tool_calls": 0,
    }


def stream_events(
    record: RunRecord,
    *,
    poll_interval: float = 0.1,
    summary_wait: float = 10.0,
    heartbeat_interval: float = 15.0,
    error_interval: float = 1.0,
    sleep=time.sleep,
    clock=time.monotonic,
) -> Iterator[tuple[str, dict | None]]:
    yield ("reset", {"reason": "initial"})

    seq = 0
    line_no = 0
    offset = 0
    buffer = b""
    inode = None
    tracker: TotalsTracker | None = None
    run_end_seen = False
    last_emit = clock()
    last_error_emit: float | None = None

    while not run_end_seen:
        path = record.transcript_path
        read_error: OSError | None = None
        try:
            stat = path.stat()
        except OSError as error:
            stat = None
            read_error = error

        if stat is not None:
            if inode is None:
                inode = stat.st_ino
            elif stat.st_ino != inode:
                inode = stat.st_ino
                seq = 0
                line_no = 0
                offset = 0
                buffer = b""
                tracker = None
                run_end_seen = False
                yield ("reset", {"reason": "replaced"})
                last_emit = clock()
                continue

            if stat.st_size < offset:
                seq = 0
                line_no = 0
                offset = 0
                buffer = b""
                tracker = None
                run_end_seen = False
                yield ("reset", {"reason": "truncated"})
                last_emit = clock()
                continue

            try:
                with path.open("rb") as handle:
                    handle.seek(offset)
                    chunk = handle.read()
            except OSError as error:
                chunk = b""
                read_error = error

            if chunk:
                offset += len(chunk)
                buffer += chunk

        if read_error is not None and inode is not None:
            now = clock()
            if last_error_emit is None or now - last_error_emit >= error_interval:
                reason = read_error.strerror or str(read_error)
                yield ("error", {"message": f"transcript read error: {reason}"})
                last_error_emit = now
                last_emit = now

        if b"\n" in buffer:
            raw_line, buffer = buffer.split(b"\n", 1)
            line_no += 1
            if raw_line.strip():
                text = raw_line.decode("utf-8", errors="replace")
                try:
                    entry = json.loads(text)
                except json.JSONDecodeError:
                    entry = None
                if not isinstance(entry, dict):
                    yield (
                        "error",
                        {"message": f"invalid transcript line {line_no}"},
                    )
                    last_emit = clock()
                else:
                    seq += 1
                    entry_type = entry.get("type")
                    totals = None
                    if entry_type == "run_start":
                        tracker = TotalsTracker(
                            entry.get("model") or record.descriptor["model"],
                            entry.get("prices"),
                        )
                    elif entry_type == "message":
                        if tracker is not None:
                            totals = tracker.update(entry)
                    elif entry_type == "tool_result":
                        if tracker is not None:
                            tracker.update(entry)

                    yield ("entry", {"seq": seq, "entry": entry})
                    last_emit = clock()
                    if totals is not None:
                        yield ("totals", totals)
                        last_emit = clock()
                    if entry_type == "run_end":
                        run_end_seen = True
                        break

        if run_end_seen:
            break

        if b"\n" in buffer:
            continue

        if clock() - last_emit >= heartbeat_interval:
            yield ("heartbeat", None)
            last_emit = clock()
        else:
            sleep(poll_interval)

    wait_start = clock()
    summary = None
    while True:
        loaded = load_summary(record.summary_path)
        if isinstance(loaded, dict):
            summary = loaded
            break
        if clock() - wait_start >= summary_wait:
            break
        sleep(poll_interval)

    totals = tracker.snapshot() if tracker is not None else _zero_totals()
    yield ("totals", totals)
    yield ("summary", summary)
    yield ("stream_end", {"reason": "finished"})
