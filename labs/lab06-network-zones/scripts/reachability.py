#!/usr/bin/env python3
"""Usage: python3 scripts/reachability.py <nsg_rules.json> <flows_to_test.csv>
Run from the lab folder. Evaluates Azure NSG inbound rules (fictional Tidewren VNet) for each test flow the way
Azure does: the NSG on the destination subnet, lowest priority number first, first match wins, with Azure's default
rules added (65000 AllowVnetInBound, 65001 AllowAzureLoadBalancerInBound, 65500 DenyAllInBound). Compares each
verdict with the segmentation policy's expected verdict. Ends with RESULT: SEGMENTED or RESULT: FLAT."""
import csv, ipaddress, json, sys

DEFAULTS = [
    {"name": "AllowVnetInBound (default)", "priority": 65000, "access": "Allow", "protocol": "*", "source": "VirtualNetwork", "destination": "VirtualNetwork", "destination_port": "*"},
    {"name": "AllowAzureLoadBalancerInBound (default)", "priority": 65001, "access": "Allow", "protocol": "*", "source": "AzureLoadBalancer", "destination": "*", "destination_port": "*"},
    {"name": "DenyAllInBound (default)", "priority": 65500, "access": "Deny", "protocol": "*", "source": "*", "destination": "*", "destination_port": "*"},
]


def addr_match(spec, ip, vnet):
    spec = str(spec).strip()
    if spec in ("*", "Any", "any"):
        return True
    if spec == "VirtualNetwork":
        return ip in vnet
    if spec == "Internet":
        return ip not in vnet
    if spec == "AzureLoadBalancer":
        return False
    return any(ip in ipaddress.ip_network(s.strip(), strict=False) for s in spec.split(",") if s.strip())


def port_match(spec, port):
    for part in str(spec).split(","):
        part = part.strip()
        if part in ("*", "Any", "any"):
            return True
        if "-" in part:
            lo, hi = part.split("-")
            if int(lo) <= port <= int(hi):
                return True
        elif part and int(part) == port:
            return True
    return False


def main():
    if len(sys.argv) != 3:
        print("Usage: python3 scripts/reachability.py <nsg_rules.json> <flows_to_test.csv>")
        sys.exit(2)
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    vnet = ipaddress.ip_network(cfg["address_space"])
    subnets = {r["subnet"]: ipaddress.ip_network(r["cidr"]) for r in csv.DictReader(open("data/subnets.csv", newline="", encoding="utf-8"))}
    nsg_for = {n["subnet"]: n for n in cfg["nsgs"]}
    flows = list(csv.DictReader(open(sys.argv[2], newline="", encoding="utf-8")))
    broken = []
    for n in cfg["nsgs"]:
        for r in n["rules"]:
            for spec in str(r.get("source", "*")).split(",") + str(r.get("destination", "*")).split(","):
                spec = spec.strip()
                if spec in ("*", "Any", "any", "VirtualNetwork", "Internet", "AzureLoadBalancer", ""):
                    continue
                try:
                    ipaddress.ip_network(spec, strict=False)
                except ValueError:
                    broken.append(f"{n['name']} / {r.get('name')}: '{spec}' is not an IP range or service tag")
    if broken:
        for b in broken:
            print("  " + b)
        print(f"\nRESULT: INVALID RULES - {len(broken)} rule addresses are placeholders or typos; replace them with a CIDR from data/subnets.csv")
        sys.exit(1)
    bad_open, bad_closed = [], []
    for f in flows:
        src, dst, port = ipaddress.ip_address(f["src_ip"]), ipaddress.ip_address(f["dst_ip"]), int(f["port"])
        dsub = next((s for s, net in subnets.items() if dst in net), None)
        nsg = nsg_for.get(dsub, {"name": "(no NSG)", "rules": []})
        rules = [r for r in nsg["rules"] if r.get("direction", "Inbound") == "Inbound"] + DEFAULTS
        rules.sort(key=lambda r: int(r["priority"]))
        hit = next(r for r in rules if addr_match(r["source"], src, vnet)
                   and (r.get("destination", "*") in ("*", "VirtualNetwork") or addr_match(r["destination"], dst, vnet))
                   and port_match(r["destination_port"], port)
                   and str(r.get("protocol", "*")).lower() in ("*", "tcp", "any"))
        got = "allow" if hit["access"].lower() == "allow" else "deny"
        ok = got == f["expect"]
        flag = "ok " if ok else "BAD"
        print(f"{f['id']} {flag} {f['from']:<14} -> {f['dst_ip']}:{port:<6} {got:<5} (policy: {f['expect']:<5}) via {nsg['name']} / {hit['name']}")
        if not ok:
            (bad_open if got == "allow" else bad_closed).append(f["id"])
    n = len(bad_open) + len(bad_closed)
    print()
    if n:
        print(f"RESULT: FLAT - {n} of {len(flows)} flows break the segmentation policy ({len(bad_open)} open that should be closed: "
              f"{', '.join(bad_open) or 'none'}; {len(bad_closed)} closed that should be open: {', '.join(bad_closed) or 'none'})")
        sys.exit(1)
    print(f"RESULT: SEGMENTED - {len(flows)} of {len(flows)} flows match the segmentation policy")


if __name__ == "__main__":
    main()
