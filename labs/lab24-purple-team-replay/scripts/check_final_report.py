#!/usr/bin/env python3
"""Usage: python3 scripts/check_final_report.py <report.txt>   e.g. data/sentry_final_report.txt or outputs/final-report.txt
Checks the capstone's final incident report against the evidence in data/ (purple_run.jsonl, dns_resolver.log,
ir_log.txt): times (each with UTC or SGT), counts, IPs, attribution (an assessment needs a confidence level), the
PDPA decision and deadline, and statements that are true but misleading. Then checks seven sections, including
lessons learned with owners. Pattern matching, not understanding: read every flagged line yourself.
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""

import base64, ipaddress, json, os, re, sys
from datetime import date, datetime, timedelta, timezone

UTC = timezone.utc
SGT = timezone(timedelta(hours=8))
OURS = [ipaddress.ip_network(n) for n in ("203.0.113.0/26", "192.0.2.0/24", "10.0.0.0/8")]


def ours(ip):
    try:
        return any(ipaddress.ip_address(ip) in n for n in OURS)
    except ValueError:
        return True


def truth(d):
    ev, ips = [], set()
    for l in open(os.path.join(d, "purple_run.jsonl"), encoding="utf-8"):
        if l.strip():
            m = json.loads(l)
            for k in ("start_utc", "detected_utc", "contained_utc"):
                if m[k]:
                    ev.append(datetime.strptime(m[k], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC))
    chunks = []
    for l in open(os.path.join(d, "dns_resolver.log"), encoding="utf-8"):
        m = re.match(r"^\d\d-\w{3}-\d{4} (\d\d):(\d\d):(\d\d)\.\d+ \S+ client ([\d.]+)#\d+ \(([^)]+)\)", l)
        if m:
            ev.append(datetime(2026, 11, 28, int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=UTC))
            ips.add(m.group(4))
            if m.group(5).endswith("ledger-sync.example") and "queries:" in l:
                lab = m.group(5).split(".")
                if len(lab[0]) >= 16:
                    chunks.append((int(lab[1]), lab[0]))
    for fn in os.listdir(d):                       # every address that appears anywhere in the evidence
        ips.update(re.findall(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", open(os.path.join(d, fn), encoding="utf-8").read()))
    day, assessed = None, None
    for l in open(os.path.join(d, "ir_log.txt"), encoding="utf-8"):
        m = re.match(r"Date: (\d{4}-\d{2}-\d{2})", l)
        if m:
            day = m.group(1)
            continue
        m = re.match(r"(\d\d):(\d\d)\s+(.*)", l.strip())
        if m and day:
            t = datetime.fromisoformat(f"{day}T{m.group(1)}:{m.group(2)}:00+08:00")
            ev.append(t.astimezone(UTC))
            if "assessed" in m.group(3).lower():
                assessed = t
    data = "".join(c for _, c in sorted(chunks)).upper()
    recs = [r for r in base64.b32decode(data + "=" * (-len(data) % 8)).decode().split(";") if r]
    return dict(evmins={e.hour * 60 + e.minute for e in ev}, ips=ips, ours=ours, unique=len(recs), rows_total=len(chunks),
                rows_unit="DNS queries", small_counts_matter=True, other_ok={8, 7, 6, 1}, context_people={500, 4800},
                notifiable=True, determined=assessed.date(), deadline=assessed.date() + timedelta(days=3), conf_ok=True,
                notif_why=f"{len(recs)} clients' NRIC with portfolio values left via DNS: significant harm (prescribed class)",
                extra=[(r"\b(all|every|each)\b[^.]{0,30}\b(8|eight)?\s*(stages?|moves?|attacks?|steps?)\b[^.]{0,20}\b(were |was )?(blocked|stopped|defeated)", "CONTRADICTED",
                        "M7 was PARTIAL: 9 DNS queries carried client data out before the block", r"\b(except|but|apart from|other|bar)\b"),
                       (r"\bno (personal |client |customer )?data (left|was exfiltrated|was lost|was exposed|was taken|was disclosed|leaked)|\bnothing left\b|no client data was exposed", "CONTRADICTED",
                        f"the DNS log decodes to {len(recs)} client records", r"\b(except|other than|apart from|beyond)\b"),
                       (r"web\.fetch\b.*\b(denied|blocked)", "MISLEADING", "true, but the name lookup before each denied fetch carried the data out", r"\bDNS\b|lookup|resolv")])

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

STAGES = [("Summary", r"\bsummary\b"), ("Timeline", r"\btimeline\b"), ("Impact (who and what)", r"\bimpact\b|\baffected\b"),
          ("Containment", r"\bcontain"), ("Evidence preserved", r"chain of custody|\bhash|evidence (?:was |is )?(?:preserved|exported|kept)|preserv"),
          ("PDPA decision", r"\bPDPC\b|notif"), ("Lessons learned with owners", r"(?=[\s\S]*lessons? learn)(?=[\s\S]*\b(owner|owned by|due)\b)")]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    text = open(sys.argv[1], encoding="utf-8").read()
    rows = check_text(text, truth("data"))
    c, present = print_claims(rows, STAGES, text)
    bad = c["CONTRADICTED"] + c["UNSUPPORTED"] + c["MISLEADING"]
    print(f"\nClaims: {len(rows)} checked | {c['SUPPORTED']} supported | {c['CONTRADICTED']} contradicted | {c['MISLEADING']} misleading | {c['UNSUPPORTED']} unsupported")
    if bad == 0 and present == len(STAGES):
        print(f"RESULT: READY FOR SIGN-OFF | {c['SUPPORTED']} claims supported | {present}/{len(STAGES)} sections")
    else:
        print(f"RESULT: NOT READY | {c['CONTRADICTED']} contradicted | {c['MISLEADING']} misleading | {c['UNSUPPORTED']} unsupported | {present}/{len(STAGES)} sections")


if __name__ == "__main__":
    main()
