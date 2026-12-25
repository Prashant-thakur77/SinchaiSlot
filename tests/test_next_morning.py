"""The village goes on after sundown: whoever is owed water hears it, and the next morning keeps what was promised."""

import re
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sinchai_api import cluster, db, ledger_service, morning, state, tools
from sinchai_api.agents import runtime, saathi

SYSTEM, OPERATOR = tools.ToolContext(role="system"), tools.ToolContext(role="operator")
DEVANAGARI = re.compile("[\u0900-\u097f]")


@pytest.fixture()
def village(seeded, monkeypatch):
    from sinchai_api import bridge
    from sinchai_api.seed import restore_snapshot

    monkeypatch.setattr(bridge, "_stored", {})  # no pump has a controller of its own here
    restore_snapshot()
    runtime.SESSIONS.clear()
    state.reset_state()
    cluster.neighbours()
    yield state.get_state()
    restore_snapshot()
    state.reset_state()


def run_to(st, hhmm):
    st.advance((datetime.fromisoformat(f"{st.day}T{hhmm}") - st.clock).total_seconds() / 60)


def bookings(**want):
    with db.session() as s:
        return {b.id: b for b in s.query(db.Booking).filter_by(**want).all()}


def receipts(pump, day):
    with db.session() as s:
        return s.query(db.LedgerRow).filter(db.LedgerRow.pump_id == pump, db.LedgerRow.kind == "water", db.LedgerRow.start >= day,
                                            db.LedgerRow.start < f"{day}T23:59").order_by(db.LedgerRow.seq).all()


def test_seven_days_in_a_row_keep_what_was_promised_also_through_a_restart(village):
    from sinchai_api.week_script import play

    out = play(restart_on=4)
    assert len(out["days"]) == 7 and out["receipts_verify"]
    assert out["promised"] >= 12 and out["told_no"] >= 5
    # The demo day was chosen because its cloud took the most water, so a field that was due that evening may be late, and no other.
    assert out["kept"] >= out["due_in_the_week"] - 1 and all(b.startswith("B0224") for b in out["late"]), out["late"]
    paid = bookings(paid=True)
    assert all(b.status == "completed" or b.day == morning.days()[-1] for b in paid.values() if b.id.startswith("B02")), "nobody who paid was forgotten"
    assert all(b.m3_delivered <= b.m3_requested + 0.5 for b in paid.values())


def test_whoever_paid_and_got_too_little_is_told_the_same_evening(village):
    st = village
    run_to(st, "18:31")
    owed = {c["change"]["subject"]: c for c in st.callbacks if c["change"]["kind"] == "owed"}
    short = [b for b in bookings(day=st.day, paid=True).values() if b.m3_requested - b.m3_delivered > 2]
    due = [b for b in short if b.id == "B0224P3001"]
    assert due and due[0].id in owed, "due that day, 0 to 100 of 117 m3 came, and nobody rang"
    c = owed[due[0].id]
    assert c["at"] == "18:00" and "tomorrow" in c["text_en"] and "6" in c["text_en"] and due[0].finish_by == morning.day_after(st.day)
    if c["language"] != "en":
        assert DEVANAGARI.search(c["text"]) and "{" not in c["text"]
    n = len(st.callbacks)
    run_to(st, "22:00")
    assert len(st.callbacks) == n, "and nobody is rung twice, or at night"


def test_the_neighbours_write_receipts_for_the_water_their_paid_fields_got(village):
    st = village
    run_to(st, "18:01")
    for pump in ("P2", "P3"):
        rows, bs = receipts(pump, st.day), bookings(day=st.day, pump_id=pump)
        assert rows, f"{pump} has watered fields and shows no receipt"
        assert {r.booking_id for r in rows} <= {b.id for b in bs.values() if b.paid}
        for b in bs.values():
            assert sum(r.m3 for r in rows if r.booking_id == b.id) == pytest.approx(b.m3_delivered, abs=0.02)
            assert b.m3_delivered <= b.m3_requested + 0.01
        times = [(r.start, r.end) for r in rows]
        assert all(a < b for a, b in times) and all(x[1] <= y[0] for x, y in zip(times, times[1:], strict=False)), "one field at a time"
        assert all(0 < r.kwh < 30 for r in rows)
    with db.session() as s:
        assert ledger_service.verify(s)["ok"]


def test_a_new_plan_at_noon_does_not_lose_the_neighbours_morning(village):
    st = village
    nb = cluster.neighbours()["P2"]
    run_to(st, "12:00")
    before = nb.actions[:12]
    nb.solve(st)
    given = sum(b.m3_delivered for b in bookings(day=st.day, pump_id="P2").values())
    assert given > 20 and any(a.startswith("req:") for a in before)
    run_to(st, "18:01")
    assert sum(b.m3_delivered for b in bookings(day=st.day, pump_id="P2").values()) > given
    assert sum(r.m3 for r in receipts("P2", st.day)) == pytest.approx(sum(b.m3_delivered for b in bookings(day=st.day, pump_id="P2").values()), abs=0.05)


def test_the_morning_calls_with_the_hour_and_the_booking_stays_what_it_was(village):
    st = village
    run_to(st, "18:01")
    before = {b.id: (b.farmer_id, b.m3_requested, b.price_rs, b.paid, b.m3_delivered) for b in bookings(day=st.day, paid=True).values() if b.status in db.OPEN}
    assert before
    day = st.day
    morning.next_morning(st)
    assert st.day == morning.day_after(day) and st.clock.strftime("%H:%M") == "06:00"
    after = bookings(day=st.day)
    for bid, was in before.items():
        b = after[bid]
        assert (b.farmer_id, b.m3_requested, b.price_rs, b.paid, b.m3_delivered) == was
        call = next(c for c in st.callbacks if c["change"]["subject"] == bid)
        assert call["at"] == "06:00" and call["farmer_id"] == b.farmer_id and "{" not in call["text"]
        if b.slot_start:
            assert b.slot_start in call["text_en"]
        got = tools.call("record_payment", {"booking_id": bid, "method": "cash"}, OPERATOR)
        assert got["already_paid"], "the code of yesterday is the code of today"
    why = tools.call("explain_plan_change", {"farmer_id": b.farmer_id}, SYSTEM)
    assert why["change"] is None or "reason_en" in why["change"]
    assert "{" not in saathi.handle("why", b.farmer_id, "समय क्यों बदला?")["reply"]


def test_what_is_paid_first_goes_first_and_the_new_callers_come_behind(village):
    st = village
    morning.next_morning(st)
    ahead = {i: d for p in ("P1", "P2", "P3") for i, d in _outlook(st, p).items()}
    old = [i for i in ahead if i.startswith("B0224")]
    assert old and all(ahead[i] is not None for i in old), "a promise of yesterday is still kept after today's yeses"


def test_a_field_too_big_for_the_sun_is_called_once_about_a_part_of_it(village):
    st = village
    rung = []
    for _ in range(3):
        morning.next_morning(st)
        calls = [c for c in st.callbacks if c["change"]["kind"] == "part"]
        assert len(calls) == len({"P1" if c["change"]["subject"].startswith("H") else c["change"]["subject"][:2] for c in calls}), "one offer for the sun of each pump"
        for c in calls:
            assert c["change"]["subject"] in st.no_place and not bookings(plot_id=c["change"]["subject"], day=st.day), "called and not booked"
        rung += [c["change"]["subject"] for c in calls]
    assert len(rung) >= 3 and len(rung) == len(set(rung)), "and nobody hears it twice for the same watering"
    c = st.callbacks[-1] if st.callbacks[-1]["change"]["kind"] == "part" else calls[-1]
    whole, part = (int(x) for x in re.findall(r"(\d+) kattha", c["text_en"]))
    r = tools.call("find_slots", {"farmer_id": c["farmer_id"]}, SYSTEM)
    assert r["kattha"] == whole and r["part_kattha"] in (0, part) and part * 4 >= whole, "who rings back hears the same"


def _outlook(st, pump):
    from sinchai_api.promise_live import outlook

    with db.session() as s:
        return outlook(st, s, pump)


def test_an_unpaid_booking_whose_day_has_passed_is_closed_and_the_field_is_free_again(village):
    st = village
    unpaid = next(b for b in bookings(day=st.day, paid=False).values())
    with db.session() as s:
        s.get(db.Booking, unpaid.id).finish_by = st.day
        s.commit()
    morning.next_morning(st)
    assert bookings(id=unpaid.id)[unpaid.id].status == "cancelled"


def test_after_a_night_with_a_broken_pump_nobody_is_told_an_hour(village):
    st = village
    tools.call("book_slot", {"farmer_id": "H01"}, SYSTEM)
    bid = next(b.id for b in bookings(farmer_id="H01").values())
    tools.call("record_payment", {"booking_id": bid, "method": "cash"}, OPERATOR)
    st.stop_machine()
    morning.next_morning(st)
    assert st.stood_since is not None and bid in st.waiting
    call = next(c for c in st.callbacks if c["farmer_id"] == "H01")
    assert "stopped" in call["text_en"] and "today is" not in call["text_en"]
    run_to(st, "08:00")
    st.start_again()
    assert any(c["farmer_id"] == "H01" and "runs again" in c["text_en"] for c in st.callbacks)


def test_the_farmer_a_visitor_plays_rings_only_when_the_visitor_wants(village):
    st = village
    with db.session() as s:
        coming = s.get(db.Memory, ("H00", morning.COMING)).value
        plot, day = next((p, x["day"]) for p, xs in sorted(coming.items()) for x in xs if x["rings"] and s.get(db.Plot, p).pump_id == "P1" and x["day"] <= morning.days()[-1])
        farmer = s.get(db.Plot, plot).farmer_id
    st.joined["phone"] = farmer
    while st.day < day:
        morning.next_morning(st)
    assert not bookings(farmer_id=farmer) and plot not in st.no_place


def test_starting_the_day_again_brings_back_the_first_morning(village):
    from sinchai_api.seed import restore_snapshot

    def needs():
        with db.session() as s:
            return {p.id: (p.need_m3, p.need_by, p.crop, p.stage) for p in s.query(db.Plot)}

    first, plan = needs(), [sp.action for sp in village.plan.slots]
    for _ in range(3):
        morning.next_morning(village)
    assert needs() != first
    restore_snapshot()
    st = state.reset_state()
    assert needs() == first and st.day == morning.first_day() and [sp.action for sp in st.plan.slots] == plan


def test_the_demo_has_a_last_day_and_says_so(village):
    for _ in morning.days()[1:]:
        assert village.snapshot()["next_day"]
        morning.next_morning(village)
    assert village.snapshot()["next_day"] is None
    with pytest.raises(morning.LastDay, match="last one"):
        morning.next_morning(village)
    assert village.day == morning.days()[-1]


def test_a_visitors_next_morning_leaves_everybody_elses_day_alone(seeded):
    from sinchai_api import main

    with TestClient(main.app) as c:
        mine, other = {"X-Village": "morning1"}, {"X-Village": "morning2"}
        a = c.post("/api/demo/next-morning", headers=mine)
        assert a.status_code == 200 and a.json()["day"] == morning.days()[1] and a.json()["clock"] == "06:00"
        assert c.get("/api/state", headers=other).json()["day"] == c.get("/api/state").json()["day"] == morning.first_day()
        assert c.get("/api/story", headers=mine).json()["offer"], "the story is still about the first morning"
        for path in ("/api/bookings", "/api/cluster", "/api/state", "/api/today_plan"):
            assert c.get(path, headers=mine).status_code in (200, 404), path
        for _ in morning.days()[2:]:
            assert c.post("/api/demo/next-morning", headers=mine).status_code == 200
        last = c.post("/api/demo/next-morning", headers=mine)
        assert last.status_code == 409 and "last one" in last.json()["detail"]
        assert c.post("/api/demo/reset", headers=mine).json()["day"] == morning.first_day()


def test_a_field_is_not_cut_in_two_by_the_plan(village):
    for plan in (village.plan, *(n.plan for n in village.neighbours.values())):
        acts = [sp.action for sp in plan.slots]
        for a in {a for a in acts if a.startswith("req:")}:
            ks = [k for k, x in enumerate(acts) if x == a]
            assert all(x == a or not x.startswith("req:") for x in acts[ks[0]:ks[-1]]), "the pipe is carried away and back"


def test_a_receipt_that_comes_a_day_late_is_taken_and_a_very_old_one_is_not():
    from sinchai_api.bridge import LATE_DAYS, Odd, _span

    late = {"start": "2024-02-24T10:00", "ts": "2024-02-24T11:00"}
    assert _span(late, "2024-02-25", before=LATE_DAYS)[0].date() == date(2024, 2, 24)
    for day, before in (("2024-02-25", 0), ("2024-03-20", LATE_DAYS), ("2024-02-23", LATE_DAYS)):
        with pytest.raises(Odd):
            _span(late, day, before)
