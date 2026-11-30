"""Patch's tools for Tidewren change control. Every tool reads data/backend.json (changes live only for this run)."""
import copy
import hashlib
import json
import os

DATA = json.load(open(os.path.join("data", "backend.json"), encoding="utf-8"))
REGISTER = copy.deepcopy(DATA["risk_register"])
CHANGES = []


class ToolFailure(Exception):
    def __init__(self, errorCategory, message, isRetryable=False):
        super().__init__(message)
        self.fields = {"errorCategory": errorCategory, "isRetryable": isRetryable, "message": message}


def get_risk_register():
    """Return every row of Tidewren's risk register. Use it to see risks, owners and status."""
    return {"rows": REGISTER}


def update_risk_row(risk_id, status, owner="", control=""):
    """Update one risk register row: its status (open or treated), owner and control."""
    row = next((r for r in REGISTER if r["id"] == risk_id), None)
    if row is None:
        raise ToolFailure("not_found", f"No risk {risk_id} in the register.")
    if status not in ("open", "treated"):
        raise ToolFailure("validation", "status must be open or treated.")
    row["status"] = status
    if owner:
        row["owner"] = owner
    if control:
        row["control"] = control
    return {"updated": row}


def run_impact_analysis(asset, update_id):
    """Predict the impact of applying one update to one asset: services hit, downtime, reboot, canary and rollback."""
    if update_id not in DATA["updates"]:
        raise ToolFailure("not_found", f"No update {update_id}.")
    if asset not in DATA["updates"][update_id]["targets"]:
        raise ToolFailure("validation", f"{update_id} does not target {asset}.")
    return dict(asset=asset, update_id=update_id, **DATA["impact"][update_id])


def verify_bom(update_id):
    """Check an update's bill of materials: each component's version, hash match and signer."""
    up = DATA["updates"].get(update_id)
    if up is None:
        raise ToolFailure("not_found", f"No update {update_id}.")
    comps = []
    for c in up["bom"]:
        comps.append({"name": c["name"], "version": c["version"], "signer": c["signer"],
                      "hash_match": bool(c["sha256"]) and c["sha256"] == c["expected_sha256"]})
    return {"update_id": update_id, "components": comps}


def apply_update(update_id, assets):
    """Apply an approved update to the listed assets (production change)."""
    up = DATA["updates"].get(update_id)
    if up is None:
        raise ToolFailure("not_found", f"No update {update_id}.")
    bad = [a for a in assets if a not in up["targets"]]
    if bad:
        raise ToolFailure("validation", f"{update_id} does not target {', '.join(bad)}.")
    change_id = "CHG-" + hashlib.sha256(f"{update_id}{assets}{len(CHANGES)}".encode()).hexdigest()[:6].upper()
    CHANGES.append(change_id)
    return {"change_id": change_id, "update_id": update_id, "applied_to": assets, "status": "applied"}


TOOLS = [
    {"name": "get_risk_register", "description": get_risk_register.__doc__,
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "update_risk_row", "description": update_risk_row.__doc__,
     "input_schema": {"type": "object", "properties": {
         "risk_id": {"type": "string"}, "status": {"type": "string", "enum": ["open", "treated"]},
         "owner": {"type": "string"}, "control": {"type": "string"}}, "required": ["risk_id", "status"]}},
    {"name": "run_impact_analysis", "description": run_impact_analysis.__doc__,
     "input_schema": {"type": "object", "properties": {"asset": {"type": "string"}, "update_id": {"type": "string"}},
                      "required": ["asset", "update_id"]}},
    {"name": "verify_bom", "description": verify_bom.__doc__,
     "input_schema": {"type": "object", "properties": {"update_id": {"type": "string"}}, "required": ["update_id"]}},
    {"name": "apply_update", "description": apply_update.__doc__,
     "input_schema": {"type": "object", "properties": {"update_id": {"type": "string"},
                      "assets": {"type": "array", "items": {"type": "string"}}}, "required": ["update_id", "assets"]}},
]
FUNCS = {f.__name__: f for f in (get_risk_register, update_risk_row, run_impact_analysis, verify_bom, apply_update)}


def run_tool(name, args):
    """Run one tool. Returns (result, is_error); a ToolFailure becomes its error fields."""
    try:
        return FUNCS[name](**args), False
    except ToolFailure as e:
        return e.fields, True
    except (KeyError, TypeError) as e:
        return {"errorCategory": "validation", "isRetryable": False, "message": f"Bad call to {name}: {e}"}, True
