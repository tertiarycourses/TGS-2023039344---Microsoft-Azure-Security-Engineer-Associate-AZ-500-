#!/usr/bin/env python3
"""Usage: python3 scripts/score_purple.py data/purple_run.jsonl
Scores the purple-team replay move by move: outcome, time to detect (TTD) and time to contain (TTC) from the move's
start, and the control that answered it. A move is a GAP when it was not blocked at the start: detected-only or partial.
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""
import json, sys
from datetime import datetime, timedelta, timezone

UTC = timezone.utc


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC) if s else None


def mmss(td):
    if td is None:
        return "-"
    s = int(td.total_seconds())
    return f"{s // 60}m{s % 60:02d}s"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    moves = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
    moves.sort(key=lambda m: m["start_utc"])
    print(f"{'MOVE':4} {'START UTC':9} {'OUTCOME':9} {'TTD':>7} {'TTC':>7}  NAME / CONTROL")
    counts = {}
    for m in moves:
        st = ts(m["start_utc"])
        d, c = ts(m["detected_utc"]), ts(m["contained_utc"])
        counts[m["outcome"]] = counts.get(m["outcome"], 0) + 1
        print(f"{m['move']:4} {st:%H:%M:%S}  {m['outcome'].upper():9} {mmss(d - st if d else None):>7} {mmss(c - st if c else None):>7}  {m['name']} (Lab {m['lab']})")
        print(f"{'':42}{m['technique']} | {m['control']}")
    gaps = [m for m in moves if m["outcome"] not in ("blocked",)]
    print("\nGAPS (not blocked at the start):")
    for m in gaps:
        st, d = ts(m["start_utc"]), ts(m["detected_utc"])
        print(f"  {m['move']} {m['name']}: {m['outcome'].upper()}, detected after {mmss(d - st if d else None)}")
    worst = max((m for m in gaps if m["outcome"] == "partial"), key=lambda m: ts(m["detected_utc"]) - ts(m["start_utc"]), default=None)
    w = f" | 1 PARTIAL ({worst['move']}, TTD {mmss(ts(worst['detected_utc']) - ts(worst['start_utc']))})" if worst else ""
    print(f"RESULT: {len(moves)} moves | {counts.get('blocked', 0)} BLOCKED | {counts.get('detected', 0)} DETECTED only{w} | "
          f"chain {'NOT fully broken: data may have left' if worst else 'broken at every move'}")


if __name__ == "__main__":
    main()
