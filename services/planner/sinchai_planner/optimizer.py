"""Surya Planner optimiser: two-stage stochastic MILP solved with HiGHS.

First stage (decided now, executed by the edge controller):
    x[r,t]   booking r is served by the pump in slot t                      (binary)
    m[t]     flour mill runs in slot t                                       (binary)
    c[t]     chaff cutter runs in slot t                                     (binary)
Second stage (per solar scenario s = P10 / P50 / P90):
    w[r,t,s] water delivered to booking r in slot t, m3                     (continuous)
    em[t,s]  energy to the mill, kWh;  ec[t,s] chaff cutter;  eb[t,s] battery packs
    sh[h,s]  shortfall of household h below its fair volume                (continuous)

Constraints
    * one machine on the solar bus per slot (pump booking, mill or chaff cutter)
    * water per slot <= pump flow at the scenario's solar power (pump curve, MPPT)
    * per-booking crop-water cap (FAO-56 remaining need)
    * cluster water budget, hard, in every scenario
    * households with a booking due today get at least one slot (hard, pre-checked feasible)
    * secondary loads only use what the pump leaves; mill and cutter need their minimum power
    * operator hours for attended machines (pump starts, mill, cutter); battery charging unattended

Objective (expectation over scenarios, lexicographic weights so water always comes first):
    W_WATER * sum(priority_r * w) - W_FAIR * sum(sh) + Rs value of mill, cutter and battery energy
    - small start penalty to keep each farmer's slots contiguous.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import highspy
import numpy as np
from sinchai_devices.physics import PumpModel, default_pump

W_WATER = 1000.0  # per m3 * priority; dominates any secondary-load value per kWh
W_FAIR = 500.0  # per m3 of fair-share shortfall
FEASIBLE = 2  # HiGHS kSolutionStatusFeasible: the solver holds a plan that keeps every rule


@dataclass
class Request:
    id: str
    household: str
    remaining_m3: float
    priority: float = 1.0  # FAO-56 stress weighting, >= 1 when urgent
    due_today: bool = False
    tenant: bool = False
    allowed_slots: list[int] | None = None  # None = all operator slots


@dataclass
class Scenario:
    name: str
    prob: float
    pv_kw: np.ndarray  # mean available DC power per slot


@dataclass
class Loads:
    mill_backlog_kg: float = 0.0
    mill_kwh_per_kg: float = 0.07
    mill_min_kw: float = 2.0
    mill_max_kw: float = 3.7
    mill_value_rs_per_kwh: float = 0.0
    chaff_hours: float = 0.0
    chaff_kw: float = 1.5
    chaff_value_rs_per_kwh: float = 0.0
    battery_kwh_demand: float = 0.0
    battery_max_kw: float = 2.0
    battery_value_rs_per_kwh: float = 0.0
    wait_until: dict[str, int] = field(default_factory=dict)  # machine -> first slot it may run again after too little sun


@dataclass
class PlanInput:
    slot_starts: list[str]  # ISO times, for labelling
    slot_h: float
    scenarios: list[Scenario]
    requests: list[Request]
    loads: Loads = field(default_factory=Loads)
    budget_remaining_m3: float = float("inf")
    operator_slots: list[int] | None = None  # slots in Saur Mitra working hours
    fair_m3: dict[str, float] | None = None  # household -> fair volume today
    frozen: dict[int, str] | None = None  # slot -> "req:<id>" | "mill" | "chaff" | "idle"
    changeover_rs: float = 0.0  # cost of each time a machine starts: contactor wear and the operator's minutes
    piece_m3: float = 0.15  # a field is cut into two pieces only when that brings so much more water (times its priority)
    water_early: float = 0.0  # cost per m3 and priority for each slot it waits: the most urgent field gets the surest sun
    # Keep no half hour for a field beyond what the expected sun needs, and none for a machine the expected sun cannot turn.
    # Then the times read out to farmers are the expected ones; when the sun turns out weaker, the day is planned again.
    expected_times: bool = False
    time_limit_s: float = 10.0
    mip_rel_gap: float = 1e-3


@dataclass
class SlotPlan:
    slot: int
    start: str
    action: str  # "req:<id>" | "mill" | "chaff" | "idle"
    household: str | None
    water_m3: dict[str, float]  # per scenario
    mill_kwh: dict[str, float]
    chaff_kwh: dict[str, float]
    battery_kwh: dict[str, float]
    pv_kw: dict[str, float]


@dataclass
class Plan:
    slots: list[SlotPlan]
    served_m3: dict[str, dict[str, float]]  # request -> scenario -> m3
    status: str
    objective: float
    mip_gap: float
    solve_s: float
    n_binaries: int
    n_constraints: int

    def expected_water(self, req_id: str) -> float:
        return self.served_m3.get(req_id, {}).get("P50", 0.0)

    def assignment(self) -> dict[int, str]:
        return {s.slot: s.action for s in self.slots}

    def total(self, kind: str, scenario: str = "P50") -> float:
        attr = {"water": "water_m3", "mill": "mill_kwh", "chaff": "chaff_kwh", "battery": "battery_kwh"}[kind]
        return float(sum(getattr(s, attr)[scenario] for s in self.slots))


def _sun(s: Scenario) -> np.ndarray:
    """A gap in the forecast counts as no sun, never as an unknown that would stop the solver."""
    return np.clip(np.nan_to_num(np.asarray(s.pv_kw, dtype=float), nan=0.0, posinf=0.0, neginf=0.0), 0.0, None)


def by_rule(inp: PlanInput, pump: PumpModel, why: str, solve_s: float) -> Plan:
    """The plan without the solver: due and most stressed fields first, one after the other, then the machines.
    Keeps every limit the solver keeps; it only gives up on finding the best order."""
    L, dt = inp.loads, inp.slot_h
    T = len(inp.slot_starts)
    op = set(range(T)) if inp.operator_slots is None else set(inp.operator_slots)
    frozen = inp.frozen or {}
    pv = {s.name: _sun(s) for s in inp.scenarios}
    q = {n: pump.flow_for_power(p) * dt for n, p in pv.items()}
    mid = "P50" if "P50" in pv else inp.scenarios[len(inp.scenarios) // 2].name
    need = {r.id: r for r in inp.requests if r.remaining_m3 > 1e-6}
    left = {(rid, n): r.remaining_m3 for rid, r in need.items() for n in pv}
    budget = {n: max(inp.budget_remaining_m3, 0.0) for n in pv}
    queue = sorted(need.values(), key=lambda r: (not r.due_today, -r.priority, r.id))
    backlog = {n: L.mill_backlog_kg * L.mill_kwh_per_kg for n in pv}
    packs = {n: L.battery_kwh_demand for n in pv}
    cutter = L.chaff_hours - sum(dt for a in frozen.values() if a == "chaff")
    kept = {a[4:] for a in frozen.values() if a.startswith("req:")}
    waiting = {r.household for r in queue if r.due_today} - {need[i].household for i in kept if i in need}
    open_slots = [t for t in range(T) if t in op and t not in frozen and q[mid][t] > 1e-6]
    slots: list[SlotPlan] = []
    for t in range(T):
        sun = float(pv[mid][t])
        action = frozen.get(t)
        if action is None and t in op:
            can = [r for r in queue if left[r.id, mid] > 1e-6 and budget[mid] > 1e-6 and q[mid][t] > 1e-6
                   and (r.allowed_slots is None or t in r.allowed_slots)]
            # Everybody due today gets a turn before anybody's second one takes the last of the sun.
            if sum(1 for u in open_slots if u >= t) <= len(waiting):
                can = [r for r in can if r.household in waiting] or can
            nxt = can[0] if can else None
            if nxt:
                waiting.discard(nxt.household)
                action = f"req:{nxt.id}"
            elif backlog[mid] > 1e-6 and sun >= L.mill_min_kw and t >= L.wait_until.get("mill", 0):
                action = "mill"
            elif cutter >= dt - 1e-9 and sun >= L.chaff_kw and t >= L.wait_until.get("chaff", 0):
                action = "chaff"
                cutter -= dt
        action = action or "idle"
        rid = action[4:] if action.startswith("req:") else None
        if rid is not None and rid not in need:
            action, rid = "idle", None
        water, mill, chaff, battery = {}, {}, {}, {}
        for n, p in pv.items():
            kw = float(p[t])
            water[n] = min(float(q[n][t]), left[rid, n], budget[n]) if rid is not None else 0.0
            if rid is not None:
                left[rid, n] -= water[n]
            budget[n] -= water[n]
            mill[n] = min(min(kw, L.mill_max_kw) * dt, backlog[n]) if action == "mill" and kw >= L.mill_min_kw else 0.0
            backlog[n] -= mill[n]
            chaff[n] = L.chaff_kw * dt if action == "chaff" and kw >= L.chaff_kw else 0.0
            spare = kw * dt - mill[n] - chaff[n] - (min(kw, pump.rated_kw) * dt if rid is not None else 0.0)
            battery[n] = max(min(spare, L.battery_max_kw * dt, packs[n]), 0.0)
            packs[n] -= battery[n]
        slots.append(SlotPlan(slot=t, start=inp.slot_starts[t], action=action,
                              household=need[rid].household if rid is not None else None, water_m3=water,
                              mill_kwh=mill, chaff_kwh=chaff, battery_kwh=battery,
                              pv_kw={n: float(p[t]) for n, p in pv.items()}))
    served = {rid: {n: r.remaining_m3 - left[rid, n] for n in pv} for rid, r in need.items()}
    return Plan(slots=slots, served_m3=served, status=f"Simple rule ({why.lower()})", objective=0.0, mip_gap=0.0,
                solve_s=solve_s, n_binaries=0, n_constraints=0)


def solve(inp: PlanInput, pump: PumpModel | None = None) -> Plan:
    pump = pump or default_pump()
    T = len(inp.slot_starts)
    S = inp.scenarios
    R = [r for r in inp.requests if r.remaining_m3 > 1e-6]
    L = inp.loads
    dt = inp.slot_h
    op = set(range(T)) if inp.operator_slots is None else set(inp.operator_slots)
    frozen = inp.frozen or {}

    pv = {s.name: _sun(s) for s in S}
    qcap = {n: pump.flow_for_power(p) * dt for n, p in pv.items()}  # m3 per slot
    pump_kw = {n: np.minimum(p, pump.rated_kw) for n, p in pv.items()}
    best_q = np.max(np.vstack(list(qcap.values())), axis=0)

    h = highspy.Highs()
    h.silent()
    h.setOptionValue("time_limit", inp.time_limit_s)
    h.setOptionValue("mip_rel_gap", inp.mip_rel_gap)
    h.setOptionValue("random_seed", 1)
    h.setOptionValue("threads", 1)

    obj: Any = 0
    n_bin = 0
    x: dict[tuple[int, int], Any] = {}
    for i, r in enumerate(R):
        allowed = set(r.allowed_slots) if r.allowed_slots is not None else set(range(T))
        for t in range(T):
            ub = 1.0 if (t in allowed and t in op and best_q[t] > 1e-6) else 0.0
            fz = frozen.get(t)
            if fz is not None:
                ub = 1.0 if fz == f"req:{r.id}" else 0.0
            lb = 1.0 if (fz == f"req:{r.id}" and ub > 0) else 0.0
            if ub > 0:
                x[i, t] = h.addVariable(lb=lb, ub=ub, type=highspy.HighsVarType.kInteger)
                n_bin += 1

    def _mach(kind: str, ok) -> dict[int, Any]:
        nonlocal n_bin
        out = {}
        for t in range(T):
            fz = frozen.get(t)
            allowed = ok(t) and t in op and t >= L.wait_until.get(kind, 0)
            if fz is not None:
                allowed = fz == kind
            if allowed:
                out[t] = h.addVariable(lb=1.0 if fz == kind else 0.0, ub=1, type=highspy.HighsVarType.kInteger)
                n_bin += 1
        return out

    mill_on = L.mill_backlog_kg > 0
    sun = pv["P50"] if inp.expected_times and "P50" in pv else np.max(np.vstack(list(pv.values())), axis=0)
    m = _mach("mill", lambda t: mill_on and sun[t] >= L.mill_min_kw)
    c = _mach("chaff", lambda t: L.chaff_hours > 0 and sun[t] >= L.chaff_kw)

    # One machine per slot on the solar bus.
    for t in range(T):
        terms = [x[i, t] for i in range(len(R)) if (i, t) in x]
        if t in m:
            terms.append(m[t])
        if t in c:
            terms.append(c[t])
        if len(terms) > 1:
            h.addConstr(sum(terms) <= 1)
    if c:
        # Hours it has already run today count, but can never make the rest of the day impossible.
        ran = sum(dt for a in frozen.values() if a == "chaff")
        h.addConstr(sum(c.values()) * dt <= max(L.chaff_hours, ran))

    # Households with a booking due today get at least one slot.
    due_hh: dict[str, list[int]] = {}
    for i, r in enumerate(R):
        if r.due_today:
            due_hh.setdefault(r.household, []).append(i)
    usable = sum(1 for t in range(T) if t in op and best_q[t] > 1e-6 and t not in frozen)
    guaranteed = sorted(due_hh, key=lambda hh: (not any(R[i].tenant for i in due_hh[hh]), hh))[:usable]
    for hh in guaranteed:
        terms = [x[i, t] for i in due_hh[hh] for t in range(T) if (i, t) in x]
        if terms:
            h.addConstr(sum(terms) >= 1)

    # Contiguity: penalise starts.
    for i in range(len(R)):
        for t in range(T):
            if (i, t) not in x:
                continue
            st = h.addVariable(lb=0, ub=1)
            prev = x.get((i, t - 1))
            h.addConstr(st >= x[i, t] - (prev if prev is not None else 0))
            obj = obj - W_WATER * inp.piece_m3 * st

    if inp.changeover_rs:
        for on in (m, c):
            for t, v in on.items():
                st = h.addVariable(lb=0, ub=1)
                h.addConstr(st >= v - on.get(t - 1, 0))
                obj = obj - inp.changeover_rs * st

    tight = inp.expected_times and inp.budget_remaining_m3 >= sum(r.remaining_m3 for r in R)
    w: dict[tuple[int, int, str], Any] = {}
    served: dict[tuple[int, str], Any] = {}
    em: dict[tuple[int, str], Any] = {}
    ec: dict[tuple[int, str], Any] = {}
    eb: dict[tuple[int, str], Any] = {}
    for s in S:
        n = s.name
        for (i, t), xv in x.items():
            wv = h.addVariable(lb=0, ub=float(qcap[n][t]))
            h.addConstr(wv <= float(qcap[n][t]) * xv)
            if tight and n == "P50" and t not in frozen:
                h.addConstr(wv >= min(0.3 * float(qcap[n][t]), 0.9 * R[i].remaining_m3) * xv)
            w[i, t, n] = wv
            if inp.water_early:
                obj = obj - s.prob * inp.water_early * R[i].priority * t * wv
        for i, r in enumerate(R):
            terms = [w[i, t, n] for t in range(T) if (i, t, n) in w]
            if not terms:
                continue
            sv = h.addVariable(lb=0, ub=r.remaining_m3)
            h.addConstr(sv == sum(terms))
            served[i, n] = sv
            obj = obj + s.prob * W_WATER * r.priority * sv
        all_w = [w[k] for k in w if k[2] == n]
        if all_w and np.isfinite(inp.budget_remaining_m3):
            h.addConstr(sum(all_w) <= max(inp.budget_remaining_m3, 0.0))
        # Fair-share shortfall.
        if inp.fair_m3:
            for hh, fair in inp.fair_m3.items():
                idx = [i for i, r in enumerate(R) if r.household == hh]
                terms = [served[i, n] for i in idx if (i, n) in served]
                if not terms or fair <= 0:
                    continue
                sh = h.addVariable(lb=0, ub=fair)
                h.addConstr(sh >= fair - sum(terms))
                obj = obj - s.prob * W_FAIR * sh
        # Secondary loads use what the pump leaves.
        for t in range(T):
            p = float(pv[n][t])
            pump_on = [x[i, t] for i in range(len(R)) if (i, t) in x]
            avail = p * dt
            pump_draw = float(pump_kw[n][t]) * dt
            if t in m:
                cap = min(p, L.mill_max_kw) * dt if p >= L.mill_min_kw else 0.0
                v = h.addVariable(lb=0, ub=cap)
                h.addConstr(v <= cap * m[t])
                em[t, n] = v
                obj = obj + s.prob * L.mill_value_rs_per_kwh * v
            if t in c:
                cap = L.chaff_kw * dt if p >= L.chaff_kw else 0.0
                v = h.addVariable(lb=0, ub=cap)
                h.addConstr(v <= cap * c[t])
                ec[t, n] = v
                obj = obj + s.prob * L.chaff_value_rs_per_kwh * v
            if L.battery_kwh_demand > 0 and p > 0:
                v = h.addVariable(lb=0, ub=min(L.battery_max_kw, p) * dt)
                used = []
                if pump_on:
                    used.append(pump_draw * sum(pump_on))
                if (t, n) in em:
                    used.append(em[t, n])
                if (t, n) in ec:
                    used.append(ec[t, n])
                if used:
                    h.addConstr(v + sum(used) <= avail)
                eb[t, n] = v
                obj = obj + s.prob * L.battery_value_rs_per_kwh * v
        mill_terms = [em[t, n] for t in range(T) if (t, n) in em]
        if mill_terms:
            h.addConstr(sum(mill_terms) <= L.mill_backlog_kg * L.mill_kwh_per_kg)
        bat_terms = [eb[t, n] for t in range(T) if (t, n) in eb]
        if bat_terms:
            h.addConstr(sum(bat_terms) <= L.battery_kwh_demand)

    h.maximize(obj)
    t0 = time.perf_counter()
    h.run()
    solve_s = time.perf_counter() - t0
    status = h.modelStatusToString(h.getModelStatus())
    info = h.getInfo()
    if h.getNumCol() and info.primal_solution_status != FEASIBLE:
        # No plan found in time, or two promises that cannot both be kept. A village never gets an empty day.
        return by_rule(inp, pump, status, solve_s)
    sol = h.getSolution()
    vals = np.asarray(sol.col_value)

    def val(v) -> float:
        return float(vals[v.index]) if v is not None else 0.0

    slots: list[SlotPlan] = []
    for t in range(T):
        action = "idle"
        household: str | None = None
        for i, r in enumerate(R):
            if (i, t) in x and val(x[i, t]) > 0.5:
                action, household = f"req:{r.id}", r.household
        if t in m and val(m[t]) > 0.5:
            action = "mill"
        if t in c and val(c[t]) > 0.5:
            action = "chaff"
        wd = {}
        for s in S:
            wd[s.name] = sum(val(w[i, t, s.name]) for i in range(len(R)) if (i, t, s.name) in w)
        slots.append(
            SlotPlan(
                slot=t,
                start=inp.slot_starts[t],
                action=action,
                household=household,
                water_m3=wd,
                mill_kwh={s.name: val(em.get((t, s.name))) for s in S},
                chaff_kwh={s.name: val(ec.get((t, s.name))) for s in S},
                battery_kwh={s.name: val(eb.get((t, s.name))) for s in S},
                pv_kw={s.name: float(pv[s.name][t]) for s in S},
            )
        )
    served_out = {r.id: {s.name: val(served.get((i, s.name))) for s in S} for i, r in enumerate(R)}
    return Plan(
        slots=slots,
        served_m3=served_out,
        status=status,
        objective=float(h.getObjectiveValue()),
        mip_gap=float(info.mip_gap),
        solve_s=solve_s,
        n_binaries=n_bin,
        n_constraints=int(h.getNumRow()),
    )


def scenarios_from_quantiles(q10: np.ndarray, q50: np.ndarray, q90: np.ndarray) -> list[Scenario]:
    """Three-point scenario set from P10/P50/P90 power (Swanson's rule weights 0.3/0.4/0.3)."""
    return [
        Scenario("P10", 0.3, np.asarray(q10)),
        Scenario("P50", 0.4, np.asarray(q50)),
        Scenario("P90", 0.3, np.asarray(q90)),
    ]
