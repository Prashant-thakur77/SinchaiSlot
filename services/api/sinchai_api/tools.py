"""Typed tool layer shared by every agent, the HTTP API and the MCP server.

Each tool has a Pydantic input model, the roles allowed to call it, and a `confirm` flag. A tool
with `confirm=True` spends money, water or energy: when an agent calls it, the runtime does not run
it but returns a confirmation request; it runs only after the farmer or operator says yes.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sinchai_edge.controller import unlock_code
from sinchai_jal.budget import awd_irrigate
from sinchai_planner.optimizer import Request, solve
from sinchai_rasid.audit import audit
from sinchai_rasid.reports import claim_pack, summarise
from sinchai_schemas import constants as C

from . import db, ledger_service, promise_live
from .bench_usb import USB
from .guard import plain
from .morning import OTHER_WATER
from .settings import settings
from .state import N_SLOTS, VillageState, get_state

Role = Literal["farmer", "operator", "funder", "planner", "system"]


@dataclass
class ToolContext:
    role: Role = "system"
    user_ref: str | None = None  # farmer id for farmer role
    channel: str = "api"
    language: str = "hi"


@dataclass
class Tool:
    name: str
    description: str
    input_model: type[BaseModel]
    fn: Callable[[ToolContext, Any], dict]
    roles: tuple[str, ...]
    confirm: bool = False

    def schema(self) -> dict:
        s = self.input_model.model_json_schema()
        s.pop("title", None)
        s["additionalProperties"] = False
        return s


REGISTRY: dict[str, Tool] = {}


def tool(name: str, description: str, roles: tuple[str, ...], confirm: bool = False):
    def deco(fn):
        model = fn.__annotations__["inp"]
        if isinstance(model, str):
            model = globals()[model]
        REGISTRY[name] = Tool(name, description, model, fn, roles, confirm)
        return fn
    return deco


class ToolError(Exception):
    pass


def call(name: str, args: dict, ctx: ToolContext) -> dict:
    t = REGISTRY.get(name)
    if t is None:
        raise ToolError(f"unknown tool {name}")
    if ctx.role != "system" and ctx.role not in t.roles:
        raise ToolError(f"role {ctx.role} may not call {name}")
    inp = t.input_model.model_validate(args)
    if ctx.role == "farmer" and hasattr(inp, "farmer_id"):
        # A farmer can only act on their own account, whatever the model or the message asks for.
        if getattr(inp, "farmer_id", None) not in (None, ctx.user_ref):
            raise ToolError("farmers can only act on their own bookings")
        inp.farmer_id = ctx.user_ref
    if ctx.role == "farmer" and (t.confirm or hasattr(inp, "booking_id")):
        if ctx.user_ref is None:
            raise ToolError("farmer_id is needed")
        if getattr(inp, "booking_id", None) is not None:
            _own_booking(ctx, inp.booking_id)
    return t.fn(ctx, inp)


# ===========================================================================
# Helpers
# ===========================================================================

MOST_M3 = 100_000.0  # nobody means more than this; the crop's need is the real cap


def _tariff(f: db.Farmer | None = None) -> float:
    """Rs per m3. The owner of the pump pays nothing for their own field, on the phone as on the receipts and in the comparison."""
    return 0.0 if f is not None and f.owner else C.get("sinchaislot_tariff_rs_per_m3")


def _diesel_rs_per_m3() -> float:
    return C.get("diesel_water_rs_per_hour") / C.get("diesel_pump_flow_m3h")


def _other_water(s, m3: float) -> dict:
    """What this much water costs from the cheapest other pump in reach; from diesel when no pump is on the list."""
    x = next(iter(promise_live.other_pumps(s)), None)
    return {"other_pump_rs": round(m3 * (promise_live.water_rs_per_m3(x) if x else _diesel_rs_per_m3()), 0), "other_pump": x.kind if x else "diesel"}


def _farmer_plot(s, farmer_id: str, plot_id: str | None) -> db.Plot:
    q = s.query(db.Plot).filter(db.Plot.farmer_id == farmer_id)
    if plot_id:
        q = q.filter(db.Plot.id == plot_id)
    p = q.order_by(db.Plot.need_m3.desc(), db.Plot.id).first()
    if p is None:
        raise ToolError("no plot found for this farmer")
    return p


def _open_booking(s, st: VillageState, plot_id: str) -> db.Booking | None:
    return s.query(db.Booking).filter(db.Booking.plot_id == plot_id, db.Booking.day == st.day,
                                      db.Booking.status.in_(db.OPEN)).first()


def _need_left(s, st: VillageState, p: db.Plot) -> float:
    """What the field still needs: the crop's need less what it got today, from this pump or another one."""
    got = sum(b.m3_delivered for b in s.query(db.Booking).filter(db.Booking.plot_id == p.id, db.Booking.day == st.day))
    other = s.get(db.Memory, (p.farmer_id, OTHER_WATER + p.id))
    return max(p.need_m3 - got - (float(other.value) if other else 0.0), 0.0)


def _booking_view(s, b: db.Booking) -> dict:
    return {"booking_id": b.id, "day": b.day, "slot_start": b.slot_start, "slot_end": b.slot_end,
            "m3": b.m3_requested, "m3_delivered": round(b.m3_delivered, 1), "price_rs": b.price_rs,
            "status": b.status, "paid": b.paid, "plot_id": b.plot_id, "finish_by": b.finish_by, "terms": b.terms}


RECENT_DAYS = 7  # as long after a watering, "it did not all come" is about that water


def last_water(farmer_id: str) -> dict | None:
    """The newest water this farmer paid for in the last days, and how much of it the meter counted, in kattha."""
    st = get_state()
    since = promise_live.day_name(-RECENT_DAYS, st.day)
    with db.session() as s:
        b = s.query(db.Booking).filter(db.Booking.farmer_id == farmer_id, db.Booking.paid.is_(True), db.Booking.day >= since,
                                       db.Booking.status != "cancelled").order_by((db.Booking.m3_delivered > 0.05).desc(), db.Booking.day.desc(),
                                                                                    db.Booking.created_at.desc()).first()
        r = None if b else s.query(db.LedgerRow).filter(db.LedgerRow.farmer_ref == farmer_id, db.LedgerRow.kind == "water",
                                                        db.LedgerRow.start >= since).order_by(db.LedgerRow.seq.desc()).first()
        x = b or r
        p = s.get(db.Plot, x.plot_id) if x else None
        if x is None or p is None:
            return None
        came, asked = (b.m3_delivered, b.m3_requested) if b else (ledger_service.receipted(s, r.booking_id)[0],) * 2
        per = promise_live.m3_per_kattha(p, asked) if b else C.get("buyer_depth_mm") * 10 / C.get("katha_per_ha")
        done, rest = promise_live.in_kattha(per, came, asked - came if asked - came > 1 else 0.0)
        when = {"slot_start": b.slot_start, "slot_end": b.slot_end, "finish_by": b.finish_by} if b else {}
        return {"booking_id": x.booking_id if r else x.id, "day": b.day if b else r.start[:10], "kattha": done + rest, "came_kattha": done, **when}


def _cannot(s, st: VillageState, p: db.Plot, m3: float, days_left: int) -> dict:
    """The clear no: told now, while there is still time to hire another pump, and called when a place becomes free."""
    if p.id not in st.no_place:
        st.no_place.append(p.id)
    per = promise_live.m3_per_kattha(p, m3)
    if s.query(db.Refusal).filter(db.Refusal.plot_id == p.id, db.Refusal.day == st.day).first() is None:  # one a day for a field
        s.add(db.Refusal(day=st.day, at=st.clock.strftime("%H:%M"), farmer_id=p.farmer_id, plot_id=p.id, pump_id=p.pump_id, crop=p.crop, m3=round(m3, 1),
                         kattha=promise_live.in_kattha(per, m3)[0], need_by=promise_live.day_name(days_left, st.day)))
        s.commit()
    said_no = _not_free(s, st, p.farmer_id)
    sellers = [x for x in promise_live.sellers_in_time(s, m3, promise_live.hours_today(st) + promise_live.DAY_H * days_left) if x["seller_id"] not in said_no]
    kattha = promise_live.in_kattha(per, m3)[0]
    part = promise_live.part_in_time(st, s, p, m3)
    return {"available": False, "reason": "cannot_finish", "need_m3": round(m3, 1), "plot_id": p.id, "crop": p.crop,
            "kattha": kattha, "days_left": days_left, "need_by": promise_live.day_name(days_left, st.day),
            "seller": sellers[0] if sellers else None, "sellers": sellers, "part_kattha": part if part * 4 >= kattha or not sellers else 0}


def _not_free(s, st: VillageState, farmer_id: str) -> set[str]:
    """The other pumps that were asked for this farmer today and could not come."""
    return {i.ask["seller_id"] for i in s.query(db.Issue).filter(db.Issue.farmer_id == farmer_id, db.Issue.kind == "ask_pump")
            if i.ask and i.ask["day"] == st.day and i.ask.get("free") is False}


# ===========================================================================
# Saathi (farmer) tools
# ===========================================================================

class FindSlotsIn(BaseModel):
    farmer_id: str | None = None
    plot_id: str | None = None
    m3: float | None = Field(None, gt=0, le=MOST_M3, description="Water wanted in m3; defaults to the crop's FAO-56 need")
    kattha: float | None = Field(None, gt=0, le=2000, description="Or how much of the field to water, in kattha")
    share: float | None = Field(None, gt=0, le=1, description="Or the part of the field to water: 0.5 is half")


@tool("find_slots", "Can the shared solar pump finish this field in time, and when can it start? Sized to the crop's need.",
      ("farmer", "operator", "system"))
def find_slots(ctx: ToolContext, inp: FindSlotsIn) -> dict:
    """Yes only when the sun can finish the field before its crop needs the water. Then a what-if plan with the new request
    is solved and kept as an offer: if the farmer says yes before the plan changes, exactly this plan is adopted, so what
    was offered is what is booked."""
    import uuid

    from . import cluster

    st = get_state()
    with db.session() as s:
        p = _farmer_plot(s, inp.farmer_id, inp.plot_id)
        f = s.get(db.Farmer, p.farmer_id)
        if (b := _open_booking(s, st, p.id)) is not None:
            return {"available": False, "reason": "already_booked", "crop": p.crop, **_booking_view(s, b)}
        left = _need_left(s, st, p)
        per_kattha = promise_live.m3_per_kattha(p, left)
        part = inp.kattha or (max(int(left / per_kattha * inp.share + 0.5), 1) if inp.share else None)
        want = inp.m3 or (part * per_kattha if part else None)
        m3 = min(want, left) if want else left
        if m3 <= 0.5:
            return {"available": False, "reason": "crop_need_met", "need_m3": round(left, 1), "plot_id": p.id, "crop": p.crop}
        here = p.pump_id == st.pump_id
        nb = None if here else cluster.neighbours().get(p.pump_id)
        with st.lock:
            ans = promise_live.answer(st, s, p, m3)
            if not ans.yes:
                return _cannot(s, st, p, m3, ans.days_left)
            due = ans.days_left == 0
            new = Request("NEW", p.farmer_id, m3, 1.0 + (0.5 if p.stage == "mid" else 0.0) + (1.0 if due else 0.0), due_today=due,
                          tenant=bool(f.tenant))
            stands = here and st.stood_since is not None  # no time can be promised while the machine stands still
            plan_inp = st.build_input(s, freeze_from_now=st.slot_index() > 0, extra=[new]) if here else \
                nb.plan_input(st, s, extra=[new]) if nb else None
            display, version = st._display_scen, st.plan_version if here else nb.version if nb else 0
        other, tariff, compared = promise_live.diesel_seller(s, m3), _tariff(f), _other_water(s, m3)
    plan = None if stands or plan_inp is None or st.slot_index() >= N_SLOTS else solve(plan_inp)
    ks = [sp.slot for sp in plan.slots if sp.action == "req:NEW"] if plan else []
    today = plan.served_m3["NEW"]["P50"] if plan and ks else 0.0
    if today < 0.5:
        plan, ks, today = None, [], 0.0
    rest = max(m3 - today, 0.0)
    rest = rest if rest > 1.0 else 0.0
    per = promise_live.m3_per_kattha(p, m3)
    today_k, rest_k = promise_live.in_kattha(per, today, rest)
    token = uuid.uuid4().hex[:10]
    finish_by = promise_live.day_name(max(ans.days, 1) if rest else 0, st.day)
    st.offers[token] = {"plan": plan if here else None, "inp": plan_inp, "display": display, "version": version, "farmer_id": p.farmer_id,
                        "plot_id": p.id, "m3": round(m3, 1), "finish_by": finish_by}
    return {"available": True, "offer_token": token, "plot_id": p.id, "crop": p.crop, "stage": p.stage, "pump_id": p.pump_id,
            "need_m3": round(m3, 1), "later": not ks, "window_start": st.slot_label(min(ks)) if ks else None,
            "window_end": st.slot_label(max(ks) + 1) if ks else None, "slots": [st.slot_label(k) for k in ks],
            "expected_m3_p50": round(today, 1), "expected_m3_p10": round(plan.served_m3["NEW"]["P10"], 1) if plan else 0.0,
            "carry_over_m3": round(rest, 1), "finish_by": finish_by, "day": st.day,
            "kattha": today_k + rest_k, "today_kattha": today_k, "rest_kattha": rest_k,
            "price_rs": round(m3 * tariff, 0), **compared, "own_pump": tariff == 0,
            "cheaper": other if other and other["price_rs"] < round(m3 * tariff) else None}


class WhoBookedIn(BaseModel):
    booking_id: str
    booked_by: Literal[db.BOOKED_BY] | None = Field(None, description="Empty when nobody knows")


@tool("who_booked", "Note who of the family made a booking, so that the bookings women make themselves can be counted.", ("operator", "system"))
def who_booked(ctx: ToolContext, inp: WhoBookedIn) -> dict:
    with db.session() as s:
        b = s.get(db.Booking, inp.booking_id)
        if b is None:
            raise ToolError("no such booking")
        b.booked_by = inp.booked_by
        s.commit()
        return {"booking_id": b.id, "booked_by": b.booked_by}


class QuoteIn(BaseModel):
    farmer_id: str | None = None
    plot_id: str | None = None
    m3: float | None = Field(None, gt=0, le=MOST_M3)


@tool("quote_price", "Quote the price of solar water per m3 and compare with the cheapest other pump nearby.", ("farmer", "operator", "system"))
def quote_price(ctx: ToolContext, inp: QuoteIn) -> dict:
    with db.session() as s:
        p = _farmer_plot(s, inp.farmer_id, inp.plot_id) if inp.farmer_id else None
        usual = C.get("buyer_depth_mm") * 10  # m3 per hectare in one watering
        m3 = inp.m3 or (p.need_m3 or usual * p.area_ha if p else usual / C.get("katha_per_ha"))
        per = promise_live.m3_per_kattha(p, m3) if p and p.need_m3 else usual / C.get("katha_per_ha")
        tariff, other = _tariff(s.get(db.Farmer, p.farmer_id) if p else None), _other_water(s, m3)
    return {"m3": round(m3, 1), "kattha": promise_live.in_kattha(per, m3)[0], "tariff_rs_per_m3": tariff, "price_rs": round(m3 * tariff, 0),
            **other, "saving_rs": round(other["other_pump_rs"] - m3 * tariff, 0)}


class BookIn(BaseModel):
    farmer_id: str | None = None
    plot_id: str | None = None
    m3: float | None = Field(None, gt=0, le=MOST_M3)
    offer_token: str | None = Field(None, description="Token from find_slots; books exactly the offered slots")
    booked_by: Literal[db.BOOKED_BY] | None = Field(None, description="Who of the family asked, when they said it")


@tool("book_slot", "Book solar water for a field (needs the farmer's confirmation). Refused when the field cannot be finished in time.",
      ("farmer", "operator", "system"), confirm=True)
def book_slot(ctx: ToolContext, inp: BookIn) -> dict:
    from sqlalchemy.exc import IntegrityError

    from . import cluster

    st = get_state()
    offer = st.offers.pop(inp.offer_token, None) if inp.offer_token else None
    with st.lock, db.session() as s:  # one booking at a time: two callers cannot be promised the same sun
        p = _farmer_plot(s, inp.farmer_id, offer["plot_id"] if offer else inp.plot_id)
        if (b := _open_booking(s, st, p.id)) is not None:
            return {"booked": False, "reason": "already_booked", **_booking_view(s, b)}
        left = _need_left(s, st, p)
        m3 = round(min(offer["m3"] if offer else inp.m3 or left, left), 1)
        if m3 <= 0.5:
            raise ToolError("the crop's water need is already met")
        here = p.pump_id == st.pump_id
        nb = None if here else cluster.neighbours().get(p.pump_id)
        same_plan = offer is not None and offer["version"] == (st.plan_version if here else nb.version if nb else -1)
        ans = promise_live.answer(st, s, p, m3)
        if not ans.yes and not same_plan:
            return {"booked": False, **_cannot(s, st, p, m3, ans.days_left)}
        prefix = f"B{st.day[5:7]}{st.day[8:10]}" + ("" if here else p.pump_id)
        n = s.query(db.Booking).filter(db.Booking.pump_id == p.pump_id, db.Booking.day == st.day).count() + 1
        while s.get(db.Booking, f"{prefix}{n:03d}") is not None:
            n += 1
        b = db.Booking(id=f"{prefix}{n:03d}", farmer_id=p.farmer_id, plot_id=p.id, pump_id=p.pump_id, day=st.day, m3_requested=m3,
                       price_rs=round(m3 * _tariff(s.get(db.Farmer, p.farmer_id)), 0), status="confirmed", channel=ctx.channel, booked_by=inp.booked_by,
                       finish_by=offer["finish_by"] if same_plan and offer else promise_live.day_name(ans.days, st.day))
        s.add(b)
        try:
            s.commit()
        except IntegrityError:  # another process booked this field a moment ago
            s.rollback()
            other = _open_booking(s, st, p.id)
            if other is None:
                raise ToolError("this field could not be booked, please try again") from None
            return {"booked": False, "reason": "already_booked", **_booking_view(s, other)}
        bid, fid, pid, pump = b.id, p.farmer_id, p.id, b.pump_id
        if pid in st.no_place:
            st.no_place.remove(pid)
        db.Refusal.settle(s, pid, "solar water")
        s.commit()
        honoured = bool(same_plan and offer and offer["plan"] is not None)
        if honoured and offer:
            plan, pinp = offer["plan"], offer["inp"]
            for sp in plan.slots:
                if sp.action == "req:NEW":
                    sp.action, sp.household = f"req:{bid}", fid
            plan.served_m3[bid] = plan.served_m3.pop("NEW", {})
            for r in pinp.requests:
                if r.id == "NEW":
                    r.id = bid
            st.adopt(plan, pinp, f"{bid} booked", offer["display"])
    if nb is not None:
        nb.solve(st)
    elif not honoured:
        st.solve_plan(reason=f"{bid} booked", freeze_from_now=st.slot_index() > 0, on_the_phone=bid)
    plan_now = nb.plan if nb is not None else st.plan
    with db.session() as s:
        b = s.get(db.Booking, bid)
        today = plan_now.served_m3.get(bid, {}).get("P50", 0.0) if plan_now else 0.0
        if today >= m3 - 1.0 and b.finish_by != st.day:
            b.finish_by = st.day
            s.commit()
        free = b.price_rs == 0
    paid = record_payment(ToolContext(role="system", channel=ctx.channel), RecordPaymentIn(booking_id=bid)) if free else {}  # nothing to pay: the code comes at once
    with db.session() as s:
        return {"booked": True, "offer_honoured": honoured, "expected_today_m3": round(today, 1), "pump_id": pump, "own_pump": free,
                **_booking_view(s, s.get(db.Booking, bid)), **({"unlock_code": paid["unlock_code"]} if paid else {})}


class BookingRef(BaseModel):
    farmer_id: str | None = None
    booking_id: str | None = None


@tool("cancel_slot", "Cancel a booking (needs confirmation). Water already pumped stays paid; the rest goes back to the farmer.",
      ("farmer", "operator", "system"), confirm=True)
def cancel_slot(ctx: ToolContext, inp: BookingRef) -> dict:
    from . import cluster

    st = get_state()
    with st.lock, db.session() as s:
        st._sync_meter(s)
        q = s.query(db.Booking).filter(db.Booking.status.in_(["confirmed", "paid"]))
        if inp.booking_id:
            q = q.filter(db.Booking.id == inp.booking_id)
        if inp.farmer_id:
            q = q.filter(db.Booking.farmer_id == inp.farmer_id)
        b = q.order_by(db.Booking.created_at.desc()).first()
        if b is None:
            raise ToolError("no open booking to cancel")
        used = round(min(b.m3_delivered, b.m3_requested) * _tariff(), 0) if b.price_rs else 0.0
        credit = s.query(db.Credit).filter(db.Credit.booking_id == b.id, db.Credit.paid_on.is_(None)).first()
        had_paid = (b.price_rs - (credit.amount_rs if credit else 0.0)) if b.paid else 0.0
        refund = round(max(had_paid - used, 0.0), 0)
        if credit is not None:  # only the water he got is still due after the harvest
            owed = max(used - had_paid, 0.0)
            if owed:
                credit.fee_rs, credit.amount_rs = round(credit.fee_rs * owed / credit.amount_rs, 0), owed
            else:
                s.delete(credit)
        b.status, b.price_rs = "cancelled", used
        s.get(db.Farmer, b.farmer_id).balance_rs += refund
        s.commit()
        bid, pump_id = b.id, b.pump_id
    if pump_id == st.pump_id:
        res = st.solve_plan(reason=f"{bid} cancelled", freeze_from_now=st.slot_index() > 0)
        st._callbacks_for([c for c in res["changes"] if c.get("subject") != bid])
    elif (nb := cluster.neighbours().get(pump_id)) is not None:
        nb.solve(st)
    st.place_free()
    return {"cancelled": True, "booking_id": bid, "refund_to_balance_rs": refund, "water_used_rs": used}


class FarmerRef(BaseModel):
    farmer_id: str | None = None


@tool("my_bookings", "List the farmer's bookings and slot times.", ("farmer", "operator", "system"))
def my_bookings(ctx: ToolContext, inp: FarmerRef) -> dict:
    with db.session() as s:
        bs = s.query(db.Booking).filter(db.Booking.farmer_id == inp.farmer_id).order_by(db.Booking.created_at).all()
        seen = [(_booking_view(s, b), b.created_at.isoformat()) for b in bs]
    out = []
    for view, booked_at in seen:  # what became of it at the pump on the table, when a run was linked to it
        run = USB.of(view["booking_id"], booked_at)
        out.append(view | ({"run": {"outcome": run["outcome"], "seconds": run["seconds"]}} if run else {}))
    return {"bookings": out}


@tool("get_balance", "Money due, credit and water still owed to a farmer.", ("farmer", "operator", "system"))
def get_balance(ctx: ToolContext, inp: FarmerRef) -> dict:
    with db.session() as s:
        f = s.get(db.Farmer, inp.farmer_id or "")
        if f is None:
            raise ToolError("unknown farmer")
        bs = s.query(db.Booking).filter(db.Booking.farmer_id == f.id, db.Booking.status.in_(db.OPEN)).all()
        due = sum(b.price_rs for b in bs if not b.paid)
        water = sum(max(b.m3_requested - b.m3_delivered, 0.0) for b in bs if b.paid)
        later = s.query(db.Credit).filter(db.Credit.farmer_id == f.id, db.Credit.paid_on.is_(None)).all()
        kattha = 0
        if water > 0.5:
            p = _farmer_plot(s, f.id, next(b.plot_id for b in bs if b.paid))
            kattha = promise_live.in_kattha(promise_live.m3_per_kattha(p, water), water)[0]
        return {"due_rs": round(due, 0), "credit_rs": round(f.balance_rs, 0), "water_owed_m3": round(water, 1),
                "water_owed_kattha": kattha, "after_harvest_rs": round(sum(c.amount_rs + c.fee_rs for c in later), 0),
                "after_harvest_due": min((c.due for c in later), default=None)}


class PayIn(BaseModel):
    farmer_id: str | None = None
    booking_id: str | None = None


@tool("pay_link", "UPI payment link for a booking (test mode).", ("farmer", "operator", "system"))
def pay_link(ctx: ToolContext, inp: PayIn) -> dict:
    with db.session() as s:
        q = s.query(db.Booking).filter(db.Booking.paid.is_(False), db.Booking.status.in_(["confirmed"]))
        if inp.booking_id:
            q = q.filter(db.Booking.id == inp.booking_id)
        if inp.farmer_id:
            q = q.filter(db.Booking.farmer_id == inp.farmer_id)
        b = q.first()
        if b is None:
            raise ToolError("nothing to pay")
        vpa = settings().upi_vpa
        return {"booking_id": b.id, "amount_rs": b.price_rs, "test_mode": True,
                "upi_link": f"upi://pay?pa={vpa}&pn=SinchaiSlot&am={b.price_rs:.2f}&cu=INR&tn={b.id}"}


class RecordPaymentIn(BaseModel):
    booking_id: str
    method: Literal["upi", "cash"] = "cash"


@tool("record_payment", "Mark a booking paid (UPI callback or cash to the operator) and issue the unlock code.",
      ("operator", "system", "farmer"), confirm=True)
def record_payment(ctx: ToolContext, inp: RecordPaymentIn) -> dict:
    """Recording the same payment twice changes nothing: the farmer gets the same code again. A farmer's own phone can only
    report a UPI payment (test mode here; in the pilot the payment provider reports it), never cash."""
    from .agents import i18n

    if ctx.role == "farmer" and inp.method != "upi":
        raise ToolError("cash is recorded by the operator")
    st = get_state()
    with st.lock, db.session() as s:
        b = s.get(db.Booking, inp.booking_id)
        if b is None:
            raise ToolError("unknown booking")
        if b.status not in db.OPEN:
            raise ToolError(f"booking {b.id} is {b.status}, there is nothing to pay")
        now_rs, new = b.price_rs, not b.paid
        credit = s.query(db.Credit).filter(db.Credit.booking_id == b.id, db.Credit.paid_on.is_(None)).first()
        if new and b.terms == "harvest" and credit is None:
            o = _harvest_terms(s, st, b)
            if o.eligible:
                credit = db.Credit(farmer_id=b.farmer_id, booking_id=b.id, pump_id=b.pump_id, amount_rs=o.after_harvest_rs,
                                   fee_rs=o.fee_rs, due=o.to_dict()["due"], created_on=st.day)
                s.add(credit)
        if credit is not None:
            now_rs = b.price_rs - credit.amount_rs
        b.paid = True
        b.status = "paid" if b.status == "confirmed" else b.status
        s.commit()
        code = unlock_code(settings().edge_secret.encode(), b.pump_id, b.id, b.m3_requested)
        pump_id, start = b.pump_id, b.slot_start
    if new:
        st.paid(inp.booking_id)
        if (n := st.neighbours.get(pump_id)) is not None:
            if start and start > st.clock.strftime("%H:%M"):
                n._publish(st)  # the pump next door learns that this booking may run
            else:
                n.solve(st)  # its time went by unpaid: it gets the next one
        if st.edge and any(x.booking_id == inp.booking_id for x in st.edge.plan.slots):
            st.edge.enter_code(inp.booking_id, code)
    with db.session() as s:  # in the farmer's language, with the time as it stands after the payment
        b = s.get(db.Booking, inp.booking_id)
        lang = s.get(db.Farmer, b.farmer_id).language
        when = i18n.say("when_today", lang, start=i18n.clock(b.slot_start, lang), end=i18n.clock(b.slot_end, lang)) if b.slot_start else \
            i18n.say("when_by", lang, day=i18n.day_word(b.finish_by or st.day, st.day, lang))
    sms = i18n.say("paid_sms", lang, price=round(now_rs), booking_id=inp.booking_id, when=when, code=code)
    return {"paid": True, "already_paid": not new, "booking_id": inp.booking_id, "method": inp.method, "unlock_code": code,
            "amount_rs": round(now_rs, 0), "sms": str(sms), "sms_en": sms.en}


@tool("check_schemes", "Which government schemes this farmer may use (from cited scheme rules only).",
      ("farmer", "operator", "system"))
def check_schemes(ctx: ToolContext, inp: FarmerRef) -> dict:
    with db.session() as s:
        f = s.get(db.Farmer, inp.farmer_id or "")
        if f is None:
            raise ToolError("unknown farmer")
        area_acres = sum(p.area_ha for p in s.query(db.Plot).filter(db.Plot.farmer_id == f.id).all()) / 0.404686
    out: list[dict[str, Any]] = [{
        "id": "diesel", "scheme": "Bihar diesel subsidy (Kharif 2026)",
        "rule": f"Rs {C.get('bihar_diesel_subsidy_rs_per_l')}/L, Rs {C.get('bihar_diesel_subsidy_rs_per_acre_irrigation')} "
                f"per acre per irrigation, up to {C.get('bihar_diesel_subsidy_max_irrigations')} irrigations and "
                f"{C.get('bihar_diesel_subsidy_max_acres')} acres",
        "status": "kharif only; needs geo-tagged photo and petrol receipt",
        "max_rs_this_season": round(min(area_acres, C.get("bihar_diesel_subsidy_max_acres"))
                                    * C.get("bihar_diesel_subsidy_rs_per_acre_irrigation")
                                    * C.get("bihar_diesel_subsidy_max_irrigations"), 0),
        "note": "Tenant eligibility not stated in the source; confirm with the block agriculture office.",
        "source": C.entry("bihar_diesel_subsidy_rs_per_l").source_url,
    }]
    kusum = {"id": "kusum", "scheme": "PM-KUSUM standalone solar pump", "status": "land-owning farmers may apply",
             "source": C.entry("kusum_standalone_pumps").source_url}
    owns = f.owner or not f.tenant
    return {"farmer_id": f.id, "tenant": f.tenant, "schemes": [*out, kusum] if owns else out, "not_for_this_farmer": [] if owns else [kusum]}


class IssueIn(BaseModel):
    farmer_id: str | None = None
    kind: Literal["no_water", "short_water", "low_flow", "leak", "payment", "field", "overcharge", "machine", "crop", "other"] = "other"
    note: str = ""


@tool("report_issue", "Report a problem with the pump, water or payment. short_water: paid water that did not all reach the field.", ("farmer", "operator", "system"))
def report_issue(ctx: ToolContext, inp: IssueIn) -> dict:
    water = last_water(inp.farmer_id) if inp.kind == "short_water" and inp.farmer_id else None
    with db.session() as s:
        p = s.query(db.Plot).filter(db.Plot.farmer_id == inp.farmer_id).first() if inp.farmer_id else None
        i = db.Issue(farmer_id=inp.farmer_id, booking_id=water["booking_id"] if water else None, pump_id=p.pump_id if p else "P1", kind=inp.kind, note=inp.note[:500],
                     created_at=get_state().clock)
        s.add(i)
        s.commit()
        iid = i.id
    get_state().bus.publish(get_state().clock.isoformat(), "issue", {"id": iid, "kind": inp.kind})
    return {"issue_id": iid, "status": "open", "assigned_to": "pump owner" if inp.kind == "overcharge" else "operator"}


@tool("explain_plan_change", "Why the farmer's water time changed in the latest plan.", ("farmer", "operator", "system"))
def explain_plan_change(ctx: ToolContext, inp: FarmerRef) -> dict:
    st = get_state()
    for d in reversed(st.diffs):
        for c in d["changes"]:
            if c.get("household") == inp.farmer_id:
                return {"at": d["at"], "reason": d["reason"], "change": c}
    return {"change": None}


# ===========================================================================
# Surya Planner tools
# ===========================================================================

class Empty(BaseModel):
    pass


@tool("run_forecast", "Today's P10/P50/P90 solar power forecast per 30-minute slot.", ("planner", "operator", "system", "funder"))
def run_forecast(ctx: ToolContext, inp: Empty) -> dict:
    st = get_state()
    sc = st.scenarios_now()
    return {"day": st.day, "labels": [st.slot_label(k) for k in range(N_SLOTS)],
            **{s.name: [round(float(x), 3) for x in s.pv_kw] for s in sc}}


@tool("solve_plan", "Re-solve today's plan from now with the latest forecast and bookings.", ("planner", "operator", "system"))
def solve_plan_tool(ctx: ToolContext, inp: Empty) -> dict:
    return get_state().solve_plan(reason="manual re-plan", freeze_from_now=True)


class WhatIfIn(BaseModel):
    cloud_factor: float = Field(0.5, ge=0.0, le=1.5, description="Multiply forecast sun by this in the window")
    from_hhmm: str = "13:00"
    to_hhmm: str = "15:00"


@tool("what_if", "Simulate a change in sun over a window and show how the plan would change (does not apply it).",
      ("planner", "operator", "system", "funder"))
def what_if(ctx: ToolContext, inp: WhatIfIn) -> dict:
    from dataclasses import replace

    from sinchai_planner.optimizer import Scenario
    from sinchai_planner.replan import explain_diff
    st = get_state()
    a = st.slot_index(datetime.fromisoformat(f"{st.day}T{inp.from_hhmm}"))
    b = st.slot_index(datetime.fromisoformat(f"{st.day}T{inp.to_hhmm}"))
    with db.session() as x, st.lock:
        base = st.build_input(x, freeze_from_now=st.slot_index() > 0, hold=False)  # weather may move people
    scen = []
    for s in base.scenarios:
        pv = s.pv_kw.copy()
        pv[a:b] *= inp.cloud_factor
        scen.append(Scenario(s.name, s.prob, pv))
    plan = solve(replace(base, scenarios=scen))
    for t in range(min(max(st.slot_index(), 0), N_SLOTS)):
        plan.slots[t] = st.plan.slots[t]
    with db.session() as x:
        names = {b.id: f.display_name for b, f in x.query(db.Booking, db.Farmer).join(db.Farmer, db.Farmer.id == db.Booking.farmer_id).filter(
            db.Booking.day == st.day)}
    diff = explain_diff(st.plan, plan, base.scenarios, scen, names)
    return {"water_m3_p50_before": round(st.plan.total("water"), 1), "water_m3_p50_after": round(plan.total("water"), 1),
            "mill_kwh_before": round(st.plan.total("mill"), 2), "mill_kwh_after": round(plan.total("mill"), 2),
            "battery_kwh_after": round(plan.total("battery"), 2), "changes": [c.__dict__ for c in diff]}


@tool("explain_diff", "The latest plan change and the reason for each moved slot.", ("planner", "operator", "system", "farmer"))
def explain_diff_tool(ctx: ToolContext, inp: Empty) -> dict:
    st = get_state()
    return st.diffs[-1] if st.diffs else {"changes": []}


# ===========================================================================
# Operator copilot tools
# ===========================================================================

@tool("today_plan", "Today's slots, bookings and expected energy use.", ("operator", "planner", "system", "funder"))
def today_plan(ctx: ToolContext, inp: Empty) -> dict:
    snap = get_state().snapshot()
    return {"day": snap["day"], "clock": snap["clock"], "summary": snap["summary"],
            "slots": [{k: v for k, v in s.items() if k in ("start", "action", "farmer", "booking_id")} for s in snap["slots"]]}


@tool("cash_book", "Today's money: paid, due, by method, and the operator's share.", ("operator", "system"))
def cash_book(ctx: ToolContext, inp: Empty) -> dict:
    st = get_state()
    with db.session() as s:
        bs = s.query(db.Booking).filter(db.Booking.day == st.day, db.Booking.status != "cancelled").all()
        paid = sum(b.price_rs for b in bs if b.paid and b.id.startswith(f"B{st.day[5:7]}{st.day[8:10]}"))  # what was carried over was paid before
        due = sum(b.price_rs for b in bs if not b.paid)
    return {"day": st.day, "paid_rs": paid, "due_rs": due, "bookings": len(bs),
            "saur_mitra_share_rs": round(paid * C.get("saur_mitra_revenue_share"), 0)}


@tool("drive_status", "Live Altivar Solar drive telemetry (simulated drive in the demo).", ("operator", "planner", "system", "funder"))
def drive_status(ctx: ToolContext, inp: Empty) -> dict:
    st = get_state()
    t = st.edge.drive.read_telemetry()
    return {**t.model_dump(), "pv_kw_available": round(st.pv_now(), 3)}


class DiagnoseIn(BaseModel):
    fault_code: str | None = Field(None, description="Drive fault mnemonic, e.g. OHF, ULF; empty = read from drive")
    symptoms: str = ""
    step: int = 0
    observation: str = ""


@tool("diagnose", "Step-by-step fault diagnosis from the drive fault code and the Altivar manuals.",
      ("operator", "system"))
def diagnose(ctx: ToolContext, inp: DiagnoseIn) -> dict:
    from .agents.copilot import diagnose_step
    code = inp.fault_code
    if not code:
        code = get_state().edge.drive.read_telemetry().fault
    return diagnose_step(code, inp.step, inp.observation, inp.symptoms)


class MaintenanceIn(BaseModel):
    action: str
    note: str = ""
    fault: str | None = None


@tool("log_maintenance", "Log a maintenance action on the pump (needs confirmation).", ("operator", "system"), confirm=True)
def log_maintenance(ctx: ToolContext, inp: MaintenanceIn) -> dict:
    with db.session() as s:
        m = db.Maintenance(pump_id="P1", action=inp.action[:64], note=inp.note[:500], fault=inp.fault)
        s.add(m)
        s.commit()
        return {"logged": True, "id": m.id}


class PartIn(BaseModel):
    part: str
    quantity: int = 1


@tool("request_part", "Request a spare part from the operator's store (needs confirmation).", ("operator", "system"),
      confirm=True)
def request_part(ctx: ToolContext, inp: PartIn) -> dict:
    return {"requested": True, "part": inp.part, "quantity": inp.quantity, "status": "queued for the FPO store"}


@tool("reset_fault", "Clear a fault or a stop after the cause is fixed, and plan the rest of the day again (needs confirmation).", ("operator", "system"),
      confirm=True)
def reset_fault(ctx: ToolContext, inp: Empty) -> dict:
    st = get_state()
    st.start_again()
    t = st.edge.drive.read_telemetry()
    return {"state": t.state, "fault": t.fault}


@tool("stop_machine", "Stop the machine that is running, at once. It stays off until reset_fault. No confirmation: a hand may be in the belt.",
      ("operator", "system"))
def stop_machine(ctx: ToolContext, inp: Empty) -> dict:
    st = get_state()
    st.stop_machine()
    return {"held": st.edge.held, "at": st.clock.strftime("%H:%M")}


class InjectIn(BaseModel):
    fault: str = "OHF"


@tool("inject_fault", "Demo only: inject a documented Altivar fault into the simulated drive.", ("system", "operator"))
def inject_fault(ctx: ToolContext, inp: InjectIn) -> dict:
    st = get_state()
    st.model.inject_fault(inp.fault)
    return {"injected": inp.fault}


class DryIn(BaseModel):
    on: bool = True


@tool("set_dry_run", "Demo only: make the simulated well run dry (or recover).", ("system", "operator"))
def set_dry_run(ctx: ToolContext, inp: DryIn) -> dict:
    get_state().model.set_dry_run(inp.on)
    return {"dry_run": inp.on}


# ===========================================================================
# Jal Prahari
# ===========================================================================

@tool("budget_status", "Cluster groundwater budget: cap, used and remaining this season.",
      ("operator", "planner", "funder", "system", "farmer"))
def budget_status(ctx: ToolContext, inp: Empty) -> dict:
    st = get_state()
    d = date.fromisoformat(st.day)
    from sinchai_jal.budget import season_of
    sea = season_of(d)
    cap = st.budget.season_cap(sea)
    used = st.budget.used_m3[sea]
    return {"season": sea, "season_cap_m3": round(cap, 0), "used_m3": round(used, 0),
            "remaining_m3": round(st.budget.remaining(d), 0), "used_fraction": round(used / cap, 3),
            "alert": used / cap >= 0.8, "category": C.get("samastipur_block_category"),
            "category_source": C.entry("samastipur_block_category").source_url}


class AwdIn(BaseModel):
    field_water_level_mm: float
    stage: str = "mid"


@tool("awd_advice", "Alternate wetting and drying advice for paddy from the field water tube reading.",
      ("farmer", "operator", "system"))
def awd_advice(ctx: ToolContext, inp: AwdIn) -> dict:
    return {"irrigate": awd_irrigate(inp.field_water_level_mm, inp.stage), "threshold_mm": -150}


# ===========================================================================
# Rasid
# ===========================================================================

class PeriodIn(BaseModel):
    from_date: str | None = None
    to_date: str | None = None


def _period_receipts(s, inp: PeriodIn):
    rs = ledger_service.receipts(s)
    if inp.from_date:
        rs = [r for r in rs if r.start[:10] >= inp.from_date]
    if inp.to_date:
        rs = [r for r in rs if r.start[:10] <= inp.to_date]
    return rs


@tool("ledger_summary", "Totals from verified receipts: water, energy, diesel and CO2 avoided, farmers served.",
      ("funder", "operator", "planner", "system"))
def ledger_summary(ctx: ToolContext, inp: PeriodIn) -> dict:
    with db.session() as s:
        return summarise(_period_receipts(s, inp))


@tool("verify_ledger", "Check the hash chain of the whole ledger.", ("funder", "operator", "system"))
def verify_ledger(ctx: ToolContext, inp: Empty) -> dict:
    with db.session() as s:
        return ledger_service.verify(s)


@tool("audit_ledger", "Run the anomaly audit (physical rules + Isolation Forest) on receipts.", ("funder", "operator", "system"))
def audit_ledger(ctx: ToolContext, inp: PeriodIn) -> dict:
    with db.session() as s:
        f = audit(_period_receipts(s, inp))
    return {"findings": [x.__dict__ for x in f[:50]], "n_findings": len(f)}


class ClaimIn(BaseModel):
    funder: str = "CSR funder"
    from_date: str
    to_date: str


@tool("claim_pack", "Build an Anudan Meter claim pack (measurement-and-verification certificate).", ("funder", "operator", "system"))
def claim_pack_tool(ctx: ToolContext, inp: ClaimIn) -> dict:
    with db.session() as s:
        cp = claim_pack(ledger_service.receipts(s), inp.funder, date.fromisoformat(inp.from_date),
                        date.fromisoformat(inp.to_date), ledger_service.village_label(s))
    cp["receipt_hashes"] = cp["receipt_hashes"][:20] + (["..."] if len(cp["receipt_hashes"]) > 20 else [])
    return cp


# ===========================================================================
# Hisaab and Paani Khata
# ===========================================================================

class SqlIn(BaseModel):
    sql: str = Field(..., description="One read-only SELECT over tables ledger, bookings, plots, pumps, sellers")


@tool("query_ledger_sql", "Run one read-only, row-limited SELECT over the ledger and bookings.", ("funder", "operator", "planner", "system"))
def query_ledger_sql(ctx: ToolContext, inp: SqlIn) -> dict:
    from .agents.hisaab import run_readonly_sql
    return run_readonly_sql(inp.sql)


class AskIn(BaseModel):
    question: str


@tool("hisaab_ask", "Answer a question about the ledger in plain language with numbers.", ("funder", "operator", "planner", "system"))
def hisaab_ask(ctx: ToolContext, inp: AskIn) -> dict:
    from .agents.hisaab import answer
    return answer(inp.question)


@tool("list_sellers", "Paani Khata: diesel and electric water sellers for overflow when solar is full.",
      ("farmer", "operator", "system"))
def list_sellers(ctx: ToolContext, inp: Empty) -> dict:
    with db.session() as s:
        return {"sellers": [{"id": x.id, "name": x.display_name, "kind": x.kind, "rate_rs_per_h": x.rate_rs_per_h,
                             "rs_per_m3": round(x.rate_rs_per_h / x.flow_m3h, 2), "available": x.available}
                            for x in s.query(db.Seller).all()]}


class AskSellerIn(BaseModel):
    farmer_id: str | None = None
    seller_id: str
    hours: float = Field(1.0, gt=0, le=1000)  # a big field takes a diesel pump several days


@tool("ask_seller", "Ask the owner of another pump to water a field that the solar pump cannot finish (needs confirmation). The operator asks and writes the answer down.",
      ("farmer", "operator", "system"), confirm=True)
def ask_seller(ctx: ToolContext, inp: AskSellerIn) -> dict:
    """Nobody knows whether that pump is free, so nothing is hired here: the operator is told whom to ask, and the farmer keeps
    the place on the waiting list until the answer is there."""
    st = get_state()
    with st.lock, db.session() as s:
        x = s.get(db.Seller, inp.seller_id)
        if x is None or not x.available:
            raise ToolError("seller not available")
        p = _farmer_plot(s, inp.farmer_id, None) if inp.farmer_id else None
        m3, name = round(x.flow_m3h * inp.hours, 1), x.display_name.split(" (")[0]
        price = round(x.rate_rs_per_h * inp.hours)
        ask = {"seller_id": x.id, "seller": name, "hours": inp.hours, "m3": m3, "price_rs": price, "plot_id": p.id if p else None, "day": st.day, "free": None}
        i = next((i for i in s.query(db.Issue).filter(db.Issue.farmer_id == inp.farmer_id, db.Issue.kind == "ask_pump", db.Issue.status == "open")
                  if i.ask and i.ask["seller_id"] == x.id and i.ask["day"] == st.day), None)
        if i is None:  # asked twice is asked once
            i = db.Issue(farmer_id=inp.farmer_id, pump_id=p.pump_id if p else "P1", kind="ask_pump", ask=ask, created_at=st.clock,
                         note=f"Ask {name}: {inp.hours:g} h, about Rs {price}")
            s.add(i)
        if p:
            db.Refusal.settle(s, p.id, "asked other")
        s.commit()
        iid = i.id
    st.bus.publish(st.clock.isoformat(), "issue", {"id": iid, "kind": "ask_pump"})
    return {"asked": True, "issue_id": iid, "seller": name, "kind": x.kind, "hours": inp.hours, "m3": m3, "price_rs": price,
            "note": "Not solar water, so it is not in the solar ledger."}


class SellerAnswerIn(BaseModel):
    issue_id: int
    free: bool = Field(description="True when the owner of the other pump will come")


@tool("seller_answer", "Write down what the owner of the other pump said. The farmer is phoned with the answer.", ("operator", "system"))
def seller_answer(ctx: ToolContext, inp: SellerAnswerIn) -> dict:
    """Yes: the field gets its water there and leaves the waiting list. No: it keeps its place, and hears who else could come."""
    st = get_state()
    with st.lock, db.session() as s:
        i = s.get(db.Issue, inp.issue_id)
        if i is None or i.kind != "ask_pump" or not i.ask:
            raise ToolError("no such question")
        if i.status != "open":
            return {"issue_id": i.id, "free": i.ask["free"], "already": True}
        ask = {**i.ask, "free": inp.free}
        i.ask, i.status = ask, "done"
        x = s.get(db.Seller, ask["seller_id"])
        p = s.get(db.Plot, ask["plot_id"]) if ask["plot_id"] else None
        if inp.free:
            if x is not None:
                x.agent_bookings += 1
            if p is not None:  # the field gets its water there, so it does not need it here again
                key = (p.farmer_id, OTHER_WATER + p.id)
                old = s.get(db.Memory, key)
                s.merge(db.Memory(farmer_id=key[0], key=key[1], value=round((float(old.value) if old else 0.0) + ask["m3"], 1)))
                if p.id in st.no_place:
                    st.no_place.remove(p.id)
                db.Refusal.settle(s, p.id, "other pump")
        elif p is not None:
            s.query(db.Refusal).filter(db.Refusal.plot_id == p.id, db.Refusal.outcome == "asked other").update({db.Refusal.outcome: "no water yet"}, synchronize_session=False)
        fid, waits = i.farmer_id, p is not None and p.id in st.no_place
        s.commit()
        left = promise_live.days_left(p.need_by, st.day) if p else 0
        nxt = _cannot(s, st, p, p.need_m3, left)["seller"] if waits and not inp.free else None
    if fid and p is not None and (inp.free or waits):
        st.answer_of(fid, ask, nxt)
    return {"issue_id": inp.issue_id, "free": inp.free, "next": nxt}


# ===========================================================================
# Cluster: neighbouring pumps, transfers, data health, passport
# ===========================================================================

@tool("cluster_overview", "All pumps in the cluster: today's water, open bookings, faults, data health, water quality.",
      ("operator", "planner", "funder", "system"))
def cluster_overview(ctx: ToolContext, inp: Empty) -> dict:
    from . import cluster
    return cluster.overview()


class TransferRef(BaseModel):
    booking_id: str


@tool("transfer_options", "Which neighbouring pumps can reach a booking's plot and what each would deliver today.",
      ("operator", "farmer", "system"))
def transfer_options_tool(ctx: ToolContext, inp: TransferRef) -> dict:
    from . import cluster
    _own_booking(ctx, inp.booking_id)
    try:
        return cluster.transfer_options(inp.booking_id)
    except ValueError as e:
        raise ToolError(str(e)) from e


class TransferIn(BaseModel):
    booking_id: str
    to_pump: str


@tool("transfer_booking", "Move a booking to a neighbouring pump that can reach the plot (needs confirmation).",
      ("operator", "farmer", "system"), confirm=True)
def transfer_booking(ctx: ToolContext, inp: TransferIn) -> dict:
    from . import cluster
    _own_booking(ctx, inp.booking_id)
    try:
        return cluster.transfer(inp.booking_id, inp.to_pump)
    except ValueError as e:
        raise ToolError(str(e)) from e


class PumpRef(BaseModel):
    pump_id: str | None = None


@tool("suggest_transfers", "When a pump is down or full, the best neighbouring pump for each of its open bookings.",
      ("operator", "planner", "system"))
def suggest_transfers_tool(ctx: ToolContext, inp: PumpRef) -> dict:
    from . import cluster
    return cluster.suggest_transfers(inp.pump_id)


@tool("pump_health", "Data-health monitor: is each pump still reporting, late, silent or stalled.",
      ("operator", "funder", "planner", "system"))
def pump_health(ctx: ToolContext, inp: PumpRef) -> dict:
    from . import cluster
    with db.session() as s:
        ids = [inp.pump_id] if inp.pump_id else [p.id for p in s.query(db.Pump).order_by(db.Pump.id).all()]
    return {"pumps": [cluster.health(i) for i in ids]}


def _own_booking(ctx: ToolContext, booking_id: str) -> None:
    if ctx.role != "farmer":
        return
    with db.session() as s:
        b = s.get(db.Booking, booking_id)
        if b is None or b.farmer_id != ctx.user_ref:
            raise ToolError("not your booking")


@tool("pump_passport", "Pump Passport: utilisation, uptime, faults, receipts, repayment record and credit scorecard.",
      ("funder", "operator", "planner", "system"))
def pump_passport(ctx: ToolContext, inp: PumpRef) -> dict:
    from sinchai_rasid.passport import PumpMeta, passport

    from . import cluster
    st = get_state()
    pid = inp.pump_id or "P1"
    as_of = date.fromisoformat(st.day)
    with db.session() as s:
        p = s.get(db.Pump, pid)
        if p is None:
            raise ToolError("unknown pump")
        receipts = ledger_service.receipts(s)
        verified = ledger_service.verify(s).get("ok", False)
        mt = s.query(db.Maintenance).filter(db.Maintenance.pump_id == pid).all()
        faults = [{"code": m.fault, "at": m.created_at.date().isoformat(), "downtime_h": m.downtime_h}
                  for m in mt if m.fault]
        credits = s.query(db.Credit).filter(db.Credit.pump_id == pid, db.Credit.paid_on.isnot(None)).all()
        meta = PumpMeta(p.id, p.name, p.kwp, p.operator)
    first = min((r.start[:10] for r in receipts if r.pump_id == pid), default=None)
    span = max((as_of - date.fromisoformat(first)).days, 1) if first else 1
    op_hours = min(span, 365) * (C.get("operator_end_hour") - C.get("operator_start_hour"))
    down = sum(f["downtime_h"] for f in faults)
    uptime = max(0.0, 1 - down / op_hours) if op_hours else None
    on_time = sum(1 for c in credits if c.paid_on <= c.due) / len(credits) if credits else None
    health = cluster.health(pid)["status"]
    out = passport(meta, receipts, as_of, uptime=uptime, faults=faults, repayment_on_time=on_time,
                   ledger_verified=verified, data_health=health)
    out["fault_log"] = sorted(faults, key=lambda f: f["at"], reverse=True)
    out["downtime_h"] = round(down, 1)
    out["after_harvest_credits"] = len(credits)
    out["water_quality"] = cluster.card(pid, cluster.BOREWELL_EC_DSM.get(pid, 0.6)).to_dict()
    out["labels"] = {"receipts": "SIMULATED operation on REAL weather", "faults": "SIMULATED history",
                     "credits": "SIMULATED history"}
    return out


@tool("water_quality", "Water-quality card for a pump's borewell (EC/TDS probe) and which crops it suits.",
      ("farmer", "operator", "funder", "system"))
def water_quality(ctx: ToolContext, inp: PumpRef) -> dict:
    from . import cluster
    pid = inp.pump_id or "P1"
    return cluster.card(pid, cluster.BOREWELL_EC_DSM.get(pid, 0.6)).to_dict()


class RechargeIn(BaseModel):
    pump_id: str | None = None
    offset_share: float = Field(1.0, gt=0, le=2)


@tool("recharge_plan", "Recharge pairing: structures that put back what a pump (or the cluster) takes out each year.",
      ("funder", "operator", "planner", "system"))
def recharge_plan(ctx: ToolContext, inp: RechargeIn) -> dict:
    from sinchai_jal.recharge import pair
    st = get_state()
    as_of = date.fromisoformat(st.day)
    since = date(as_of.year - 1, as_of.month, as_of.day).isoformat()
    with db.session() as s:
        q = s.query(db.LedgerRow).filter(db.LedgerRow.kind == "water", db.LedgerRow.start >= since)
        if inp.pump_id:
            q = q.filter(db.LedgerRow.pump_id == inp.pump_id)
        m3 = sum(r.m3 for r in q.all())
    out = pair(m3, inp.offset_share)
    out["scope"] = inp.pump_id or "cluster"
    out["period"] = f"{since} to {st.day}"
    return out


# ===========================================================================
# Harvest-linked repayment
# ===========================================================================

def _history(s, farmer_id: str):
    from sinchai_rasid.credit import Repayment
    return [Repayment(date.fromisoformat(c.due), c.amount_rs + c.fee_rs,
                      date.fromisoformat(c.paid_on) if c.paid_on else None)
            for c in s.query(db.Credit).filter(db.Credit.farmer_id == farmer_id).all()]


class HarvestIn(BaseModel):
    farmer_id: str | None = None
    booking_id: str | None = None


class HarvestOfferIn(HarvestIn):
    price_rs: float | None = Field(None, gt=0, le=1_000_000, description="For water that is offered and not booked yet: its price")


def _harvest_terms(s, st: VillageState, b: db.Booking):
    return _terms(s, st, s.get(db.Plot, b.plot_id), b.price_rs)


def _terms(s, st: VillageState, p: db.Plot, price_rs: float):
    from sinchai_rasid.credit import offer

    return offer(price_rs, p.crop if p.crop in ("wheat", "maize", "paddy", "potato", "veg_summer") else "wheat",
                 date.fromisoformat(st.day), _history(s, p.farmer_id))


@tool("harvest_offer", "Can this booking be paid partly after harvest, how much now and how much later.",
      ("farmer", "operator", "system"))
def harvest_offer(ctx: ToolContext, inp: HarvestOfferIn) -> dict:
    st = get_state()
    with db.session() as s:
        if inp.price_rs and inp.farmer_id:
            return {"booking_id": None, "farmer_id": inp.farmer_id, **_terms(s, st, _farmer_plot(s, inp.farmer_id, None), inp.price_rs).to_dict()}
        q = s.query(db.Booking).filter(db.Booking.paid.is_(False), db.Booking.status == "confirmed")
        if inp.booking_id:
            q = q.filter(db.Booking.id == inp.booking_id)
        if inp.farmer_id:
            q = q.filter(db.Booking.farmer_id == inp.farmer_id)
        b = q.first()
        if b is None:
            raise ToolError("no unpaid booking")
        o = _harvest_terms(s, st, b)
        return {"booking_id": b.id, "farmer_id": b.farmer_id, **o.to_dict(),
                "history": [{"due": r.due.isoformat(), "amount_rs": r.amount_rs,
                             "paid_on": r.paid_on.isoformat() if r.paid_on else None, "on_time": r.on_time()}
                            for r in _history(s, b.farmer_id)]}


@tool("pay_after_harvest", "Agree to pay part now and the rest after harvest (needs confirmation). The code comes when the operator "
      "has the first part.", ("farmer", "operator", "system"), confirm=True)
def pay_after_harvest(ctx: ToolContext, inp: HarvestIn) -> dict:
    """A farmer's yes sets the terms. Only the operator, who holds the cash, can turn it into a paid booking and a code."""
    o = harvest_offer(ctx, HarvestOfferIn(farmer_id=inp.farmer_id, booking_id=inp.booking_id))
    if not o["eligible"]:
        raise ToolError(o["reason_en"])
    with db.session() as s:
        s.get(db.Booking, o["booking_id"]).terms = "harvest"
        s.commit()
    out = {"agreed": True, "booking_id": o["booking_id"], "pay_now_rs": o["pay_now_rs"], "after_harvest_rs": o["after_harvest_rs"],
           "fee_rs": o["fee_rs"], "due": o["due"], "reason_en": o["reason_en"], "reason_hi": o["reason_hi"]}
    if ctx.role == "farmer":
        return out
    return {**out, **record_payment(ctx, RecordPaymentIn(booking_id=o["booking_id"], method="cash"))}


# ===========================================================================
# Soil Health Card and Bharat-VISTAAR
# ===========================================================================

class SoilIn(BaseModel):
    farmer_id: str | None = None
    plot_id: str | None = None
    texture: str | None = None
    ph: float | None = None
    ec_dsm: float | None = None
    oc_pct: float | None = None
    n_kg_ha: float | None = None
    p_kg_ha: float | None = None
    k_kg_ha: float | None = None
    s_ppm: float | None = None
    zn_ppm: float | None = None
    card_no: str | None = None


@tool("apply_soil_card", "Set a plot's soil from its Soil Health Card values; changes how often its crop is watered.",
      ("farmer", "operator", "system"))
def apply_soil_card(ctx: ToolContext, inp: SoilIn) -> dict:
    from sinchai_planner.soil import SoilCard, apply
    with db.session() as s:
        p = _farmer_plot(s, inp.farmer_id, inp.plot_id)
        card = SoilCard(**inp.model_dump(exclude={"farmer_id", "plot_id"}))
        crop = p.crop if p.crop in ("wheat", "maize", "paddy", "potato", "veg_summer") else "wheat"
        res = apply(card, crop)
        p.taw_mm_per_m = res["taw_mm_per_m"]
        p.soil_card = res["card"]
        s.commit()
        return {"plot_id": p.id, **res}


class AdviceIn(BaseModel):
    farmer_id: str | None = None
    question: str


@tool("vistaar_handoff", "Hand an agronomy question (pests, fertiliser, seed, prices) to Bharat-VISTAAR with the farm context.",
      ("farmer", "operator", "system"))
def vistaar_handoff(ctx: ToolContext, inp: AdviceIn) -> dict:
    from sinchai_channels.vistaar import TOPICS, Handoff, adapter, classify
    with db.session() as s:
        f = s.get(db.Farmer, inp.farmer_id) if inp.farmer_id else None
        p = s.query(db.Plot).filter(db.Plot.farmer_id == inp.farmer_id).first() if inp.farmer_id else None
        topic = classify(inp.question)
        h = Handoff(question=inp.question[:500], topic=topic, language=f.language if f else ctx.language,
                    farmer_ref=inp.farmer_id or "anon", crop=p.crop if p else None, stage=p.stage if p else None,
                    soil=p.soil_card if p else None)
    rec = adapter().handoff(h)
    en, hi = TOPICS[topic]
    return {**rec, "topic_en": en, "topic_hi": hi}


def describe() -> list[dict]:
    return [{"name": t.name, "description": t.description, "roles": list(t.roles), "confirm": t.confirm,
             "input_schema": t.schema()} for t in REGISTRY.values()]


def timed_call(name: str, args: dict, ctx: ToolContext) -> tuple[dict, float, str | None]:
    t0 = time.perf_counter()
    try:
        r = call(name, args, ctx)
        return r, (time.perf_counter() - t0) * 1000, None
    except ValidationError as e:  # what a model or a page sent does not fit: a sentence, not a program's error
        return {"error": plain(e)}, (time.perf_counter() - t0) * 1000, plain(e)
    except (ToolError, ValueError) as e:
        return {"error": str(e)}, (time.perf_counter() - t0) * 1000, str(e)
