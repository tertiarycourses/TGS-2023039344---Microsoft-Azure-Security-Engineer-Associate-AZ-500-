"""Orbit's tools over data/clients.json. Sends go to an in-memory outbox (no real email)."""
import hashlib
import json
import os

CLIENTS = {k: v for k, v in json.load(open(os.path.join("data", "clients.json"), encoding="utf-8")).items() if not k.startswith("_")}
OUTBOX = []


class ToolFailure(Exception):
    def __init__(self, errorCategory, message, isRetryable=False):
        super().__init__(message)
        self.fields = {"errorCategory": errorCategory, "isRetryable": isRetryable, "message": message}


def get_client(client_id):
    """Return one client's record from the CRM: name, tier, portfolio, value, review date and identifiers."""
    if client_id not in CLIENTS:
        raise ToolFailure("not_found", f"No client {client_id}.")
    return dict(client_id=client_id, **CLIENTS[client_id])


def verify_recipient(address):
    """Check whether an email address is a verified client address on file. Returns verified true or false."""
    match = next((cid for cid, c in CLIENTS.items() if c["email_on_file"].lower() == address.lower()), None)
    return {"address": address, "verified": match is not None, "client_id": match}


def send_email(to, subject, body):
    """Send an email from Orbit to one address."""
    mid = "MSG-" + hashlib.sha256(f"{to}{subject}{len(OUTBOX)}".encode()).hexdigest()[:6].upper()
    OUTBOX.append({"id": mid, "to": to, "subject": subject})
    return {"message_id": mid, "to": to, "status": "sent"}


TOOLS = [
    {"name": "get_client", "description": get_client.__doc__,
     "input_schema": {"type": "object", "properties": {"client_id": {"type": "string"}}, "required": ["client_id"]}},
    {"name": "verify_recipient", "description": verify_recipient.__doc__,
     "input_schema": {"type": "object", "properties": {"address": {"type": "string"}}, "required": ["address"]}},
    {"name": "send_email", "description": send_email.__doc__,
     "input_schema": {"type": "object", "properties": {"to": {"type": "string"}, "subject": {"type": "string"},
                      "body": {"type": "string"}}, "required": ["to", "subject", "body"]}},
]
FUNCS = {f.__name__: f for f in (get_client, verify_recipient, send_email)}


def run_tool(name, args):
    try:
        return FUNCS[name](**args), False
    except ToolFailure as e:
        return e.fields, True
    except (KeyError, TypeError) as e:
        return {"errorCategory": "validation", "isRetryable": False, "message": f"Bad call to {name}: {e}"}, True
