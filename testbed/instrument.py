import json
import time
from pathlib import Path


EVENT_DIR = Path(__file__).resolve().parent / "data" / "events"


def event_path(trial_id, event_dir=EVENT_DIR):
    return Path(event_dir) / f"{trial_id}.jsonl"


class TrialLogger:
    def __init__(self, trial_id, event_dir=EVENT_DIR, monotonic_clock=None, wall_clock=None):
        self.trial_id = trial_id
        self.event_dir = Path(event_dir)
        self.monotonic_clock = monotonic_clock or time.monotonic
        self.wall_clock = wall_clock or time.time
        self.started_at_mono = self.monotonic_clock()

    def log(self, event, payload=None, route=None, step_index=None, kind=None):
        self.event_dir.mkdir(parents=True, exist_ok=True)
        row = {
            "t_mono": round(self.monotonic_clock() - self.started_at_mono, 6),
            "t_wall": self.wall_clock(),
            "trial_id": self.trial_id,
            "event": event,
            "route": route,
            "step_index": step_index,
            "kind": kind,
            "payload": payload or {},
        }
        with event_path(self.trial_id, self.event_dir).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
        return row


def read_events(trial_id, event_dir=EVENT_DIR):
    path = event_path(trial_id, event_dir)
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]
