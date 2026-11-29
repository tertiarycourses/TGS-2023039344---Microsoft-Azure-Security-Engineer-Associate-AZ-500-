#!/usr/bin/env python3
"""Usage: python3 scripts/check_register.py <risk_register.csv>
Run from the lab folder. Checks a Tidewren (fictional) risk register against data/asset_inventory.csv and
data/scoring_rules.json: recomputes score = likelihood x impact and its band, checks the due date for that band,
checks that every owner is a named person, and checks that every internet-exposed or crown-jewel asset has a row.
Ends with RESULT: READY or RESULT: NOT READY."""
import csv, json, sys

NEED = ["risk_id", "asset_id", "risk", "likelihood", "impact", "score", "band", "owner", "control", "due_days"]


def band_for(score, bands):
    for b in sorted(bands, key=lambda b: -b["min"]):
        if score >= b["min"]:
            return b["band"]
    return "Low"


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/check_register.py <risk_register.csv>")
        sys.exit(2)
    if not __import__("os").path.exists(sys.argv[1]):
        print(f"RESULT: FILE NOT FOUND - {sys.argv[1]} (save your AI's output there first, then run this again)")
        sys.exit(1)
    rules = json.load(open("data/scoring_rules.json", encoding="utf-8"))
    inventory = list(csv.DictReader(open("data/asset_inventory.csv", newline="", encoding="utf-8")))
    people = {p.lower() for p in rules["people"]}
    with open(sys.argv[1], newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if any((v or "").strip() for v in r.values())]
    if not rows:
        print("RESULT: NOT READY (the register has no rows)")
        sys.exit(1)
    cols = {c.strip().lower(): c for c in rows[0].keys() if c}
    missing = [c for c in NEED if c not in cols]
    if missing:
        print("Missing columns: " + ", ".join(missing))
        print("RESULT: NOT READY (wrong columns: use " + ",".join(NEED) + ")")
        sys.exit(1)

    def get(r, k):
        return (r.get(cols[k]) or "").strip()

    score_err, due_err, owner_err, covered = [], [], [], set()
    for r in rows:
        rid = get(r, "risk_id")
        covered.add(get(r, "asset_id").upper())
        try:
            lk, im, sc, due = (int(get(r, k)) for k in ("likelihood", "impact", "score", "due_days"))
        except ValueError:
            score_err.append(f"{rid}: likelihood, impact, score and due_days must be whole numbers")
            continue
        want = lk * im
        wb = band_for(want, rules["bands"])
        if sc != want or get(r, "band").lower() != wb.lower():
            score_err.append(f"{rid}: {lk} x {im} = {want} ({wb}); the register says {sc} ({get(r, 'band')})")
        if due > rules["due_days_max"][wb]:
            due_err.append(f"{rid}: a {wb} risk due in {due} days; the rule is {rules['due_days_max'][wb]} days or fewer")
        if get(r, "owner").lower() not in people:
            owner_err.append(f"{rid}: owner '{get(r, 'owner')}' is not a named person on the people list")
    required = [a for a in inventory if a["internet_exposed"] == "yes" or a["crown_jewel"] == "yes"]
    gaps = [f"{a['asset_id']} {a['name']}" for a in required if a["asset_id"].upper() not in covered]

    print(f"Checked {len(rows)} risk rows against {len(inventory)} assets ({len(required)} must be covered).")
    for title, items in (("Scoring errors", score_err), ("Late due dates", due_err),
                         ("Invalid owners", owner_err), ("Required assets with no risk row", gaps)):
        print(f"\n{title}: {len(items)}")
        for i in items:
            print("  - " + i)
    print()
    if score_err or due_err or owner_err or gaps:
        print(f"RESULT: NOT READY - {len(score_err)} scoring errors, {len(due_err)} late due dates, "
              f"{len(owner_err)} invalid owners, {len(gaps)} required assets missing")
        sys.exit(1)
    print(f"RESULT: READY - {len(rows)} risks, every score, due date, owner and required asset checked")


if __name__ == "__main__":
    main()
