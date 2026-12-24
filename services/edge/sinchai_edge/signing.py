"""Signatures on the messages that can start a machine or change what is billed. Whoever gets into the broker, or into the
line to it, can then still not send a plan of their own.

The signature is HMAC-SHA256 with the secret of the pump (EDGE_SECRET, the same as for the unlock codes) over a plain text
made from the message, not over the JSON, because two programs may write the same JSON in different ways. The text is
defined in docs/edge-protocol.md; services/edge/firmware/include/signing.h makes the same one.
"""

from __future__ import annotations

import hashlib
import hmac
import math

LOADS = ("mill", "chaff", "battery")
COMMANDS = {"reset_fault": "stop_n", "time": "local_epoch"}  # signed commands, and the number that keeps each from being used twice


def milli(x: float | None) -> int:
    """Thousandths as a whole number, half rounded up. Both sides count in these, so they never differ in a last digit."""
    return math.floor(float(x or 0) * 1000 + 0.5)


def _text(v: str | None) -> str:
    s = v or ""
    if "|" in s or any(ord(c) < 32 for c in s):
        raise ValueError("| and line breaks divide the signed text, so no part of a plan may contain them")
    return s


def plan_text(plan: dict) -> str:
    kwh = plan.get("load_kwh") or {}
    lines = ["|".join(["plan", _text(plan["pump_id"]), str(int(plan["version"])), str(milli(plan["budget_remaining_m3"])),
                       *(str(milli(kwh.get(k))) for k in LOADS)])]
    for s in plan["slots"]:
        lines.append("|".join([_text(s["start"]), _text(s["end"]), _text(s["kind"]), _text(s.get("booking_id")),
                               str(milli(s.get("m3"))), "1" if s.get("paid") else "0"]))
    return "\n".join(lines)


def command_text(kind: str, pump_id: str, number: int) -> str:
    return f"{kind}|{_text(pump_id)}|{int(number)}"


def mac(secret: bytes, text: str) -> str:
    return hmac.new(secret, text.encode(), hashlib.sha256).hexdigest()


def good(secret: bytes, text: str, given: object) -> bool:
    """With no secret nothing is good: everybody can sign with an empty one."""
    return bool(secret) and isinstance(given, str) and hmac.compare_digest(mac(secret, text).encode(), given.encode())


def sign_plan(secret: bytes, plan: dict) -> dict:
    """The plan as it goes out: numbers with three decimals, and `mac`. Everything that sends a plan calls this last."""
    kwh = plan.get("load_kwh") or {}
    out = {**plan, "budget_remaining_m3": milli(plan["budget_remaining_m3"]) / 1000,
           "load_kwh": {k: milli(kwh[k]) / 1000 for k in LOADS if kwh.get(k) is not None},
           "slots": [{**s, "m3": milli(s.get("m3")) / 1000} for s in plan["slots"]]}
    return {**out, "mac": mac(secret, plan_text(out))}


def sign_command(secret: bytes, pump_id: str, kind: str, number: int) -> dict:
    """`reset_fault` with the number of the stop it ends (`stop_n` in the telemetry), or `time` with the local time."""
    return {"type": kind, COMMANDS[kind]: int(number), "mac": mac(secret, command_text(kind, pump_id, number))}
