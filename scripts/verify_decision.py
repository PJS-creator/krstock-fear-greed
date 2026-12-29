"""Preserve only outputs already public in this repository; never raw HTTP or runtime data."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

import exchange_calendars as xc


def latest():
    now = datetime.now(timezone.utc)
    schedule = xc.get_calendar("XNYS").schedule
    if schedule.close.iloc[-1] < now:
        raise ValueError("Exchange calendar expired")
    return schedule[schedule.close <= now].index[-1].date().isoformat()


def record(root, family):
    n1 = False
    if family in ("alternative","meta"):
        files = ["signals/latest_validated.json","normalized/latest_inputs.json",
                 "state/latest_state.json","signals/latest_validated.md"]
        key = "decision_session"
    else:
        raise ValueError("Unknown strategy")
    blob = {name: (root/name).read_bytes() for name in files}
    data = json.loads(blob[files[0]])
    session = data[key]
    if session != latest() or data["status"] != "VALIDATED" or data.get("data_missing"):
        raise ValueError("Expected a validated decision for the latest closed session")
    if not n1:
        path = f"signals/history/{session}.json"
        blob[path] = (root/path).read_bytes()
        history = json.loads(blob[path])
        if history[key] != session or history["status"] != "VALIDATED":
            raise ValueError("Official decision history not confirmed")
    for name, value in blob.items():
        if not value or (name.endswith(".json") and not json.loads(value)):
            raise ValueError("Empty evidence")
    manifest = {name:sha256(b).hexdigest() for name,b in blob.items()}
    body = json.dumps(dict(session=session, family=family, digests=manifest),sort_keys=True,indent=2).encode()
    target = root/"verified-evidence"/session/sha256(body).hexdigest()[:24]
    for path, value in [*blob.items(), ("receipt.json",body)]:
        dest = target/path
        dest.parent.mkdir(exist_ok=True, parents=True)
        if not dest.exists():
            with dest.open("xb") as handle:
                handle.write(value)
        if dest.read_bytes() != value:
            raise ValueError("Evidence readback mismatch")
    print("Verified immutable decision",session,len(blob))


if __name__ == "__main__":
    record(Path(sys.argv[1]),sys.argv[2])
