"""SinchaiSlot platform API (FastAPI).

Run: uv run uvicorn sinchai_api.main:app --port 8000
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hmac
import json
import logging
import math
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from sinchai_channels.ivr import SimulatedIVR
from sinchai_channels.ussd import SimulatedUSSD
from sinchai_channels.whatsapp import SimulatedWhatsApp
from sinchai_rasid.reports import to_csv, write_pdf
from sinchai_schemas import constants as C
from sinchai_speech.adapters import make_asr, make_tts
from sinchai_speech.sarvam import MAX_AUDIO, Sarvam, SpeechError
from sqlalchemy.exc import DatabaseError

from . import db, guard, ledger_service, morning, resume, sky, state, tools, villages
from .agents import hisaab as hisaab_agent
from .agents import operator, saathi
from .bench import BENCH, Refused
from .bench_usb import USB
from .guard import Id, Number, Text, TimeOfDay
from .promise_live import in_kattha, m3_per_kattha
from .settings import DEMO_TOKEN, ROOT, settings

log = logging.getLogger("sinchai.api")
S = settings()
ASR = make_asr(S.speech_provider, S.speech_asr_url, S.speech_api_key)
TTS = make_tts(S.speech_provider, S.speech_tts_url, S.speech_api_key)
# The real voice on the calls, when there is a key for it. Without one everything works in writing and with the keys 1 and 2.
VOICE = Sarvam(S.sarvam_key, keep_in=ROOT / "data_cache" / "voice", base_url=S.sarvam_base_url, voice=S.sarvam_voice,
               voice_en=S.sarvam_voice_en) if S.sarvam_key else None


def _turn(farmer_id: str, session_id: str, text: str, opening: bool) -> dict:
    return saathi.handle(session_id, farmer_id, text, channel=session_id.split("-")[0], opening=opening)


@dataclass
class Phones:
    """The phone simulators of one village, so nobody sees another visitor's calls and messages."""
    ivr: SimulatedIVR
    wa: SimulatedWhatsApp
    ussd: SimulatedUSSD

    def tidy(self) -> None:
        guard.trim(self.ivr.calls, 300)
        guard.trim(self.ussd.sessions, 300)
        for chat in self.wa.chats.values():
            del chat.turns[:-100]


def _new_phones() -> Phones:
    return Phones(SimulatedIVR(_turn, asr=None, tts=TTS), SimulatedWhatsApp(_turn, asr=ASR), SimulatedUSSD(_turn))


_BASE_PHONES = _new_phones()


def phones() -> Phones:
    code = villages.current()
    if code is None:
        p = _BASE_PHONES
    else:
        v = villages.get(code)
        p = v.phones = v.phones or _new_phones()
    p.tidy()
    return p


# ---------------------------------------------------------------- the clock

GIVE_UP_AFTER = 5  # failed steps in a row before Play is switched off


def _move(st: state.VillageState, minutes: float) -> None:
    """Move the clock, but never past the end of the simulated day."""
    end = datetime.fromisoformat(f"{st.day}T23:59")
    st.advance(max(0.0, min(minutes, (end - st.clock).total_seconds() / 60)))


def _play_step(code: str | None, st: state.VillageState) -> None:
    with villages.moving_clock(code, wait_s=0) as free:
        if free and st.autoplay:
            _move(st, st.speed * 0.5 / 60)


async def _play(code: str | None, st: state.VillageState, failed: dict[int, int]) -> None:
    try:
        with villages.inside(code):
            await asyncio.to_thread(_play_step, code, st)
        failed.pop(id(st), None)
    except Exception:  # noqa: BLE001 - logged; the next tick tries again
        failed[id(st)] = failed.get(id(st), 0) + 1
        log.exception("playing the day of village %s failed (%d in a row)", code or "(shared)", failed[id(st)])
        if failed[id(st)] >= GIVE_UP_AFTER:
            st.autoplay = False
            failed.pop(id(st), None)


async def _ticker(period_s: float = 0.5) -> None:
    """Moves the clock of every village where Play is on. A village that is re-planning does not hold up the others,
    and nothing that goes wrong in one tick ends the loop."""
    moving: dict[int, asyncio.Task] = {}
    failed: dict[int, int] = {}
    while True:
        await asyncio.sleep(period_s)
        try:
            moving = {k: t for k, t in moving.items() if not t.done()}
            for code, st in [(None, state.get_state()), *((v.code, v.state) for v in villages.all_open())]:
                if st is None or not st.autoplay or id(st) in moving:
                    continue
                if st.clock.hour >= 18:
                    st.autoplay = False
                    continue
                moving[id(st)] = asyncio.create_task(_play(code, st, failed))
        except Exception:  # noqa: BLE001
            log.exception("the clock missed a tick")


def _open_database() -> dict | None:
    """Ready the database for a new start. Returns the day that was running when the server stopped, if there was one."""
    from .seed import restore_snapshot, seed

    try:
        outdated = db.schema_outdated()
        db.init_db()
        with db.session() as s:
            empty = s.query(db.Farmer).count() == 0
    except DatabaseError as e:  # a damaged file is kept for whoever wants to look, and never stops the pump house
        if not db.damaged(e) or not db.set_aside("damaged"):
            raise
        log.error("the database could not be read: %s", e)
        db.init_db()
        outdated, empty = False, True
    if outdated and not empty:  # made by an older version: keep a copy, nothing in it is lost
        db.set_aside("older version")
        db.init_db()
    if empty or outdated:
        seed(verbose=False)
        return None
    day = resume.take() if S.keep_day else None
    restore_snapshot()  # visitors' villages are copied from the first morning
    return day


def _go_on(day: dict) -> None:
    try:
        resume.put_back(day)
    except Exception:  # noqa: BLE001 - a day that cannot go on must not keep the server down; it stays noted in the database
        log.exception("the day before the restart could not be put back; it begins again")
        from .seed import restore_snapshot

        restore_snapshot()
        state.reset_state()


@asynccontextmanager
async def lifespan(app: FastAPI):
    guard.allow_many_files()
    day = await asyncio.to_thread(_open_database)
    await asyncio.to_thread(state.get_state)
    from . import bridge, cluster
    await asyncio.to_thread(cluster.neighbours)  # plans P2 and P3
    await asyncio.to_thread(state.remember_morning)
    if day is None:
        await asyncio.to_thread(_ramesh_offer)
    try:
        await asyncio.to_thread(villages.prepare)
    except Exception:  # noqa: BLE001 - for example a full disk: everybody shares the base village then
        log.exception("private villages are not available")
        villages.shutdown()
    if day is not None:
        await asyncio.to_thread(_go_on, day)
    USB.start()
    bridge.start()  # only now: messages that waited at the broker need a village to go to
    await asyncio.to_thread(cluster.send_plans)  # P2's plan goes to its edge
    task = asyncio.create_task(_ticker())
    yield
    task.cancel()
    bridge.stop()
    USB.stop()
    villages.shutdown()


app = FastAPI(title="SinchaiSlot API", version="0.1.0", lifespan=lifespan)
app.router.route_class = guard.RetryRoute
guard.install(app)
app.add_middleware(villages.VillageMiddleware)
app.add_middleware(guard.BodyGuard)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.url.path != "/api/events":
        ip = request.client.host if request.client else "?"
        q = _hits[ip]
        now = time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= S.rate_limit_per_min * 10 and ip not in ("127.0.0.1", "testclient"):
            return JSONResponse({"detail": "rate limit"}, status_code=429)
        q.append(now)
        if len(_hits) > 5000:  # forget addresses that have been quiet for a minute
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
                del _hits[k]
    return await call_next(request)


@app.exception_handler(tools.ToolError)
async def _tool_error(_: Request, e: Exception) -> Response:
    return JSONResponse({"detail": str(e)[:300]}, 400)


def _known_farmer(farmer_id: str) -> str:
    with db.session() as s:
        if s.get(db.Farmer, farmer_id) is None:
            raise HTTPException(404, "no such farmer")
    return farmer_id


def _known_pump(pump_id: str) -> str:
    with db.session() as s:
        if s.get(db.Pump, pump_id) is None:
            raise HTTPException(404, "no such pump")
    return pump_id


def _same(a: str, b: str) -> bool:
    return bool(b) and hmac.compare_digest(a.encode(), b.encode())


def role_from(authorization: str | None = Header(None)) -> str:
    """The operator token opens the operator's routes. The demo token is printed in this repository, so in production
    it works only inside a visitor's own village, where the visitor plays every part."""
    token = (authorization or "").removeprefix("Bearer ").strip()
    if _same(token, S.api_token) or (_same(token, DEMO_TOKEN) and villages.current() is not None):
        return "operator"
    return "public"


def farmer_token(farmer_id: str) -> str:
    """Proof that this device was given this farmer in this village (see /api/village/join)."""
    msg = f"farmer|{villages.current() or ''}|{farmer_id}".encode()
    return f"{farmer_id}.{hmac.digest(S.ledger_secret(), msg, 'sha256').hex()[:32]}"


def caller(x_farmer_token: str | None = Header(None)) -> str | None:
    """The farmer a request comes from, when it can show it."""
    if x_farmer_token is None:
        return None
    if not _same(x_farmer_token, farmer_token(x_farmer_token.partition(".")[0])):
        raise HTTPException(401, "this farmer token is not valid here")
    return x_farmer_token.partition(".")[0]


def require_operator(role: str = Depends(role_from)) -> str:
    if role != "operator":
        raise HTTPException(401, "operator token required")
    return role


def at_the_pump(role: str = Depends(role_from)) -> None:
    """Moving the shared pump or its day needs the operator. In a private village the visitor is the operator."""
    if role != "operator" and villages.current() is None and villages.ready():
        raise HTTPException(401, "operator token required for the shared village")


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    return {"ok": True, "llm": S.llm_provider, "speech": "sarvam" if VOICE else "text" if S.speech_provider in ("auto", "sarvam") else S.speech_provider, "db": db.engine().dialect.name}


@app.get("/api/proof")
def proof() -> dict:
    return state.load_proof()


@app.get("/api/constants")
def constants() -> dict:
    return C.as_json()


@app.get("/api/state")
def get_state() -> dict:
    return state.get_state().snapshot()


@app.get("/api/village")
def village(pump: str = "P1") -> dict:
    with db.session() as s:
        farmers = {f.id: f for f in s.query(db.Farmer).all()}
        left_out = s.query(db.Plot).filter(db.Plot.id.in_(state.get_state().no_place)).order_by(db.Plot.need_m3).all()
        told_no = {p.farmer_id for p in left_out}
        q = s.query(db.Plot)
        plots = (q if pump == "all" else q.filter(db.Plot.pump_id == pump)).all()
        pumps = s.query(db.Pump).all()
        sellers = s.query(db.Seller).all()
        bookings = {b.plot_id: b for b in s.query(db.Booking).filter(db.Booking.day == state.get_state().day).all()}
        feats, no_place = [], set(state.get_state().no_place)
        for p in plots:
            f = farmers[p.farmer_id]
            b = bookings.get(p.id)
            feats.append({"type": "Feature", "geometry": p.geojson, "properties": {
                "plot_id": p.id, "pump_id": p.pump_id, "farmer_id": f.id, "farmer": f.display_name, "tenant": f.tenant, "owner": f.owner,
                "crop": p.crop, "stage": p.stage, "area_ha": p.area_ha, "need_m3": p.need_m3,
                "need_by": p.need_by, "told_no": p.id in no_place, "finish_by": b.finish_by if b else None,
                "booking": b.status if b else None, "slot": f"{b.slot_start}-{b.slot_end}" if b and b.slot_start else None,
                "language": f.language}})
        return {
            "plots": {"type": "FeatureCollection", "features": feats},
            "pumps": [{"id": x.id, "name": x.name, "lon": x.lon, "lat": x.lat, "kwp": x.kwp, "operator": x.operator}
                      for x in pumps],
            "sellers": [{"id": x.id, "name": x.display_name, "kind": x.kind, "lon": x.lon, "lat": x.lat,
                         "rate_rs_per_h": x.rate_rs_per_h} for x in sellers],
            "refused": left_out[0].farmer_id if left_out else None,  # the smallest field that hears no today
            "farmers": [{"id": f.id, "name": f.display_name, "tenant": f.tenant, "owner": f.owner,
                         "language": f.language, "told_no": f.id in told_no} for f in farmers.values()],
            "label": "SIMULATED village on REAL weather",
        }


@app.get("/api/bookings")
def bookings(day: str | None = None) -> list[dict]:
    """The bookings of a day. `slot_start` to `slot_end` is the whole time of a booking, with the hours that already ran;
    `ahead` is what is left of it from now on, and `times` is every time its farmer was told, the first one first."""
    st = state.get_state()
    d = day or st.day
    with db.session() as s:
        fs = {f.id: f for f in s.query(db.Farmer).all()}
        ps = {p.id: p for p in s.query(db.Plot).all()}
        pumps = {p.id: p for p in s.query(db.Pump).all()}
        run = (st.edge.status()["run"] or {}) if d == st.day else {}
        out = []
        for b in s.query(db.Booking).filter(db.Booking.day == d).order_by(db.Booking.slot_start).all():
            f, p = fs.get(b.farmer_id), ps.get(b.plot_id)
            out.append({"id": b.id, "pump_id": b.pump_id, "farmer_id": b.farmer_id, "farmer": f.display_name if f else b.farmer_id,
                        "tenant": bool(f and f.tenant), "language": f.language if f else "hi",
                        "crop": p.crop if p else None, "slot_start": b.slot_start, "slot_end": b.slot_end,
                        "ahead": st.time_ahead(b.id) if d == st.day and b.pump_id == st.pump_id else None,
                        "times": st.times.get(b.id, []) if d == st.day else [],
                        "m3": b.m3_requested, "price_rs": b.price_rs,
                        "m3_delivered": round(run["m3"] if run.get("booking_id") == b.id else b.m3_delivered, 1),
                        "running": run.get("booking_id") == b.id,
                        "status": b.status, "paid": b.paid, "channel": b.channel, "booked_by": b.booked_by, "finish_by": b.finish_by, "terms": b.terms,
                        "kattha": in_kattha(m3_per_kattha(p, b.m3_requested), b.m3_requested)[0] if p else None,
                        "place": _place(p, pumps.get(b.pump_id)) if p else None})
        return out


def _place(p: db.Plot, pump: db.Pump | None) -> dict | None:
    """Where the field lies, as the person at the pump would show it: so many steps to the east. Two farmers can share a name,
    two fields never share a place."""
    if pump is None:
        return None
    east, north = (p.lon - pump.lon) * 111_320 * math.cos(math.radians(pump.lat)), (p.lat - pump.lat) * 111_320
    way = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")[round(math.degrees(math.atan2(east, north)) / 45) % 8]
    return {"m": int(round(math.hypot(east, north), -1)), "way": way}


@app.get("/api/issues")
def issues(owner: bool = False) -> list[dict]:
    """Complaints for the operator, or those for the pump's owner: water that was paid and did not reach the field, which the
    operator sees too, and extra money that was asked for, which only the owner sees."""
    with db.session() as s:
        q = s.query(db.Issue).filter(db.Issue.kind.in_(("overcharge", "short_water")) if owner else db.Issue.kind != "overcharge")
        names = {f.id: f.display_name for f in s.query(db.Farmer)}
        return [{"id": i.id, "farmer_id": i.farmer_id, "farmer": names.get(i.farmer_id), "booking_id": i.booking_id, "kind": i.kind, "note": i.note, "status": i.status,
                 "ask": i.ask, "at": i.created_at.isoformat()} for i in q.order_by(db.Issue.id.desc()).limit(30).all()]


@app.get("/api/farmers/{farmer_id}")
def farmer(farmer_id: str) -> dict:
    from .agents.runtime import recall
    with db.session() as s:
        f = s.get(db.Farmer, farmer_id)
        if f is None:
            raise HTTPException(404, "no such farmer")
        plots = s.query(db.Plot).filter(db.Plot.farmer_id == farmer_id).all()
        bs = s.query(db.Booking).filter(db.Booking.farmer_id == farmer_id).all()
        return {"id": f.id, "name": f.display_name, "tenant": f.tenant, "language": f.language,
                "plots": [{"id": p.id, "crop": p.crop, "stage": p.stage, "area_ha": p.area_ha, "need_m3": p.need_m3}
                          for p in plots],
                "bookings": [{"id": b.id, "slot": [b.slot_start, b.slot_end], "m3": b.m3_requested,
                              "status": b.status, "paid": b.paid} for b in bs],
                "memory": recall(farmer_id)}


# ---------------------------------------------------------------------------
# Demo control
# ---------------------------------------------------------------------------

class AdvanceIn(BaseModel):
    minutes: Number = 10


class RunToIn(BaseModel):
    hhmm: TimeOfDay = Field(examples=["13:45"])


class AutoplayIn(BaseModel):
    on: bool = True
    speed: Number = 60.0  # simulated minutes per real minute... per 30 s tick scaled below


@app.get("/api/village/mine")
def my_village() -> dict:
    """Which village this visitor is in, and how many screens are watching it."""
    code = villages.current()
    st = state.get_state()
    return {"code": code, "private": code is not None, "clock": st.clock.strftime("%H:%M"),
            "screens": len(st.bus.subscribers), "phones": len(st.joined)}


class JoinIn(BaseModel):
    device: str = Field(pattern=r"^[a-z0-9]{6,16}$")
    language: Literal["en", "hi", "mai", "bho"] = "en"


@app.post("/api/village/join")
def join_village(inp: JoinIn) -> dict:
    """Give a visitor's phone one farmer to play: somebody on pump P1 whose crop needs water and who has not booked."""
    st = state.get_state()
    with st.lock, db.session() as s:
        fid = st.joined.get(inp.device)
        if fid is None:
            busy = {b.farmer_id for b in s.query(db.Booking).filter(db.Booking.day == st.day).all()} | set(st.joined.values())
            free = [p for p in s.query(db.Plot).filter(db.Plot.pump_id == st.pump_id, db.Plot.need_m3 > 8)
                    .order_by(db.Plot.need_m3).all() if p.farmer_id not in busy and p.id not in st.no_place]
            if not free:
                raise HTTPException(409, "every farmer who needs water today is taken; press Reset on the main screen")
            fid = st.joined[inp.device] = free[0].farmer_id
            new = True
        else:
            new = False
        f = s.get(db.Farmer, fid)
        if villages.current() is not None and f.language != inp.language:
            f.language = inp.language
            s.commit()
        p = s.query(db.Plot).filter(db.Plot.farmer_id == fid).order_by(db.Plot.need_m3.desc()).first()
        out = {"farmer_id": fid, "name": f.display_name, "tenant": f.tenant, "language": f.language, "crop": p.crop,
               "stage": p.stage, "area_ha": p.area_ha, "need_m3": p.need_m3, "phones": len(st.joined),
               "token": farmer_token(fid)}
    if new:
        st.bus.publish(st.clock.isoformat(), "joined", {"farmer_id": fid, "name": out["name"], "phones": out["phones"]})
    return out


@app.post("/api/demo/reset", dependencies=[Depends(at_the_pump)])
def demo_reset(reseed: bool = False, role: str = Depends(role_from)) -> dict:
    code = villages.current()
    if reseed and code is None and role != "operator":  # also while private villages are not available
        raise HTTPException(401, "building the demo data again needs the operator token")
    if code is not None:
        state.get_state().autoplay = False
        with villages.moving_clock(code):
            st = villages.reset(code).state
        assert st is not None
        return st.snapshot()
    state.get_state().autoplay = False
    with villages.moving_clock(None):
        if reseed:
            from .seed import seed
            seed(verbose=False)
        else:
            from .seed import restore_snapshot
            restore_snapshot()
        st = state.reset_state()
    from .agents import runtime
    runtime.forget(None)
    return st.snapshot()


@app.post("/api/demo/advance", dependencies=[Depends(at_the_pump)])
def demo_advance(inp: AdvanceIn) -> dict:
    with villages.moving_clock(villages.current()):
        st = state.get_state()
        _move(st, min(inp.minutes, 720.0))
    return st.snapshot()


@app.post("/api/demo/run_to", dependencies=[Depends(at_the_pump)])
def demo_run_to(inp: RunToIn) -> dict:
    with villages.moving_clock(villages.current()):
        st = state.get_state()
        _move(st, (datetime.fromisoformat(f"{st.day}T{inp.hhmm}") - st.clock).total_seconds() / 60)
    return st.snapshot()


@app.post("/api/demo/next-morning", dependencies=[Depends(at_the_pump)])
def demo_next_morning() -> dict:
    """What is left of this day runs, and the next one begins at six. The demo has seven days."""
    with villages.moving_clock(villages.current()):
        st = state.get_state()
        st.autoplay = False
        try:
            morning.next_morning(st)
        except morning.LastDay as e:
            raise HTTPException(409, str(e)) from e
    return st.snapshot()


@app.post("/api/demo/autoplay", dependencies=[Depends(at_the_pump)])
def demo_autoplay(inp: AutoplayIn) -> dict:
    st = state.get_state()
    st.autoplay, st.speed = inp.on, max(1.0, min(inp.speed, 600.0))
    return {"on": st.autoplay, "speed": st.speed}


MAX_SCREENS = 1000  # event streams open at once over all villages
KEEPALIVE_S = 15.0
_screens: set[state.Subscriber] = set()


@app.get("/api/events")
async def events(request: Request):
    if len(_screens) >= MAX_SCREENS:
        raise guard.Busy("too many screens are open right now; please try again in a moment")
    bus = (await asyncio.to_thread(state.get_state)).bus  # kept across a reset
    me = state.Subscriber(asyncio.get_running_loop())

    async def gen():
        # Subscribed only once the stream runs: a visitor who left before that never leaves anything behind.
        _screens.add(me)
        with bus.lock:
            bus.subscribers.append(me)
        try:
            yield "retry: 2000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    await asyncio.wait_for(me.wake.wait(), timeout=KEEPALIVE_S)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                for ev in me.drain():
                    if ev.kind == villages.CLOSED:
                        return
                    yield f"event: {ev.kind}\ndata: {json.dumps({'ts': ev.ts, **ev.data}, default=str)}\n\n"
                await asyncio.sleep(0.1)  # while the clock runs fast, send telemetry at most ten times a second
        finally:
            _screens.discard(me)
            with bus.lock:
                if me in bus.subscribers:
                    bus.subscribers.remove(me)

    # no-transform: a proxy that compresses the stream would hold events back until its buffer fills
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


@app.get("/api/events/recent")
def events_recent(kind: str | None = None, limit: Annotated[int, Query(ge=1, le=2000)] = 100) -> list[dict]:
    """Events of the day so far, oldest first. Telemetry only when asked for by kind."""
    bus = state.get_state().bus
    with bus.lock:
        evs = list(bus.telemetry if kind == "telemetry" else bus.log)
    evs = [e for e in evs if kind is None or e.kind == kind]
    return [{"ts": e.ts, **e.data, "kind": e.kind} for e in evs[-limit:]]


# ---------------------------------------------------------------------------
# Channels
# ---------------------------------------------------------------------------

class MissedCallIn(BaseModel):
    farmer_id: Id


class SayIn(BaseModel):
    session_id: Id
    text: Text | None = None
    dtmf: Text | None = None


class WaIn(BaseModel):
    farmer_id: Id
    text: Text | None = None
    voice_note: Text | None = None


class UssdPress(BaseModel):
    session_id: Id
    key: Text


@app.post("/api/channels/ivr/missed_call")
def ivr_missed(inp: MissedCallIn) -> dict:
    return phones().ivr.missed_call(_known_farmer(inp.farmer_id))


@app.post("/api/channels/ivr/say")
def ivr_say(inp: SayIn) -> dict:
    ivr = phones().ivr
    if inp.session_id not in ivr.calls:
        raise HTTPException(404, "This call has ended, because the demo day began again. Give a missed call once more.")
    return ivr.farmer_says(inp.session_id, inp.text, inp.dtmf)


class HearIn(BaseModel):
    session_id: Id
    audio_b64: Annotated[str, Field(min_length=1, max_length=MAX_AUDIO * 4 // 3 + 4)]
    mime: Annotated[str, Field(pattern=r"^audio/[a-z0-9.+-]{2,20}(;.{0,60})?$")] = "audio/wav"


def _voice() -> Sarvam:
    if VOICE is None:
        raise HTTPException(503, "Calls have no voice here: SARVAM_API_KEY is not set.")
    return VOICE


@app.exception_handler(SpeechError)
async def _speech_error(_: Request, e: Exception) -> Response:
    return JSONResponse({"detail": str(e)}, 503)


@app.get("/api/voice")
def voice_status() -> dict:
    """Whether a call can be spoken, and what is wrong when it cannot."""
    return {"on": VOICE is not None, "engine": "Sarvam AI" if VOICE else None, "trouble": VOICE.trouble if VOICE else None}


@app.post("/api/channels/ivr/hear")
def ivr_hear(inp: HearIn) -> dict:
    """The farmer answers by voice: the recording becomes text and goes the same way as a typed answer. Silence is no answer
    and no turn of the call; `heard` is then empty."""
    ivr = phones().ivr
    cs = ivr.calls.get(inp.session_id)
    if cs is None:
        raise HTTPException(404, "This call has ended, because the demo day began again. Give a missed call once more.")
    if not cs.open:  # nothing to hear, and nothing to pay for
        return {**ivr.farmer_says(inp.session_id), "heard": ""}
    try:
        audio = base64.b64decode(inp.audio_b64, validate=True)
    except binascii.Error as e:
        raise HTTPException(400, "the recording is not valid base64") from e
    spoken_in = next((t["language"] for t in reversed(cs.transcript.turns) if t.get("language")), "hi")
    heard = _voice().hear(audio, inp.mime, spoken_in)[:500]
    if not any(ch.isalnum() for ch in heard):
        return {"session_id": inp.session_id, "heard": "", "reply": "", "closed": False, "transcript": cs.transcript.turns}
    return {**ivr.farmer_says(inp.session_id, heard), "heard": heard}


def _sound(text: str, language: str) -> Response:
    return Response(_voice().speak(text, language), media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=3600"})


@app.get("/api/channels/ivr/{session_id}/voice/{turn}")
def ivr_voice(session_id: Id, turn: int) -> Response:
    """A line of Saathi's as sound. Only what was said on a call is ever spoken, so nobody can spend the credits on other texts."""
    cs = phones().ivr.calls.get(session_id)
    turns = cs.transcript.turns if cs else []
    if not 0 <= turn < len(turns) or turns[turn]["who"] != "saathi" or not turns[turn]["text"]:
        raise HTTPException(404, "no such line on this call")
    return _sound(turns[turn]["text"], turns[turn].get("language") or "hi")


@app.get("/api/channels/callbacks/voice")
def callback_voice(farmer_id: Id, at: TimeOfDay) -> Response:
    """The call Saathi makes when a time moves, as sound."""
    c = next((c for c in reversed(state.get_state().callbacks) if c["farmer_id"] == farmer_id and c["at"] == at), None)
    if c is None:
        raise HTTPException(404, "no such call")
    return _sound(c["text"], c["language"])


@app.post("/api/channels/whatsapp")
def wa(inp: WaIn) -> dict:
    return phones().wa.receive(_known_farmer(inp.farmer_id), inp.text, inp.voice_note)


@app.post("/api/channels/ussd/dial")
def ussd_dial(inp: MissedCallIn) -> dict:
    return phones().ussd.dial(_known_farmer(inp.farmer_id))


@app.post("/api/channels/ussd/press")
def ussd_press(inp: UssdPress) -> dict:
    ussd = phones().ussd
    if inp.session_id not in ussd.sessions:
        raise HTTPException(404, "no such session; dial again")
    return ussd.press(inp.session_id, inp.key)


@app.get("/api/channels/callbacks")
def callbacks() -> list[dict]:
    return state.get_state().callbacks


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

class AgentIn(BaseModel):
    text: Text
    session_id: Id = "web"
    farmer_id: Id | None = None
    step: int = Field(0, ge=0, le=100)
    observation: Text = ""


@app.post("/api/agents/saathi")
def agent_saathi(inp: AgentIn) -> dict:
    if not inp.farmer_id:
        raise HTTPException(400, "farmer_id required")
    return saathi.handle(inp.session_id, _known_farmer(inp.farmer_id), inp.text, channel="web")


@app.post("/api/agents/copilot")
def agent_copilot(inp: AgentIn) -> dict:
    return operator.copilot(inp.session_id, inp.text, inp.step, inp.observation)


@app.post("/api/agents/planner")
def agent_planner(inp: AgentIn) -> dict:
    return operator.planner(inp.text)


@app.post("/api/agents/auditor")
def agent_auditor(inp: AgentIn) -> dict:
    return operator.auditor(inp.text)


@app.post("/api/agents/hisaab")
def agent_hisaab(inp: AgentIn) -> dict:
    from .agents import runtime
    run = runtime.Run("hisaab", "web", "funder", "rules", inp.text, "en")
    r = hisaab_agent.answer(inp.text)
    run._record("hisaab_ask", {"question": inp.text}, {k: v for k, v in r.items() if k != "rows"}, False, None,
                None, 0.0)
    return {**run.finish(r["answer"]), **r}


@app.get("/api/tools")
def list_tools() -> list[dict]:
    return tools.describe()


NO_SUCH_FAULT = "no such drive fault; see /api/drive/faults"


class ToolIn(BaseModel):
    args: dict[str, Any] = {}
    confirm: bool = False


def _check_args(t: tools.Tool, args: dict[str, Any]) -> None:
    """Refuse arguments no tool could use, with a sentence that says why."""
    from sinchai_devices import altivar_map as M

    why = guard.odd_value(args)
    if why:
        raise HTTPException(400, why)
    try:
        t.input_model.model_validate(args)
        for k in ("from_hhmm", "to_hhmm"):
            if k in args:
                guard.time_of_day(args[k])
        for k in ("from_date", "to_date"):
            if args.get(k) is not None:
                guard.day(args[k])
    except ValidationError as e:
        raise HTTPException(422, guard.plain(e)) from e
    except ValueError as e:
        raise HTTPException(422, f"{k}: {e}") from e
    if args.get("farmer_id") is not None:
        _known_farmer(args["farmer_id"])
    elif t.name == "check_schemes":
        raise HTTPException(400, "farmer_id is needed")
    if args.get("pump_id") is not None:
        _known_pump(args["pump_id"])
    if t.name == "inject_fault" and args.get("fault", "OHF") not in M.faults():
        raise HTTPException(400, NO_SUCH_FAULT)


@app.post("/api/tools/{name}")
def call_tool(name: str, inp: ToolIn, role: str = Depends(role_from), me: str | None = Depends(caller)) -> dict:
    t = tools.REGISTRY.get(name)
    if t is None:
        raise HTTPException(404, "unknown tool")
    if role != "operator" and "farmer" not in t.roles:
        raise HTTPException(401, "operator token required for this tool")
    _check_args(t, inp.args)
    ctx = tools.ToolContext(role="operator" if role == "operator" else "farmer",
                            user_ref=me or inp.args.get("farmer_id"), channel="api")
    if t.confirm and not inp.confirm:
        return {"needs_confirmation": True, "tool": name, "args": inp.args}
    if t.confirm and role != "operator" and me is None and villages.current() is None:
        # In a visitor's own village all farmers are the visitor's to play. In the shared one a name is not enough.
        raise HTTPException(401, "show who you are: send the farmer token from /api/village/join, or the operator token")
    from .agents import runtime
    run = runtime.Run("api", "api", ctx.user_ref, "direct", f"{name} {json.dumps(inp.args)}", "en")
    r = run.call(name, inp.args, ctx, confirmed=True if t.confirm else None)
    run.finish(json.dumps(r, default=str, ensure_ascii=False)[:500], "error" if "error" in r else "ok")
    if "error" in r:
        raise HTTPException(400, r["error"])
    return r


# ---------------------------------------------------------------------------
# Drive (Schneider Altivar Solar, simulated in the demo)
# ---------------------------------------------------------------------------

class FaultIn(BaseModel):
    fault: str = "OHF"


class DryIn(BaseModel):
    on: bool = True


@app.get("/api/drive")
def drive() -> dict:
    st = state.get_state()
    t = st.edge.drive.read_telemetry()
    from sinchai_devices import altivar_map as M
    return {**t.model_dump(), "pv_kw_available": round(st.pv_now(), 3), "extras": st.model.ui_extras(),
            "label": "Schneider Altivar Solar - simulated", "unverified_registers": M.unverified(),
            "meter": {"k": st.edge.meter.k, "k_rse": st.edge.meter.k_rse},
            "held": st.edge.held, "tripped": st.edge.tripped,
            "stood_since": st.stood_since.strftime("%H:%M") if st.stood_since else None, "note": st.machine_note}


@app.get("/api/drive/calibration")
def drive_calibration() -> dict:
    """Drive-as-meter curve: estimated flow vs power, and a simulated flow-meter calibration set."""
    import numpy as np
    from sinchai_devices.physics import default_pump
    pm = default_pump()
    p = np.linspace(0, pm.rated_kw, 40)
    rng = np.random.default_rng(3)
    pts = []
    for kw in np.linspace(pm.p_cutoff_kw + 0.3, pm.rated_kw, 14):
        q = float(pm.flow_for_power(kw))
        pts.append({"kw": round(float(kw), 3), "estimate_m3h": round(q, 2),
                    "meter_m3h": round(q * 0.95 * (1 + rng.normal(0, 0.03)), 2)})
    est = np.array([x["estimate_m3h"] for x in pts])
    met = np.array([x["meter_m3h"] for x in pts])
    k = float(est @ met / (est @ est))
    return {"curve": [{"kw": round(float(a), 3), "m3h": round(float(pm.flow_for_power(a)), 2)} for a in p],
            "calibration_points": pts, "k": round(k, 4), "cutoff_kw": round(pm.p_cutoff_kw, 3),
            "label": "Pump curve model; calibration points SIMULATED (the demo's water meter is simulated too)"}


@app.get("/api/drive/faults")
def drive_faults() -> list[dict]:
    from sinchai_devices import altivar_map as M
    return [{"mnemonic": f.mnemonic, "name": f.name, "lft": f.lft_value, "description": f.description,
             "verified": f.verified} for f in M.faults().values()]


@app.get("/api/drive/registers")
def drive_registers() -> list[dict]:
    from sinchai_devices import altivar_map as M
    return [{"mnemonic": r.mnemonic, "address": r.address, "scale": r.scale, "unit": r.unit, "verified": r.verified,
             "description": r.description[:160]} for r in M.registers().values()]


@app.post("/api/drive/fault", dependencies=[Depends(at_the_pump)])
def drive_fault(inp: FaultIn) -> dict:
    from sinchai_devices import altivar_map as M
    if inp.fault not in M.faults():
        raise HTTPException(400, NO_SUCH_FAULT)
    st = state.get_state()
    st.model.inject_fault(inp.fault)
    st.bus.publish(st.clock.isoformat(), "edge", {"type": "drive_fault", "fault": inp.fault, "injected": True})
    return drive()


@app.post("/api/drive/dry_run", dependencies=[Depends(at_the_pump)])
def drive_dry(inp: DryIn) -> dict:
    state.get_state().model.set_dry_run(inp.on)
    return drive()


@app.post("/api/drive/stop", dependencies=[Depends(at_the_pump)])
def drive_stop() -> dict:
    """Somebody at the pump presses stop. It holds, for every farmer and through a power cut, until /api/drive/reset."""
    state.get_state().stop_machine()
    return drive()


@app.post("/api/drive/reset", dependencies=[Depends(at_the_pump)])
def drive_reset() -> dict:
    """The cause is fixed: clear the fault or the stop and plan the rest of the day again."""
    state.get_state().start_again()
    return drive()


# ---------------------------------------------------------------------------
# The bench: a real small pump that plays pump P1 (docs/bench.md). There is one table for all villages, so a visitor
# is not its operator, not even in a village of their own. Anybody may press stop.
# ---------------------------------------------------------------------------

class BenchIn(BaseModel):
    booking_id: Id | None = None  # None = a test run without a booking
    wait_min: int = Field(1, ge=1, le=30)
    minutes: int = Field(2, ge=1, le=30)
    ask_code: bool = False  # the pump stays off until the farmer's code is typed on its keypad


@app.exception_handler(Refused)
async def _bench_refused(_: Request, e: Exception) -> Response:
    return JSONResponse({"detail": str(e)}, 409)


@app.get("/api/bench")
def bench_status() -> dict:
    return BENCH.status()


@app.post("/api/bench/send", dependencies=[Depends(require_operator)])
def bench_send(inp: BenchIn) -> dict:
    return BENCH.send(inp.booking_id, inp.wait_min, inp.minutes, inp.ask_code)


@app.post("/api/bench/cancel", dependencies=[Depends(require_operator)])
def bench_cancel() -> dict:
    return BENCH.cancel()


@app.post("/api/bench/stop")
def bench_stop() -> dict:
    """Stopping is always allowed."""
    return BENCH.stop()


@app.post("/api/bench/reset", dependencies=[Depends(require_operator)])
def bench_reset() -> dict:
    return BENCH.reset()


# The same table with Harsh's own sketches on it: a person starts the pump at the keypad, the app listens and keeps the evidence.
class UsbLinkIn(BaseModel):
    booking_id: Id


class UsbCloseIn(BaseModel):
    water_seen: bool
    b_log: str = Field("", max_length=20_000)  # what board B printed, copied from its own monitor
    note: str = Field("", max_length=500)


class UsbBringIn(BaseModel):
    booking_id: Id
    text: str = Field(..., max_length=6_000_000)  # the .jsonl file of Kit/bridge.py


class UsbDryIn(BaseModel):
    dry: bool


@app.get("/api/bench/usb")
def usb_status() -> dict:
    return USB.status()


@app.post("/api/bench/usb/link", dependencies=[Depends(require_operator)])
def usb_link(inp: UsbLinkIn) -> dict:
    return USB.link(inp.booking_id)


@app.post("/api/bench/usb/close", dependencies=[Depends(require_operator)])
def usb_close(inp: UsbCloseIn) -> dict:
    return USB.close(inp.water_seen, inp.b_log, inp.note)


@app.post("/api/bench/usb/bring", dependencies=[Depends(require_operator)])
def usb_bring(inp: UsbBringIn) -> dict:
    return USB.bring(inp.booking_id, inp.text)


@app.post("/api/bench/usb/dry", dependencies=[Depends(require_operator)])
def usb_dry(inp: UsbDryIn) -> dict:
    return USB.dry(inp.dry)


class ChangeoverIn(BaseModel):
    to: Id = "mill"
    start: Id = "pump"
    fault: Literal["stuck_closed", "fails_to_close"] | None = None


@app.get("/api/drive/changeover")
def drive_changeover() -> dict:
    """How one drive runs the pump, mill and chaff cutter: wiring, the switching sequence, and today's count."""
    from sinchai_devices import altivar_map as M
    from sinchai_devices.changeover import DC_SIDE, LOADS, STEPS, changeovers
    snap = state.get_state().snapshot()
    actions = [s["action"] for s in snap["slots"]]
    regs = M.registers()
    return {
        "loads": LOADS, "dc_side": DC_SIDE,
        "steps": [{"key": k, "label": a, "check": b, "ref": c} for k, a, b, c in STEPS],
        "registers": [{"mnemonic": m, "address": regs[m].address, "description": regs[m].description}
                      for m in ("CHM", "CNF1", "CNF2", "CNFS")],
        "today": {"day": snap["day"], "changeovers": changeovers(actions), "actions": actions},
        "label": "Sequence and wiring as designed; run on the simulated drive. Not yet run on hardware.",
    }


@app.post("/api/drive/changeover")
def drive_changeover_run(inp: ChangeoverIn) -> dict:
    """Run one changeover on a separate simulated drive (the live pump is not touched) and return the step log."""
    from sinchai_devices.adapter import InProcessAltivar
    from sinchai_devices.altivar_model import AltivarModel
    from sinchai_devices.changeover import LOADS, Changeover, SimContactors
    if inp.to not in LOADS or inp.start not in LOADS or inp.to == inp.start:
        raise HTTPException(400, "pick two different loads among pump, mill, chaff")
    clock = [0.0]
    model = AltivarModel(clock=lambda: clock[0], pv_kw=lambda t: 4.5)
    drv = InProcessAltivar(model)
    k = SimContactors(closed={v["contactor"]: n == inp.start for n, v in LOADS.items()})
    if LOADS[inp.start]["config"]:
        Changeover(drv, SimContactors()).run(inp.start, clock)  # bring the sandbox up on the starting motor
    else:
        drv.start(50)
    for _ in range(150):
        clock[0] += 0.1
        drv.read_telemetry()
    if inp.fault == "stuck_closed":
        k.stuck_closed = LOADS[inp.start]["contactor"]
    elif inp.fault == "fails_to_close":
        k.fails_to_close = LOADS[inp.to]["contactor"]
    c = Changeover(drv, k, current=inp.start)
    log = c.run(inp.to, clock)
    return {"log": log, "ok": c.failed is None, "contactors": k.closed, "config": model.config,
            "seconds": log[-1]["t"] if log else 0, "label": "Simulated drive, 4.5 kW of sun"}


@app.get("/api/retrofit")
def retrofit() -> dict:
    """What SinchaiSlot can do on an Altivar Solar drive vs the Edge kit on another vendor's controller."""
    from sinchai_devices.edge_kit import CAPABILITIES
    return {"rows": [{"what": a, "altivar": b, "kit": c} for a, b, c in CAPABILITIES]}


# ---------------------------------------------------------------------------
# Rasid ledger
# ---------------------------------------------------------------------------

@app.get("/api/ledger")
def ledger(limit: Annotated[int, Query(ge=0, le=10_000)] = 50, offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
           kind: str | None = None) -> dict:
    limit = max(1, min(limit, 500))
    with db.session() as s:
        q = s.query(db.LedgerRow)
        if kind:
            q = q.filter(db.LedgerRow.kind == kind)
        total = q.count()
        rows = q.order_by(db.LedgerRow.seq.desc()).offset(offset).limit(limit).all()
        return {"total": total, "rows": [ledger_service.row_to_dict(r) for r in rows],
                "summary": tools.call("ledger_summary", {}, tools.ToolContext())}


@app.get("/api/ledger/verify")
def ledger_verify(count: Annotated[int | None, Query(ge=1, le=10**9)] = None,
                  hash: Annotated[str | None, Query(max_length=64)] = None) -> dict:  # noqa: A002 - the name in the URL
    """Every receipt, field by field. With `count` and `hash`, a head noted earlier, also whether it is still there."""
    with db.session() as s:
        return ledger_service.verify(s, count, hash)


@app.get("/api/ledger/head")
def ledger_head() -> dict:
    """The end of the ledger: note it, and ask /api/ledger/verify?count=&hash= later."""
    with db.session() as s:
        return {**ledger_service.public_head(s), "alg": "HMAC-SHA256 over '<receipt_id>|<hash>'", "who_can_check": WHO_CAN_CHECK,
                "public_key_in_use": S.public_ledger_key}


WHO_CAN_CHECK = (
    "The key of the seal stays on the server, so only we, or an auditor we give the key to, can check the seal. "
    "Anyone can check the ledger without it: note this count and hash and ask for them again later. If a receipt up to this "
    "one was changed, deleted or moved in between, they no longer match.")


class TamperIn(BaseModel):
    receipt_id: Id
    field: Id
    value: Any = None


def _own_ledger_only() -> None:
    if villages.current() is None:
        raise HTTPException(403, "the shared ledger cannot be edited; this works in your own village only (X-Village header)")


@app.post("/api/ledger/tamper")
def ledger_tamper(inp: TamperIn) -> dict:
    """Try to cheat: change one field of one receipt in your own village's database, past the ledger."""
    _own_ledger_only()
    why = guard.odd_value(inp.value)
    if why:
        raise HTTPException(400, why)
    with db.session() as s:
        try:
            return ledger_service.tamper(s, inp.receipt_id, inp.field, inp.value)
        except ledger_service.BadEdit as e:
            raise HTTPException(400, str(e)) from e
        except KeyError as e:
            raise HTTPException(404, "no such receipt") from e


@app.post("/api/ledger/restore")
def ledger_restore() -> dict:
    """Undo every edit made with /api/ledger/tamper in this village."""
    _own_ledger_only()
    with db.session() as s:
        n = ledger_service.restore(s)
        return {"restored": n, "verify": ledger_service.verify(s)}


@app.get("/api/ledger/audit")
def ledger_audit() -> dict:
    return tools.call("audit_ledger", {}, tools.ToolContext())


@app.get("/api/ledger/export.csv")
def ledger_csv() -> Response:
    with db.session() as s:
        return Response(to_csv(ledger_service.receipts(s)), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=rasid-ledger.csv"})


@app.get("/api/ledger/report.pdf")
def ledger_pdf() -> Response:
    import tempfile
    from pathlib import Path
    with db.session() as s, tempfile.TemporaryDirectory() as d:
        v = ledger_service.verify(s)
        p = write_pdf(ledger_service.receipts(s), Path(d) / "report.pdf", checked=(v["ok"], v["checked"], v["n_problems"]),
                      label=ledger_service.village_label(s))
        return Response(p.read_bytes(), media_type="application/pdf",
                        headers={"Content-Disposition": "attachment; filename=rasid-funder-report.pdf"})


# ---------------------------------------------------------------------------
# Cluster, Pump Passport, soil card
# ---------------------------------------------------------------------------

def _tool(name: str, args: dict | None = None) -> dict:
    try:
        return tools.call(name, args or {}, tools.ToolContext(role="system"))
    except ValidationError as e:
        raise HTTPException(400, guard.plain(e)) from e
    except (tools.ToolError, ValueError) as e:
        raise HTTPException(400, str(e)[:300]) from e


@app.get("/api/cluster")
def cluster_view() -> dict:
    return _tool("cluster_overview")


@app.get("/api/cluster/suggest")
def cluster_suggest(pump: str | None = None) -> dict:
    if pump is not None:
        _known_pump(pump)
    return _tool("suggest_transfers", {"pump_id": pump})


@app.get("/api/cluster/transfer_options/{booking_id}")
def cluster_transfer_options(booking_id: str) -> dict:
    return _tool("transfer_options", {"booking_id": booking_id})


@app.get("/api/cluster/recharge")
def cluster_recharge(pump: str | None = None, share: Number = 1.0) -> dict:
    if pump is not None:
        _known_pump(pump)
    return _tool("recharge_plan", {"pump_id": pump, "offset_share": share})


@app.get("/api/pumps/{pump_id}/passport")
def pump_passport(pump_id: str) -> dict:
    return _tool("pump_passport", {"pump_id": _known_pump(pump_id)})


@app.get("/api/pumps/{pump_id}/passport.pdf")
def pump_passport_pdf(pump_id: str) -> Response:
    import tempfile
    from pathlib import Path

    from sinchai_rasid.passport import write_pdf as passport_pdf
    pp = _tool("pump_passport", {"pump_id": _known_pump(pump_id)})
    with tempfile.TemporaryDirectory() as d:
        p = passport_pdf(pp, Path(d) / "passport.pdf")
        return Response(Path(p).read_bytes(), media_type="application/pdf",
                        headers={"Content-Disposition": f"attachment; filename=pump-passport-{pump_id}.pdf"})


class SoilReadIn(BaseModel):
    image_b64: str | None = None
    media_type: str = "image/png"
    sample: bool = False


@app.get("/api/soil-card/sample.png")
def soil_sample() -> Response:
    from .agents.soil_card import SAMPLE
    return Response(SAMPLE.read_bytes(), media_type="image/png")


@app.post("/api/soil-card/read")
def soil_read(inp: SoilReadIn) -> dict:
    import base64

    from .agents import soil_card
    if inp.sample:
        img = soil_card.SAMPLE.read_bytes()
    elif inp.image_b64:
        try:
            img = base64.b64decode(inp.image_b64.split(",")[-1], validate=False)
        except ValueError as e:
            raise HTTPException(400, "bad image") from e
        if len(img) > 6_000_000:
            raise HTTPException(413, "image too large")
    else:
        raise HTTPException(400, "send image_b64 or sample=true")
    if inp.media_type not in ("image/png", "image/jpeg", "image/webp"):
        raise HTTPException(415, "png, jpeg or webp only")
    return soil_card.read(img, inp.media_type)


@app.get("/api/ledger/claim")
def ledger_claim(from_date: date = date(2024, 1, 1), to_date: date = date(2024, 12, 31),
                 funder: Annotated[str, Query(max_length=200)] = "CSR funder") -> dict:
    pack = tools.call("claim_pack", {"funder": funder, "from_date": from_date.isoformat(), "to_date": to_date.isoformat()},
                      tools.ToolContext())
    with db.session() as s:
        return {**pack, "ledger_verified": ledger_service.verify(s)["ok"]}


# ---------------------------------------------------------------------------
# Agent traces
# ---------------------------------------------------------------------------

@app.get("/api/traces")
def traces(limit: Annotated[int, Query(ge=0, le=10_000)] = 50, agent: str | None = None) -> list[dict]:
    with db.session() as s:
        q = s.query(db.AgentRun)
        if agent:
            q = q.filter(db.AgentRun.agent == agent)
        runs = q.order_by(db.AgentRun.created_at.desc()).limit(max(1, min(limit, 200))).all()
        out = []
        for r in runs:
            calls = s.query(db.ToolCallRow).filter(db.ToolCallRow.run_id == r.id).order_by(db.ToolCallRow.id).all()
            out.append({"id": r.id, "agent": r.agent, "channel": r.channel, "user_ref": r.user_ref,
                        "provider": r.provider, "input": r.input_text, "output": r.output_text, "status": r.status,
                        "language": r.language, "latency_ms": round(r.latency_ms, 1), "at": r.created_at.isoformat(),
                        "tool_calls": [{"name": c.name, "args": c.args, "result": c.result, "confirm": c.needs_confirmation,
                                        "confirmed": c.confirmed, "error": c.error, "ms": round(c.latency_ms, 1)}
                                       for c in calls]})
        return out


_STORY: dict = {}


def _ramesh_offer() -> dict | None:
    """Saathi's offer to Ramesh on the untouched morning, rendered from the planner once."""
    from .agents import i18n
    from .agents.saathi import _offer_text

    day = morning.first_day()  # the story is about that morning, on whatever day a village stands
    if day not in _STORY and state.get_state().day == day:
        r = tools.call("find_slots", {"farmer_id": "H01"}, tools.ToolContext(role="system"))
        offer = None
        if r.get("available"):
            offer = {"mai": _offer_text("mai", r, "Ramesh"), "en": _offer_text("en", r, "Ramesh"),
                     "greet": i18n.say("greet", "mai", name=i18n.person("Ramesh", "mai")), "numbers": {k: r[k] for k in (
                         "need_m3", "expected_m3_p50", "carry_over_m3", "window_start", "window_end", "price_rs",
                         "other_pump_rs", "kattha", "today_kattha", "rest_kattha", "finish_by")}}
        _STORY[day] = offer
    return _STORY.get(day)


@app.get("/api/today")
def today_sky() -> dict:
    """Today's real sky over Pusa in cubic metres, and the forecasts of the last 30 days against the sun that came."""
    out = sky.latest()
    if out is None:
        raise HTTPException(404, "Today's forecast is not here yet. Please try again in a minute.")
    return out


@app.get("/api/story")
def story() -> dict:
    """Live content for the landing story: Saathi's real offer to Ramesh (rendered from the planner,
    cached), the latest plan-change callback if the day has run past the cloud, and the latest receipt."""
    st = state.get_state()
    offer = _ramesh_offer()
    with db.session() as s:
        last = s.query(db.LedgerRow).filter(db.LedgerRow.kind == "water").order_by(db.LedgerRow.seq.desc()).first()
        receipt = ledger_service.row_to_dict(last) if last else None
    rp = ROOT / "reports" / "story_replay.json"
    replay = json.loads(rp.read_text()) if rp.exists() else None
    day = morning.first_day()
    return {"day": day, "offer": offer, "callbacks": st.callbacks[-3:], "diffs": st.diffs[-1:],
            "receipt": receipt, "replay": replay if replay and replay.get("day") == day else None}


def _report(name: str) -> dict:
    """A result file from reports/. 404 with a plain sentence when it is missing or only half written."""
    def not_json(word: str) -> None:
        raise ValueError(f"{word} is not JSON")

    try:
        out = json.loads((ROOT / "reports" / f"{name}.json").read_text(), parse_constant=not_json)
    except FileNotFoundError as e:
        raise HTTPException(404, f"there is no {name} report here yet") from e
    except (OSError, ValueError) as e:
        log.warning("reports/%s.json cannot be read: %s", name, e)
        raise HTTPException(404, f"the {name} report cannot be read") from e
    if not isinstance(out, dict):
        raise HTTPException(404, f"the {name} report cannot be read")
    return out


@app.get("/api/evals")
def evals() -> dict:
    p = ROOT / "reports" / "evals.json"
    return _report("evals") if p.exists() else {"status": "run `make evals`"}


@app.get("/api/firmware")
def firmware() -> dict:
    """What the compiled ESP32 firmware did in the emulator against the simulated drive."""
    return _report("firmware")


@app.get("/api/pilot")
def pilot() -> dict:
    """What the first real pump should show in its first season, written down beforehand, and how many pumps a fair trial needs."""
    return _report("pilot")


@app.get("/api/design")
def design() -> dict:
    return _report("design")


@app.get("/api/doctor")
def doctor() -> dict:
    """Pump Doctor: measured accuracy, one example pump per fault, and the advice given for each cause."""
    from sinchai_devices.doctor import ADVICE
    return {**_report("doctor"), "advice": ADVICE}


@app.get("/api/scale")
def scale() -> dict:
    return _report("scale")


@app.get("/api/numbers")
def canonical_numbers() -> dict:
    """The canonical numbers (price, impact, fairness, business model), each with its source."""
    return _report("numbers")


@app.get("/api/budget")
def budget() -> dict:
    return tools.call("budget_status", {}, tools.ToolContext())


