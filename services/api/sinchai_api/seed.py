"""`make seed`: build the demo database from Prayogshala village 0 (SIMULATED) on real weather.

* farmers, plots and crops from the synthetic village (names are fictional)
* plot need from the FAO-56 water balance on real NASA POWER weather
* the demo morning: who rang, and who of them was told yes by the rule of the yearly comparison (promise_live.py)
* the Rasid ledger history from running policy D (SinchaiSlot) on 2023-03-01 .. the day before the demo, with the buying
  habits fitted to the logs of seven real pumps (sinchai_sim.field)
* Paani Khata sellers (owners of diesel pumps) around the cluster
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import replace
from datetime import date, datetime, timedelta

from sinchai_devices.flow_meter import SimFlowMeter
from sinchai_jal.budget import WaterBudget, season_of, season_start
from sinchai_planner import fao56
from sinchai_planner.promise import SURE, Field, ready_in
from sinchai_rasid.ledger import Receipt, make_load_receipt, make_water_receipt
from sinchai_schemas import constants as C
from sinchai_sim import data as simdata
from sinchai_sim import engine as E
from sinchai_sim import field as F
from sinchai_sim import policies as P
from sinchai_sim.village import IrrRequest, demand_trace, make_village

from . import db, ledger_service
from .morning import COMING, coming_waterings
from .promise_live import NO_PLACE, choose, day_name, days_left, in_kattha, m3_per_kattha, water_m3
from .settings import settings
from .state import DAY_START_H, SLOT_MIN, half_hour_series, load_proof

# Fictional names for the synthetic households (no real persons).
NAMES = [
    "Mahesh Yadav", "Ramesh Sahni", "Gita Devi", "Suresh Paswan", "Kavita Kumari", "Dinesh Mandal", "Anita Devi",
    "Rajesh Ram", "Sunil Mahto", "Pooja Kumari", "Manoj Thakur", "Rekha Devi", "Ajay Paswan", "Sarita Devi",
    "Vinod Sahni", "Meena Kumari", "Arun Yadav", "Lalita Devi", "Santosh Ram", "Usha Devi", "Pappu Mandal",
    "Kiran Kumari", "Ashok Mahto", "Punam Kumari", "Ravi Paswan", "Mamta Devi", "Pramod Yadav", "Sangita Devi",
    "Mukesh Sahni", "Babita Kumari", "Naresh Ram", "Shanti Devi", "Umesh Thakur", "Rinku Kumari", "Kamlesh Yadav",
    "Savitri Devi", "Bablu Paswan", "Manju Devi", "Shankar Mahto", "Nisha Kumari", "Raju Sahni", "Phool Devi",
    "Dilip Mandal", "Asha Devi", "Sanjay Ram", "Nirmala Devi", "Bhola Yadav", "Radha Devi", "Gopal Paswan",
    "Sushila Devi",
]
SURNAMES = ("Yadav", "Sahni", "Paswan", "Mahto", "Thakur", "Ram", "Mandal")


def name_of(i: int, k_pump: int) -> str:
    """The farmers of three pumps, and no name twice: an operator with two people of one name waters the wrong field."""
    first, last = NAMES[(i + 17 * k_pump) % len(NAMES)].split()
    if k_pump and last in SURNAMES:
        last = SURNAMES[(SURNAMES.index(last) + k_pump) % len(SURNAMES)]
    elif k_pump:
        last = "Rani" if k_pump == 2 else "Kumari" if last == "Devi" else "Devi"
    return f"{first} {last}"


RAMESH_ID = "H01"
RAMESH_KATTHA = 6  # a little over a quarter of an acre
# Who rang each pump, of the fields that need water: first those of the days before, then those of the demo morning. Whoever
# rang before keeps the place, so also a small field can come too late. Around the seven logged pumps about a third of the
# irrigations are bought from the shared pump (reports/field_check.json); the rest have their own source.
# Like Ramesh they are made up: all water wheat at grain filling, and the number is the days it can still wait.
RANG = {"P1": ({"H21": 0}, {"H20": 1, "H31": 3}),
        "P2": ({"H06": 2, "H12": 2, "H48": 2}, {"H08": 2, "H28": 2}),
        "P3": ({"H41": 0, "H49": 2}, {"H01": 2, "H15": 2})}
LANG_NAMES = {"mai": "Maithili", "hi": "Hindi", "bho": "Bhojpuri", "en": "English"}


def phone_hash(i: int) -> str:
    # Synthetic numbers only; stored salted and hashed, never in clear.
    return hashlib.sha256(f"{settings().edge_secret}|+91900000{i:04d}".encode()).hexdigest()


def plot_square(lon: float, lat: float, area_ha: float) -> dict:
    side_m = math.sqrt(area_ha * 10_000)
    dlat = side_m / 2 / 111_320
    dlon = side_m / 2 / (111_320 * math.cos(math.radians(lat)))
    ring = [[lon - dlon, lat - dlat], [lon + dlon, lat - dlat], [lon + dlon, lat + dlat], [lon - dlon, lat + dlat],
            [lon - dlon, lat - dlat]]
    return {"type": "Polygon", "coordinates": [ring]}


def crop_on(plot, day: date) -> tuple[str, str]:
    """(crop, stage) growing on a plot on a given day, from its season crops."""
    for y in (day.year - 1, day.year):
        seasons = plot.crops.get(y, {})
        for season in ("rabi", "zaid", "kharif"):
            key = seasons.get(season)
            if not key or key == "fallow":
                continue
            c = fao56.CROPS[key]
            das = (day - c.sowing_date(y)).days
            if 0 <= das < c.length:
                return key, fao56.stage_name(c, das)
    return "fallow", "-"


SNAPSHOT_COLS = ("id", "farmer_id", "plot_id", "pump_id", "day", "m3_requested", "price_rs", "status", "channel", "paid",
                 "finish_by", "terms", "booked_by")


def rang(pid: str) -> list[dict[str, int]]:
    """Who rang this pump and how many days their field can wait, by household, the calls of the days before first."""
    return [{f"{'' if pid == 'P1' else pid}{h}": wait for h, wait in calls.items()} for calls in RANG[pid]]


def save_snapshot(s) -> None:
    """Remember the seeded state so a demo reset can restore it exactly (demo mode only)."""
    snap = {
        "ledger_seq": max([r.seq for r in s.query(db.LedgerRow).all()] or [0]),
        "ledger_head": ledger_service.head(s),
        "bookings": [{c: getattr(b, c) for c in SNAPSHOT_COLS} for b in s.query(db.Booking).all()],
        "balances": {f.id: f.balance_rs for f in s.query(db.Farmer).all()},
        "needs": {p.id: [p.need_m3, p.need_by, p.crop, p.stage] for p in s.query(db.Plot).all()},
    }
    s.merge(db.Memory(farmer_id="H00", key="__demo_snapshot__", value=snap))
    s.commit()


def restore_snapshot() -> None:
    with ledger_service.WRITING, db.session() as s:  # no receipt may be half written meanwhile
        m = s.get(db.Memory, ("H00", "__demo_snapshot__"))
        if m is None:
            return
        snap = m.value
        s.query(db.LedgerRow).filter(db.LedgerRow.seq > snap["ledger_seq"]).delete()
        ledger_service.set_head(s, snap.get("ledger_head"))  # the head sealed at seeding, not a new one
        s.query(db.Booking).delete()
        for b in snap["bookings"]:
            s.add(db.Booking(**b))
        for fid, bal in snap["balances"].items():
            f = s.get(db.Farmer, fid)
            if f is not None:
                f.balance_rs = bal
        s.query(db.Memory).filter(~db.Memory.key.startswith("__", autoescape=True)).delete(synchronize_session=False)
        s.query(db.Credit).filter(~db.Credit.booking_id.like("HIST-%")).delete(synchronize_session=False)
        s.query(db.Plot).update({db.Plot.taw_mm_per_m: None, db.Plot.soil_card: None}, synchronize_session=False)
        for pid, (m3, by, crop, stage) in snap.get("needs", {}).items():  # the days that followed asked for other water
            s.query(db.Plot).filter(db.Plot.id == pid).update({db.Plot.need_m3: m3, db.Plot.need_by: by, db.Plot.crop: crop, db.Plot.stage: stage},
                                                              synchronize_session=False)
        s.query(db.Issue).delete()
        s.query(db.Refusal).filter(db.Refusal.seeded.is_(False)).delete(synchronize_session=False)
        s.query(db.Refusal).update({db.Refusal.outcome: "no water yet"}, synchronize_session=False)
        s.query(db.Maintenance).filter(db.Maintenance.note.notlike("%(simulated history)")).delete(synchronize_session=False)
        s.commit()


def _with_persistence_fill(pv_act, fc):
    """Archived multi-model forecasts start in 2024. Seeded ledger history before that is planned on a
    persistence forecast (yesterday's sun, widened band) so the year of receipts is complete; the proof's
    held-out years never use this fill."""
    import pandas as pd

    persist = pv_act.shift(24)
    missing = persist.index[(persist.index < fc.index.min())]
    if len(missing) == 0:
        return fc
    p = persist.reindex(missing).fillna(0)
    fill = pd.DataFrame({"q10": p * 0.6, "q50": p, "q90": p * 1.2}, index=missing)
    return pd.concat([fill, fc[["q10", "q50", "q90"]]]).sort_index()


def _seed_history_extras(s, day: date) -> None:
    """SIMULATED operating history for the Pump Passport and harvest-linked repayment: logged faults with
    downtime, and after-harvest credits from the last two seasons (most repaid on time, a few late)."""
    import random

    rng = random.Random(7)
    faults = {"P1": [("OHF", 3.0), ("ULF", 1.5), ("OSF", 0.5)], "P2": [("ULF", 4.0), ("ULF", 3.0), ("OHF", 6.0), ("PHF", 2.0)],
              "P3": [("OHF", 2.0)]}
    for pid, fl in faults.items():
        for j, (code, dh) in enumerate(fl):
            when = datetime.combine(day - timedelta(days=30 + 41 * j + rng.randint(0, 20)), datetime.min.time())
            s.add(db.Maintenance(pump_id=pid, action="fault cleared", note=f"{code} cleared by the Saur Mitra (simulated history)",
                                 fault=code, downtime_h=dh, created_at=when + timedelta(hours=11)))
    farmers = s.query(db.Farmer).filter(db.Farmer.tenant.is_(True)).all()
    for f in farmers:
        if rng.random() > 0.45 and f.id != RAMESH_ID:
            continue
        pid = f.id[:2] if f.id.startswith("P") else "P1"
        for season_end, due in ((date(2023, 4, 25), date(2023, 5, 2)), (date(2023, 11, 20), date(2023, 11, 27))):
            amt = float(rng.choice([150, 200, 250, 300]))
            late = f.id != RAMESH_ID and rng.random() < 0.12
            paid = due + timedelta(days=rng.randint(8, 30)) if late else due - timedelta(days=rng.randint(0, 6))
            s.add(db.Credit(farmer_id=f.id, booking_id=f"HIST-{f.id}-{due:%y%m}", pump_id=pid, amount_rs=amt,
                            fee_rs=round(amt * C.get("harvest_credit_fee_rate") * 75 / 365), due=due.isoformat(),
                            paid_on=paid.isoformat(), created_on=(season_end - timedelta(days=75)).isoformat()))
    s.commit()


PUMPS = [  # (pump id, village seed, name, operator)
    ("P1", 0, "Chakhaji Saur Pump 1 (simulated)", "Sunita Kumari (Saur Mitra)"),
    ("P2", 1, "Chakhaji Saur Pump 2 (simulated)", "Renu Kumari (Saur Mitra)"),
    ("P3", 2, "Chakhaji Saur Pump 3 (simulated)", "Pinki Kumari (Saur Mitra)"),
]
MACHINES_AT = "P1"  # the mill, the cutter and the charger stand at one pump, in the past as on the demo day; the others give water


def _relabel(vil, pid: str, dlon: float, dlat: float) -> None:
    """Give a neighbouring pump's village its own ids and move it to that pump's command area."""
    if pid == "P1":
        return
    for h in vil.households:
        h.id = f"{pid}{h.id}"
        h.plots = [f"{pid}{x}" for x in h.plots]
    for p in vil.plots:
        p.id, p.household = f"{pid}{p.id}", f"{pid}{p.household}"
        p.lon, p.lat = p.lon + dlon, p.lat + dlat


def _pump_history(pid: str, vseed: int, ledger_from: date, day: date) -> list[Receipt]:
    """Run SinchaiSlot (policy D) on one pump's village up to the day before the demo; its receipts.
    Runs in a worker process so the three pumps simulate in parallel."""
    dlon, dlat = C.get("cluster_pump_offsets_deg").get(pid, (0.0, 0.0))
    vil = make_village(vseed)
    _relabel(vil, pid, dlon, dlat)
    pv_act = simdata.pv_actual()
    pv_fc = _with_persistence_fill(pv_act, simdata.forecast_pv())
    last = day - timedelta(days=1)
    reqs = F.field_demand(vil, simdata.daily_weather(), ledger_from, last)
    policy = P.SinchaiSlot() if pid == MACHINES_AT else P.SinchaiSlot(loads=frozenset())
    st = E.run_year(policy, vil, reqs, E.build_year_data(pv_act, pv_fc, ledger_from, last), with_budget=True)
    return _receipts_of(pid, st, {r.id: r for r in reqs})


def _receipts_of(pid: str, st: E.State, reqs: dict) -> list[Receipt]:
    """One receipt for every run of the pump or of a machine, at the time it ran. Plots that share an hour follow each
    other; a run that goes on in the next hour stays one receipt."""
    tariff = C.get("sinchaislot_tariff_rs_per_m3")
    runs: list[dict] = []
    last: dict[str, dict] = {}
    logs = [{**x, "kind": "water"} for x in st.slot_log if x["m3"] > 0.01] + [{**x, "req": None, "m3": 0.0} for x in st.machine_log]
    for x in sorted(logs, key=lambda x: (x["day"], x["slot"], x["at"], x["kind"])):
        a = datetime.combine(x["day"], datetime.min.time()) + timedelta(hours=E.SLOT_HOURS[x["slot"]] + x["at"], minutes=30)
        b, run = a + timedelta(hours=x["h"]), last.get(x["kind"])
        # The charger takes what is left over all day long: one receipt a day.
        same = run is not None and run["req"] == x["req"] and run["day"] == x["day"] and (
            x["kind"] == "battery" or a - run["end"] < timedelta(minutes=1))
        if same and run is not None:
            run.update(end=b, kwh=run["kwh"] + x["kwh"], m3=run["m3"] + x["m3"])
        else:
            last[x["kind"]] = {"kind": x["kind"], "req": x["req"], "day": x["day"], "start": a, "end": b, "kwh": x["kwh"], "m3": x["m3"]}
            runs.append(last[x["kind"]])
    out, pumped = [], 0.0
    for run in runs:
        start, end = (_minute(run[k]) for k in ("start", "end"))
        if run["kwh"] < 0.02 or start == end:  # less than a minute
            continue
        if run["kind"] == "water":
            r = reqs[run["req"]]
            out.append(make_water_receipt("", r.id, pid, r.plot, r.household, r.tenant, start, end, run["kwh"], run["m3"],
                                          tariff if not r.owner else 0.0, m3_meter=run["m3"], m3_drive=_drive_count(run["m3"], pumped),
                                          owner=r.owner))
            pumped += run["m3"]
        else:
            out.append(make_load_receipt("", run["kind"], pid, start, end, run["kwh"]))
    return out


def _drive_count(m3: float, pumped: float) -> float:
    """What the drive made of water the meter counted: up to 3% beside it, swinging as the simulated meter does."""
    return m3 * (1 - SimFlowMeter.error * math.sin(2 * math.pi * pumped / 50))


def _minute(t: datetime) -> str:
    return (t + timedelta(seconds=30)).isoformat(timespec="minutes")


def _ask(vil, pid: str, weather, day: date) -> list[IrrRequest]:
    """The waterings that the crops around one pump ask for in the days around the demo day, and those of the farmers who rang."""
    waits = {h: wait for calls in rang(pid) for h, wait in calls.items()}
    reqs = [r for r in demand_trace(vil, weather, day - timedelta(days=4), day + timedelta(days=3)) if r.household not in waits]
    for p in vil.plots:
        if (wait := waits.get(p.household)) is not None:
            m3 = C.get("buyer_depth_mm") * 10 * p.area_ha
            reqs.append(IrrRequest(f"R-{p.id}", p.id, p.household, False, False, "wheat", "mid", day, day + timedelta(days=wait), m3 / 10 / p.area_ha, m3))
    return reqs


def _morning(s, pid: str, vil, reqs: list, demo: dict, used_m3: float) -> list[str]:
    """The bookings of the demo day: the farmers who rang and were told yes. Returns the plots that were told no."""
    day = demo["date"]
    today = sum(p * water_m3(half_hour_series(demo[q]), 0, SLOT_MIN, DAY_START_H)
                for p, q in ((0.3, "pv_q10_kw"), (0.4, "pv_q50_kw"), (0.3, "pv_q90_kw")))
    later = sum(demo["recent_days_m3"]) / len(demo["recent_days_m3"])
    cap = WaterBudget.for_cluster().season_cap(season_of(date.fromisoformat(day))) - used_m3
    prefix = "" if pid == "P1" else pid
    before, this_morning = rang(pid)
    asked = [r for r in reqs if r.household in {**before, **this_morning} and r.day.isoformat() <= day <= r.deadline.isoformat()]
    fields = [Field(r.plot, round(r.gross_m3, 1), days_left(r.deadline.isoformat(), day)) for r in asked]
    if pid == "P1":  # Ramesh rings during the demo; the rule counts his field like the others, so his place is not given away
        p = s.query(db.Plot).filter(db.Plot.farmer_id == RAMESH_ID).one()
        fields.append(Field(p.id, p.need_m3, days_left(p.need_by, day)))
    early = {r.plot for r in asked if r.household in before}
    kept = choose([f for f in fields if f.id in early], today, later, cap)
    yes = choose([replace(f, promised=f.id in kept) for f in fields if f.id in kept or f.id not in early], today, later, cap)
    promised = [f for f in fields if f.id in yes]
    n = 0
    for r, f in zip(asked, fields, strict=False):
        if f.id not in yes:
            continue
        n += 1
        paid = pid == "P1" or n % 3 != 0
        s.add(db.Booking(id=f"B{day[5:7]}{day[8:10]}{prefix}{n:03d}", farmer_id=r.household, plot_id=r.plot, pump_id=pid, day=day,
                         m3_requested=f.m3, price_rs=round(f.m3 * C.get("sinchaislot_tariff_rs_per_m3"), 0),
                         status="paid" if paid else "confirmed", paid=paid, channel=["ivr", "whatsapp", "mitra", "ussd"][n % 4],
                         finish_by=day_name(ready_in(f, promised, [SURE * today, SURE * later]) or 0, day)))
    told_no = [f.id for f in fields if f.id not in yes]
    for p in s.query(db.Plot).filter(db.Plot.id.in_(told_no)).all():
        per = m3_per_kattha(p, p.need_m3)
        s.add(db.Refusal(day=day, at="06:00", farmer_id=p.farmer_id, plot_id=p.id, pump_id=pid, crop=p.crop, m3=round(p.need_m3, 1),
                         kattha=in_kattha(per, p.need_m3)[0], need_by=p.need_by or day, seeded=True))
    s.commit()
    return told_no


def seed(ledger_from: date = date(2023, 3, 1), verbose: bool = True) -> dict:
    db.reset_engine()
    db.init_db(drop=True)
    proof = load_proof()
    day = date.fromisoformat(proof["demo_day"]["date"])
    dw = simdata.daily_weather()
    offsets = C.get("cluster_pump_offsets_deg")
    n_farmers = n_plots = 0

    from concurrent.futures import ProcessPoolExecutor

    simdata.ensure_forecasts()  # made once here, or each of the workers below would train the same forecast
    with ProcessPoolExecutor(max_workers=len(PUMPS)) as pool:
        past = dict(zip((p[0] for p in PUMPS), pool.map(_pump_history, *zip(*((p[0], p[1], ledger_from, day) for p in PUMPS), strict=True)),
                        strict=True))
    season = season_start(day).isoformat()
    told_no: list[str] = []
    coming: dict[str, list[dict]] = {}
    with db.session() as s:
        for k_pump, (pid, vseed, pname, operator) in enumerate(PUMPS):
            dlon, dlat = offsets.get(pid, (0.0, 0.0))
            vil = make_village(vseed)
            _relabel(vil, pid, dlon, dlat)
            reqs = _ask(vil, pid, dw, day)
            s.add(db.Pump(id=pid, name=pname, kwp=C.get("pv_kwp"), lon=C.get("map_lon") + dlon,
                          lat=C.get("map_lat") + dlat, operator=operator))
            for i, h in enumerate(vil.households):
                is_r = h.id == RAMESH_ID
                s.add(db.Farmer(id=h.id, display_name=name_of(i, k_pump),
                                phone_hash=phone_hash(i + 100 * k_pump),
                                language="mai" if is_r else h.language, tenant=True if is_r else h.tenant,
                                owner=h.owner, balance_rs=0.0))
            called = {h for calls in rang(pid) for h in calls}
            coming.update(coming_waterings(vil, dw, day, called | {RAMESH_ID}))  # these get their water in the days of the demo
            for p in vil.plots:
                crop, stage = crop_on(p, day)
                # What still needs water from this pump: the fields that rang, and those that fall due from today on.
                due = next((r for r in reqs if r.plot == p.id and r.deadline >= day and (r.household in called or r.day >= day)), None)
                need, need_by = (due.gross_m3, due.deadline) if due else (0.0, day + timedelta(days=int(C.get("request_window_days"))))
                if due:  # farmers sow some days apart, so the crop that asks is the one that counts, not the calendar's
                    crop, stage = due.crop, due.stage
                if p.household == RAMESH_ID:
                    # Persona: Ramesh, tenant on six kattha of wheat at grain filling, one watering as farmers here buy it.
                    crop, stage, p.area_ha = "wheat", "mid", RAMESH_KATTHA / C.get("katha_per_ha")
                    need = C.get("buyer_depth_mm") * 10 * p.area_ha
                    need_by = day + timedelta(days=int(C.get("request_window_days")))
                s.add(db.Plot(id=p.id, farmer_id=p.household, pump_id=pid, area_ha=round(p.area_ha, 4), crop=crop,
                              stage=stage, lon=p.lon, lat=p.lat, geojson=plot_square(p.lon, p.lat, p.area_ha),
                              need_m3=round(need, 1), need_by=need_by.isoformat()))
            n_farmers += len(vil.households)
            n_plots += len(vil.plots)
            s.commit()
            used = sum(r.m3 for r in past[pid] if r.kind == "water" and r.start >= season)
            told_no += _morning(s, pid, vil, reqs, proof["demo_day"], used)
        s.merge(db.Memory(farmer_id="H00", key=NO_PLACE, value=told_no))
        s.merge(db.Memory(farmer_id="H00", key=COMING, value=coming))
        s.commit()

        # Paani Khata sellers. All burn diesel: we start only where no farm power is in reach (docs/pilot.md).
        sellers = [("S1", "Bhola Yadav (diesel)", "diesel", 120, 20), ("S2", "Raju Sahni (diesel)", "diesel", 130, 21),
                   ("S3", "Gopal Paswan (diesel)", "diesel", 120, 19)]
        for k, (sid, nm, kind, rate, flow) in enumerate(sellers):
            ang = k * 1.6
            s.add(db.Seller(id=sid, display_name=nm, kind=kind, rate_rs_per_h=rate, flow_m3h=flow,
                            lon=C.get("map_lon") + 0.006 * math.cos(ang), lat=C.get("map_lat") + 0.005 * math.sin(ang)))
        s.commit()

        _seed_history_extras(s, day)

        history: list[Receipt] = [r for rs in past.values() for r in rs]
        # One hash chain for the cluster, in time order.
        history.sort(key=lambda r: (r.start, r.pump_id, r.kind, r.booking_id or ""))
        for k, rec in enumerate(history, start=1):
            rec.receipt_id = f"R{k:06d}"
        ledger_service.append_many(s, history)
        n_ledger = s.query(db.LedgerRow).count()
        n_book = s.query(db.Booking).count()
        save_snapshot(s)
    db.refresh_geometry()
    out = {"demo_day": day.isoformat(), "pumps": len(PUMPS), "farmers": n_farmers, "plots": n_plots,
           "bookings": n_book, "ledger_rows": n_ledger, "label": "SIMULATED village on REAL weather"}
    if verbose:
        print(out)
    return out


def main() -> None:
    seed()


if __name__ == "__main__":
    main()
