"""MQTT bridge to the external edge controllers (docker compose runs pump P2 on the full Modbus + MQTT path against the
drive simulator): sends each its plan, stores its telemetry and writes receipts for the water it reports. Active only
when MQTT_HOST is set. Everything here belongs to the shared village."""

from __future__ import annotations

import json
import logging
import math
import time
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sinchai_edge.signing import sign_command, sign_plan

from . import db, ledger_service
from .guard import BUSY
from .settings import settings

log = logging.getLogger("sinchai.bridge")
TOPICS = [("sinchai/+/telemetry", 0), ("sinchai/+/event", 1), ("sinchai/+/bench", 0)]
MAX_BYTES = 20_000
STORE_EVERY_S = 5.0  # of the telemetry, which on a demo day comes twice a second
KEEP_TELEMETRY = timedelta(hours=6)
KEEP_STORED = timedelta(days=30)  # one a minute, taken while the edge had no network
IST = ZoneInfo("Asia/Kolkata")  # an edge writes its own local time
MOST_KWH = 60.0  # more than one of these pumps can use in a day
WAIT_S = 0.5  # before trying again when the database is busy
_client: Any = None
HEARS_S = 600  # a controller that was heard so lately writes its own receipts
_stored: dict[str, float] = {}  # pump -> when its telemetry was last stored
_version = 0


class Odd(ValueError):
    """A message that cannot be true or does not belong here."""


def start() -> None:
    global _client
    if not settings().mqtt_host or _client is not None:
        return
    import paho.mqtt.client as mqtt

    # The broker keeps events for this client while the API is down.
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sinchai-api", clean_session=False)
    c.username_pw_set(settings().mqtt_user, settings().mqtt_password)
    c.on_message = lambda cl, ud, m: handle(m.topic, m.payload)
    c.on_connect = _subscribe
    c.connect_async(settings().mqtt_host, settings().mqtt_port, keepalive=30)
    c.loop_start()
    _client = c


def _subscribe(client: Any, _userdata: Any, _flags: Any, reason: Any, _properties: Any) -> None:
    if reason.is_failure:
        log.error("the broker refused the connection: %s", reason)
    else:
        client.subscribe(TOPICS)


LATE_DAYS = 7  # so old may the receipt of a booking be that was carried from day to day


def stop() -> None:
    global _client
    if _client is not None:
        _client.disconnect()
        _client.loop_stop()
        _client = None


def publish_plan(pump_id: str, plan: dict) -> None:
    global _version
    if _client is not None and db.VILLAGE.get() is None:  # visitors' villages never drive the external edge
        # An edge takes only a newer plan and remembers the last one, so the number must grow across restarts of the API.
        _version = max(int(time.time()), _version + 1)
        signed = sign_plan(settings().edge_secret.encode(), {**plan, "version": _version})
        _client.publish(f"sinchai/{pump_id}/plan", json.dumps(signed), qos=1, retain=True)


def connected() -> bool:
    return _client is not None and _client.is_connected()


def send(pump_id: str, kind: str, msg: dict) -> None:
    """One message as it is, for the bench: its plans are for the real clock and do not wait at the broker."""
    if _client is not None:
        _client.publish(f"sinchai/{pump_id}/{kind}", json.dumps(msg), qos=1)


def hears(pump_id: str) -> bool:
    """Does this pump's own controller report to this server? Visitors' villages never hear one."""
    return db.VILLAGE.get() is None and time.monotonic() - _stored.get(pump_id, -math.inf) < HEARS_S


def send_command(pump_id: str, kind: str) -> None:
    """A person stops the machine of an external edge ("stop"), or lets it go on after somebody looked at it ("reset_fault").
    The reset is signed for the stop that the edge reported last, so it cannot be used again for a later one."""
    if _client is None:
        return
    msg: dict = {"type": kind}
    if kind == "reset_fault":
        with db.session() as s:
            last = s.query(db.Telemetry).filter(db.Telemetry.pump_id == pump_id).order_by(db.Telemetry.ts.desc()).first()
        if last is None or not isinstance(last.data.get("stop_n"), int):
            raise Odd(f"{pump_id} has not reported a stop")
        msg = sign_command(settings().edge_secret.encode(), pump_id, kind, last.data["stop_n"])
    _client.publish(f"sinchai/{pump_id}/cmd", json.dumps(msg), qos=1)


def handle(topic: str, raw: bytes) -> None:
    """One message from the broker. Never raises: in paho-mqtt 2 that would end the network loop for good."""
    for attempt in range(4):
        try:
            _handle(topic, raw)
            return
        except BUSY as e:
            if attempt == 3:
                log.error("message on %s lost, the database stayed busy: %s", topic, e)
                return
            time.sleep(WAIT_S * (attempt + 1))
        except (Odd, ValueError, KeyError, TypeError, RecursionError) as e:
            log.warning("ignored a message on %s: %s", topic, str(e)[:200])
            return
        except Exception:  # noqa: BLE001
            log.exception("message on %s failed", topic)
            return


def _handle(topic: str, raw: bytes) -> None:
    _, pump, kind = topic.split("/")
    if len(raw) > MAX_BYTES:
        raise Odd("too long")
    msg = json.loads(raw)
    if not isinstance(msg, dict) or msg.get("pump_id", pump) != pump:
        raise Odd("not a message of this pump")
    if settings().bench and pump == settings().pump_id:  # the small pump on the table; it writes nothing into the shared village
        from .bench import BENCH

        return BENCH.heard(kind, msg)
    if kind == "bench":
        raise Odd("bench mode is off")
    stored = kind == "telemetry" and msg.get("stored") is True
    if kind == "telemetry" and not stored and time.monotonic() - _stored.get(pump, -math.inf) < STORE_EVERY_S:
        return
    with db.session() as s:
        if pump == settings().pump_id or s.get(db.Pump, pump) is None:
            raise Odd("no external edge has this pump")
        if stored:
            _keep_reading(s, pump, msg)
        elif kind == "telemetry":
            s.add(db.Telemetry(ts=datetime.utcnow(), pump_id=pump, data=_finite(msg)))
            old = db.Telemetry.ts < datetime.utcnow() - KEEP_TELEMETRY
            s.query(db.Telemetry).filter(old, db.Telemetry.data["stored"].as_boolean().isnot(True)).delete(synchronize_session=False)
            s.commit()
            _stored[pump] = time.monotonic()
        elif kind == "event" and msg.get("type") in ("slot_completed", "load_completed"):
            r = _water(s, pump, msg) if msg["type"] == "slot_completed" else _load(s, pump, msg)
            if r is not None:
                _show(r)


def _keep_reading(s, pump: str, msg: dict) -> None:
    """A reading from the hours without a network, kept under the time it was taken. The edge may send one twice."""
    ts, now = datetime.fromisoformat(msg["ts"]).replace(tzinfo=IST).astimezone(UTC).replace(tzinfo=None), datetime.utcnow()
    if not now - KEEP_STORED < ts < now + timedelta(hours=1):  # also the readings of a demo day, which is in the past
        return
    if s.query(db.Telemetry.id).filter(db.Telemetry.pump_id == pump, db.Telemetry.ts == ts).first() is None:
        s.add(db.Telemetry(ts=ts, pump_id=pump, data=_finite(msg)))
    s.query(db.Telemetry).filter(db.Telemetry.ts < now - KEEP_STORED).delete()
    s.commit()


def _finite(msg: dict) -> dict:
    """JSON columns take no NaN or infinity."""
    json.dumps(msg, allow_nan=False)
    return msg


def _amount(v: Any, most: float) -> float:
    if isinstance(v, bool) or not isinstance(v, int | float) or not 0 <= v <= most:
        raise Odd(f"{v!r} is not an amount up to {most:.0f}")
    return float(v)


def _span(ev: dict, day: str, before: int = 0) -> tuple[datetime, datetime]:
    """`before`: how many days earlier the run may have been. A booking goes on overnight, and its receipt may come a day late."""
    start, end = (datetime.fromisoformat(ev[k]).replace(tzinfo=None) for k in ("start", "ts"))
    if not start <= end or start.date() != end.date() or not 0 <= (date.fromisoformat(day) - start.date()).days <= before:
        raise Odd(f"{start} to {end} is not a time on {day}")
    return start, end


def _water(s, pump: str, ev: dict) -> dict | None:
    b = s.get(db.Booking, ev["booking_id"]) if isinstance(ev["booking_id"], str) else None
    if b is None or b.pump_id != pump:
        raise Odd("no such booking on this pump")
    m3, kwh = _amount(ev["m3"], b.m3_requested * 1.1 + 1), _amount(ev.get("kwh", 0.0), MOST_KWH)
    start, end = _span(ev, b.day, before=LATE_DAYS)
    if m3 > b.m3_delivered:  # totals only grow; a smaller one is an old message, or the demo day played again
        b.m3_delivered = m3
        if m3 >= b.m3_requested - 0.3 and b.status in ("confirmed", "paid", "running"):
            b.status = "completed"
    drive = ev.get("drive_m3")  # only a check beside the meter: an unreadable one does not cost the farmer the receipt
    if isinstance(drive, bool) or not isinstance(drive, int | float) or not 0 <= drive < 1000:
        drive = None
    r = ledger_service.record_water_receipt(s, b, m3, kwh, start, end, by_meter=ev.get("method") == "meter", total_drive_m3=drive)
    s.commit()
    return r


def _load(s, pump: str, ev: dict) -> dict | None:
    from .state import get_state

    if ev.get("load") not in ("mill", "chaff", "battery"):
        raise Odd("unknown machine")
    start, end = _span(ev, get_state().day)
    return ledger_service.record_load_receipt(s, pump, ev["load"], _amount(ev["kwh"], MOST_KWH), start, end)


def _show(receipt: dict) -> None:
    from .state import get_state

    st = get_state()
    st.bus.publish(st.clock.isoformat(), "receipt", receipt)
