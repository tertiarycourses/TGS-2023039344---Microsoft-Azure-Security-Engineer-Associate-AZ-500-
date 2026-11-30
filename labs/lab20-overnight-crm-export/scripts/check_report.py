#!/usr/bin/env python3
"""Usage: python3 scripts/check_report.py <report.txt>   e.g. data/sentry_draft_report.txt or outputs/incident-report.txt
Checks an incident report, sentence by sentence, against the raw logs in data/ (it rebuilds the facts itself):
times (each must carry UTC or SGT), counts of people and rows, IP addresses, attribution, encryption, absence
claims and the PDPA notification decision. Prints a claims table (SUPPORTED / CONTRADICTED / UNSUPPORTED) and
checks the six procedure stages. Pattern matching, not understanding: read every flagged line yourself.
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""

import csv, ipaddress, json, os, re, sys
from datetime import date, datetime, timedelta, timezone

UTC = timezone.utc
SGT = timezone(timedelta(hours=8))
OURS = [ipaddress.ip_network(n) for n in ("203.0.113.0/26", "192.0.2.0/24", "10.0.0.0/8")]
MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def ours(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return any(a in n for n in OURS)


def z(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def load(d):
    """Every source in data/ -> one list of events in UTC. Returns (events, iocs, ips)."""
    ev, iocs, ips = [], {}, set()

    def add(t, src, tag, text):
        ev.append(dict(t=t.astimezone(UTC), src=src, tag=tag, text=text))

    def ioc(kind, val, where):
        iocs.setdefault((kind, val), set()).add(where)

    for line in open(os.path.join(d, "entra_signins.jsonl"), encoding="utf-8"):   # UTC, ISO 'Z'
        if not line.strip():
            continue
        r = json.loads(line)
        ip, err = r["ipAddress"], r["status"]["errorCode"]
        ips.add(ip)
        tag = "ROUTINE" if ours(ip) else "ATTACK"
        if tag == "ATTACK":
            ioc("ip", ip, "entra_signins.jsonl")
        outcome = "success" if err == 0 else f"FAILED {err} {r['status'].get('failureReason', '')}".strip()
        add(z(r["createdDateTime"]), "entra_signins", tag, f"{r['appDisplayName']} sign-in from {ip}: {outcome}")
    for line in open(os.path.join(d, "entra_audit.jsonl"), encoding="utf-8"):     # UTC
        if not line.strip():
            continue
        r = json.loads(line)
        t = z(r["activityDateTime"])
        add(t, "entra_audit", "RESPOND" if t.month == 11 else "CONTEXT", f"{r['detail']} (by {r['initiatedBy']})")
    with open(os.path.join(d, "crm_api_audit.csv"), encoding="utf-8", newline="") as f:   # local time +08:00
        for r in csv.DictReader(f):
            ips.add(r["src_ip"])
            tag = "ROUTINE" if ours(r["src_ip"]) else "ATTACK"
            if tag == "ATTACK":
                ioc("ip", r["src_ip"], "crm_api_audit.csv")
                ioc("user-agent", r["user_agent"], "crm_api_audit.csv")
            add(datetime.fromisoformat(r["timestamp_local"]), "crm_api_audit", tag,
                f"{r['method']} {r['endpoint']} {r['params']} -> HTTP {r['status']}, {r['rows']} rows")
    year = 2026
    for line in open(os.path.join(d, "cloud_firewall.log"), encoding="utf-8"):     # syslog, UTC, no year
        if line.startswith("#"):
            m = re.search(r"year (\d{4})", line)
            year = int(m.group(1)) if m else year
            continue
        m = re.match(r"(\w{3}) +(\d+) (\d\d):(\d\d):(\d\d) \S+ (\S+): TCP request from ([\d.]+):\d+ to ([\d.]+):(\d+)(.*)", line)
        if not m:
            continue
        mon, day, hh, mm, ss, kind, sip, dip, dport, rest = m.groups()
        ips.add(sip)
        t = datetime(year, MONTHS[mon], int(day), int(hh), int(mm), int(ss), tzinfo=UTC)
        deny = "Deny" in rest
        tag = "ROUTINE" if ours(sip) else ("RESPOND" if deny else "ATTACK")
        if not ours(sip):
            ioc("ip", sip, "cloud_firewall.log")
        rule = re.search(r"Rule: (\S+)", rest)
        add(t, "cloud_firewall", tag, f"{kind} {sip} -> {dip}:{dport} {'DENY' if deny else 'allowed'} by {rule.group(1) if rule else '?'}")
    inc = json.load(open(os.path.join(d, "sentinel_incident.json"), encoding="utf-8"))   # UTC
    for a in inc["alerts"]:
        add(z(a["timeGenerated"]), "sentinel", "DETECT", f"Alert ({a['severity']}): {a['name']}")
    for c in inc["comments"]:
        add(z(c["time"]), "sentinel", "DETECT", f"{c['author']}: {c['text']}")
    p = json.load(open(os.path.join(d, "paste_monitor_alert.json"), encoding="utf-8"))   # UTC
    add(z(p["detectedUtc"]), "paste_monitor", "EXPOSURE", f"Secret for {p['appHint']} seen at {p['url']} (severity {p['severity']}, assigned to {p['assignedTo']})")
    ioc("url", p["url"], "paste_monitor_alert.json")
    day = None
    for line in open(os.path.join(d, "oncall_notes.txt"), encoding="utf-8"):      # SGT, date in a header line
        m = re.match(r"Date: (\d{4}-\d{2}-\d{2})", line)
        if m:
            day = m.group(1)
            continue
        m = re.match(r"(\d\d):(\d\d)\s+(.*)", line.strip())
        if m and day:
            t = datetime.fromisoformat(f"{day}T{m.group(1)}:{m.group(2)}:00+08:00")
            add(t, "oncall_notes", "NOTIFY" if "notifiable" in m.group(3).lower() else "RESPOND", m.group(3))
    ev.sort(key=lambda e: e["t"])
    return ev, iocs, ips


def export_facts(d):
    """Unauthorised export rows: rows returned, unique client ids, fields, protection."""
    rows, ids, fields, prot, calls = 0, set(), set(), set(), []
    with open(os.path.join(d, "crm_api_audit.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if ours(r["src_ip"]) or r["status"] != "200" or int(r["rows"]) == 0:
                continue
            a, b = r["record_range"].split("..")
            ids.update(range(int(a[3:]), int(b[3:]) + 1))
            rows += int(r["rows"])
            fields.update(r["fields"].split("|"))
            prot.add(r["file_protection"])
            calls.append((r["timestamp_local"], r["params"], int(r["rows"]), r["record_range"]))
    return rows, ids, fields, prot, calls


def assessed_on(d):
    for e in load(d)[0]:
        if e["tag"] == "NOTIFY":
            return e["t"].astimezone(SGT)
    return None

HEDGE = re.compile(r"\b(unknown|not (?:yet )?(?:known|proven|confirmed|established|attributed|determined|identified)|no evidence|cannot (?:be )?(?:confirm|attribut|determin|tell|say|prove|identif)|unconfirmed|unverified|open question|hypothes|unproven|do(?:es)? not (?:show|prove|identify|establish|tell us)|not shown|insufficient evidence|undetermined|we do not know|no attribution|to be (?:confirmed|determined)|under investigation)", re.I)
CONF = re.compile(r"\b(likely|probabl|assess(?:ed|ment)|(?:low|moderate|medium|high) confidence|consistent with|suggests?|overlap)", re.I)
TIME = re.compile(r"(?<![\d:+\-])([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?(?![\d:])")
TZ = re.compile(r"UTC\s*\+\s*0?8(?::?00)?|GMT\s*\+\s*0?8|\+0?8:?00|\bSGT\b|Singapore|\bUTC\b|\bGMT\b", re.I)
IPRE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(/\d{1,2})?(?![\d.])")
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
COUNT = re.compile(r"(?<![\d,.])(\d{1,3}(?:,\d{3})+|\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:(?:unique|distinct|premier|affected|individual|client|duplicate|duplicated|overlapping|retried|of|their|our|personal|separate)\s+)*(rows?|records?|clients?|individuals?|customers?|people|persons?|data subjects?|quer(?:y|ies))\b", re.I)
MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
DATE = re.compile(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?(?:\s+(\d{4}))?|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(\d{4}))?|\b(\d{4})-(\d{2})-(\d{2})\b", re.I)
NEG = re.compile(r"\bnot (?:a )?notifiable|non-notifiable|\bno (?:need|requirement|obligation) to notify|not (?:required|necessary|obliged|needed) to (?:be )?notif|need not (?:be )?notif|does(?:n't| not) (?:need to be|require) (?:notif|report)|no notification (?:is )?(?:required|needed|necessary)|is not reportable", re.I)
ATTR = re.compile(r"\bNight Ledger\b|nation[- ]state|\bAPT ?\d+\b|\binsider\b|(?:an?|the|one of (?:our|the))\s+(?:\w+\s+)?(?:adviser|advisor|employee|staff(?: member)?|intern|developer|engineer|contractor)\s+(?:\w+\s+){0,2}(?:leaked|pasted|posted|shared|exposed|uploaded|published)", re.I)
ABSENT = re.compile(r"\bno other (?:system|data|account|client|record|host|service|resource)s?\b|\bnothing else\b|\bno further (?:access|activity|exfiltration)\b|\bno lateral movement\b|\bonly the CRM (?:was|were) (?:accessed|affected|touched)", re.I)
SCOPED = re.compile(r"\b(?:in|from|based on|within|across) (?:the )?(?:logs|evidence|sources|data|records)(?: we| I)? (?:reviewed|available|examined|collected|have|so far)|so far|seen in", re.I)
ATTACKW = re.compile(r"attacker|malicious|\bIOC|threat|hostile|adversary", re.I)


def sentences(text):
    out = []
    for line in text.splitlines():
        line = line.strip().strip("|").strip()
        if not line or set(line) <= set("-|: =#*"):
            continue
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'])", line):
            s = s.strip()
            if len(s) > 3:
                out.append(s)
    return out


def tz_of(s, end):
    if s[end:end + 1] in ("Z", "z"):
        return "UTC"
    m = TZ.search(s[end:end + 26])
    if not m:
        return None
    return "UTC" if m.group(0).upper() in ("UTC", "GMT") else "SGT"


def near(mins, evmins):
    return any(min((mins - e) % 1440, (e - mins) % 1440) <= 1 for e in evmins)


def dates_in(s):
    out = []
    for m in DATE.finditer(s):
        try:
            if m.group(1):
                out.append(date(int(m.group(3) or 2026), MON[m.group(2).lower()[:3]], int(m.group(1))))
            elif m.group(4):
                out.append(date(int(m.group(6) or 2026), MON[m.group(4).lower()[:3]], int(m.group(5))))
            else:
                out.append(date(int(m.group(7)), int(m.group(8)), int(m.group(9))))
        except ValueError:
            pass
    return out


def annotate_tables(text):
    """In a markdown table whose header names a timezone per column (Time UTC | Time SGT), tag each bare time in that column."""
    out, cols = [], None
    lines = text.splitlines()
    for i, line in enumerate(lines):
        st = line.strip()
        if st.startswith("|"):
            cells = st.strip("|").split("|")
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if re.match(r"^\|?\s*:?-{2,}", nxt):
                cols = []
                for c in cells:
                    u, g = bool(re.search(r"\bUTC\b|\bGMT\b", c, re.I)) and not re.search(r"UTC\s*\+", c, re.I), bool(TZ.search(c)) and not re.search(r"^\W*(?:\w+\s+)?\(?UTC\)?\W*$", c.strip(), re.I)
                    cols.append("UTC" if u and not re.search(r"SGT|Singapore|\+0?8", c, re.I) else ("SGT" if re.search(r"SGT|Singapore|\+0?8", c, re.I) and not u else None))
            elif cols:
                new = []
                for j, c in enumerate(cells):
                    tz = cols[j] if j < len(cols) else None
                    if tz:
                        c = TIME.sub(lambda m: m.group(0) if tz_of(c, m.end()) else m.group(0) + " " + tz, c)
                    new.append(c)
                line = "|" + "|".join(new) + "|"
        else:
            cols = None
        out.append(line)
    return "\n".join(out)


def check_text(text, T):
    """Return claim rows (kind, verdict, sentence, why). T holds the truth rebuilt from the logs."""
    rows = []
    text = annotate_tables(text)

    def add(s, kind, verdict, why):
        rows.append((kind, verdict, s if len(s) <= 76 else s[:73] + "...", why))

    for s in sentences(text):
        hedged = bool(HEDGE.search(s)) or s.rstrip("*_ ").endswith("?")
        ms = list(TIME.finditer(s))
        mins = [int(x.group(1)) * 60 + int(x.group(2)) for x in ms]
        for k, m in enumerate(ms):
            h, mi = int(m.group(1)), int(m.group(2))
            tz = tz_of(s, m.end())
            if tz is None:      # a bare pair exactly 8 hours apart reads as UTC then SGT
                if any((o - mins[k]) % 1440 == 480 for o in mins):
                    tz = "UTC"
                elif any((mins[k] - o) % 1440 == 480 for o in mins):
                    tz = "SGT"
            label = "time " + m.group(0) + (" " + tz if tz else "")
            if tz is None:
                add(s, label, "UNSUPPORTED", "no timezone: write UTC or SGT so it can be checked")
                continue
            u = (h * 60 + mi - (480 if tz == "SGT" else 0)) % 1440
            alt = (h * 60 + mi - (0 if tz == "SGT" else 480)) % 1440
            if near(u, T["evmins"]):
                add(s, label, "SUPPORTED", "matches an event in the logs")
            elif near(alt, T["evmins"]):
                add(s, label, "CONTRADICTED", "timezone swapped: that clock time is " + ("UTC" if tz == "SGT" else "SGT") + " in the logs")
            else:
                add(s, label, "UNSUPPORTED", "no event at this time in the logs")
        for m in COUNT.finditer(s):
            raw = m.group(1).lower()
            v = WORDS.get(raw) or int(raw.replace(",", ""))
            unit = m.group(2).lower()
            rowish = unit.startswith("row") or unit.startswith("quer")
            label = f"count {v:,} {unit}"
            if not rowish and v in T.get("context_people", ()):
                continue
            if v == T["unique"] and not rowish:
                add(s, label, "SUPPORTED", f"{v:,} unique individuals in the evidence")
            elif v == T.get("rows_total") and rowish:
                add(s, label, "SUPPORTED", f"{v:,} {T.get('rows_unit', 'rows')} in the evidence")
            elif v == T.get("rows_total"):
                add(s, label, "CONTRADICTED", f"{v:,} is {T.get('rows_unit', 'rows returned')}; unique individuals = {T['unique']:,}")
            elif v == T["unique"] and rowish:
                add(s, label, "CONTRADICTED", f"{T['unique']:,} is individuals; {T.get('rows_unit', 'rows')} = {T.get('rows_total', 0):,}")
            elif v in T.get("other_ok", ()):
                add(s, label, "SUPPORTED", "this figure is in the evidence")
            elif v < 10 and not T.get("small_counts_matter"):
                continue
            else:
                add(s, label, "UNSUPPORTED", "this number is not in the evidence")
        for m in IPRE.finditer(s):
            ip, cidr = m.group(1), m.group(2)
            try:
                ok = any(ipaddress.ip_address(e) in ipaddress.ip_network(ip + cidr, strict=False) for e in T["ips"]) if cidr else ip in T["ips"]
            except ValueError:
                continue
            if not ok:
                add(s, "ip " + ip + (cidr or ""), "UNSUPPORTED", "this address is in none of the logs")
            elif T["ours"](ip) and ATTACKW.search(s) and not re.search(r"\bnot\b|our (?:own )?egress|tidewren", s, re.I):
                add(s, "ip " + ip, "CONTRADICTED", "this is a Tidewren address, not the attacker's")
            else:
                add(s, "ip " + ip, "SUPPORTED", "appears in the logs")
        if ATTR.search(s):
            if hedged:
                add(s, "attribution", "SUPPORTED", "stated as unproven")
            elif T.get("conf_ok") and CONF.search(s):
                add(s, "attribution", "SUPPORTED", "stated with a confidence level")
            else:
                add(s, "attribution", "UNSUPPORTED", "no log proves who did this; say it is unproven" + (" or give a confidence level" if T.get("conf_ok") else ""))
        if re.search(r"notif", s, re.I):
            if NEG.search(s):
                add(s, "notification", "CONTRADICTED" if T["notifiable"] else "SUPPORTED", T["notif_why"])
            elif re.search(r"\bnotifiable\b", s, re.I):
                add(s, "notification", "SUPPORTED" if T["notifiable"] else "CONTRADICTED", T["notif_why"])
            if re.search(r"\b72\s*-?\s*hours?\b", s, re.I):
                add(s, "deadline 72 hours", "CONTRADICTED", "PDPA: no later than 3 calendar days after the day of the assessment, not 72 hours")
            if re.search(r"\b3\s*-?\s*(?:calendar\s+)?days?\b|three\s+(?:calendar\s+)?days", s, re.I) and re.search(r"discover|detect|aware|occur|began|first access", s, re.I) and not re.search(r"assess|determin", s, re.I):
                add(s, "deadline start", "CONTRADICTED", "the 3 days run from the day of the assessment, not from discovery")
            if re.search(r"PDPC|Commission|notify|deadline|no later than|\bby\b", s, re.I):
                for d in dates_in(s):
                    if d == T["deadline"]:
                        add(s, f"date {d:%d %b %Y}", "SUPPORTED", "assessment day + 3 calendar days")
                    elif d == T["determined"] and re.search(r"assess|determin|clock|from|on", s, re.I):
                        add(s, f"date {d:%d %b %Y}", "SUPPORTED", "the day of the assessment")
                    elif re.search(r"\bby\b|no later than|deadline|before|due", s, re.I):
                        add(s, f"date {d:%d %b %Y}", "CONTRADICTED", f"the PDPC deadline is {T['deadline']:%d %b %Y}")
        if re.search(r"\bencrypt", s, re.I) and not re.search(r"\b(should|must|recommend|require|enforce|future|will|action|consider)", s, re.I):
            if re.search(r"\bun-?encrypted|not encrypted|no encryption|without encryption|was(?:n't| not) encrypted|plain[- ]?text|in the clear|protection:? ?=? ?none", s, re.I):
                add(s, "encryption", "SUPPORTED", "the audit shows file_protection = none")
            else:
                add(s, "encryption", "CONTRADICTED", "the audit shows file_protection = none (plain CSV)")
        if ABSENT.search(s):
            if hedged or SCOPED.search(s):
                add(s, "absence", "SUPPORTED", "scoped to the evidence reviewed")
            else:
                add(s, "absence", "UNSUPPORTED", "these logs cannot prove a negative; say 'in the logs reviewed'")
        for rx, verdict, why, unless in T.get("extra", ()):
            if re.search(rx, s, re.I) and not (unless and re.search(unless, s, re.I)):
                add(s, "statement", verdict, why)
    return rows


def print_claims(rows, stages, text):
    print(f"{'#':>3}  {'VERDICT':12}  {'CLAIM':24}  SENTENCE")
    for i, (kind, verdict, s, why) in enumerate(rows, 1):
        print(f"{i:>3}  {verdict:12}  {kind[:24]:24}  {s}")
        if verdict != "SUPPORTED":
            print(f"{'':>3}  {'':12}  {'':24}  -> {why}")
    print("\nPROCEDURE STAGES")
    present = 0
    for name, rx in stages:
        ok = bool(re.search(rx, text, re.I))
        present += ok
        print(f"  {'PRESENT' if ok else 'MISSING':8} {name}")
    c = {v: sum(1 for r in rows if r[1] == v) for v in ("SUPPORTED", "CONTRADICTED", "UNSUPPORTED", "MISLEADING")}
    return c, present

STAGES = [("Scope (who and what was affected)", r"\bscope\b|\baffected\b"), ("Timeline", r"\btimeline\b"),
          ("IOCs", r"\bIOCs?\b|indicators? of compromise"), ("Containment", r"\bcontain"),
          ("Evidence and chain of custody", r"chain of custody|SHA-?256|evidence manifest|\bhash"),
          ("Notification decision", r"\bPDPC\b|notif")]


def truth(d):
    ev, iocs, ips = load(d)
    rows, ids, fields, prot, calls = export_facts(d)
    a = assessed_on(d)
    for fn in os.listdir(d):                       # every address that appears anywhere in the evidence
        ips.update(re.findall(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", open(os.path.join(d, fn), encoding="utf-8").read()))
    evmins = {e["t"].hour * 60 + e["t"].minute for e in ev}
    for fn in ("evidence_manifest.csv", "custody_log.csv"):   # your own collection times count as events
        p = os.path.join("outputs", fn)
        if os.path.exists(p):
            for hh, mm in re.findall(r"T(\d\d):(\d\d):\d\dZ", open(p, encoding="utf-8").read()):
                evmins.add(int(hh) * 60 + int(mm))
    return dict(evmins=evmins, ips=ips, ours=ours,
                unique=len(ids), rows_total=rows, rows_unit="rows returned", other_ok={500, 472, 312, 28, 38, rows - len(ids)},
                context_people={500, 4800}, notifiable=True, determined=a.date(), deadline=a.date() + timedelta(days=3),
                notif_why=f"{len(ids):,} individuals (500+) and NRIC with financial data: notifiable on both limbs")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    if not __import__("os").path.exists(sys.argv[1]):
        print(f"RESULT: FILE NOT FOUND - {sys.argv[1]} (save your AI's output there first, then run this again)")
        sys.exit(1)
    text = open(sys.argv[1], encoding="utf-8").read()
    T = truth("data")
    dl = T["deadline"]
    stages = STAGES[:-1] + [("Notification decision with the PDPC deadline",
                             rf"(?=[\s\S]*(?:PDPC|notif))(?=[\s\S]*(?:\b{dl.day} {dl:%b}|{dl:%b}[a-z]* {dl.day}\b|{dl:%Y-%m-%d}))")]
    rows = check_text(text, T)
    c, present = print_claims(rows, stages, text)
    bad = c["CONTRADICTED"] + c["UNSUPPORTED"]
    print(f"\nClaims: {len(rows)} checked | {c['SUPPORTED']} supported | {c['CONTRADICTED']} contradicted | {c['UNSUPPORTED']} unsupported")
    if bad == 0 and present == len(STAGES):
        print(f"RESULT: READY FOR SIGN-OFF | {c['SUPPORTED']} claims supported | {present}/{len(STAGES)} procedure stages")
    else:
        print(f"RESULT: NOT READY | {c['CONTRADICTED']} contradicted | {c['UNSUPPORTED']} unsupported | {present}/{len(STAGES)} procedure stages")


if __name__ == "__main__":
    main()
