"""Policies A-D plus ablations used for the honest comparison.

A  Owner-only        pump serves the owner's plots only; everyone else buys diesel water.
B  Chakhaji          owner sells water by the hour, first come first served, owner first. PRIMARY BASELINE
C  Metered queue     fixed per-m3 tariff, metered, FIFO; flour mill runs first-come when the pump is idle.
N  Notebook          our promise with paper and pencil: the last seven days' water instead of a forecast, the field that
                     dries out first goes first, no optimiser and no new plan during the day. Same cap, mill and cutter.
D  SinchaiSlot       forecast (P10/P50/P90) + stochastic MILP + energy router (mill, chaff cutter, battery
                     packs) + groundwater budget + fairness, with intraday re-planning.
Ablations
  C+loads            C with the same chaff cutter and battery packs, run greedily (isolates the planner)
  D-persistence      D planning on yesterday's sun instead of the forecast
  D-oracle           D planning on the actual sun (upper bound)
  D-noisy            D with a degraded forecast (stress test)
"""

from __future__ import annotations

import math

import numpy as np
from sinchai_planner import nowcast
from sinchai_planner.optimizer import Loads, PlanInput, Request, Scenario, solve
from sinchai_planner.promise import SURE, Field, promises

from .engine import SLOT_HOURS, DayInputs, Policy, State, expected_starts


def day_water_m3(pump, pv_kw: np.ndarray, slots: list[int]) -> float:
    """Water this sun could lift in the hours somebody is at the pump, m3."""
    flow = pump.flow_for_power(np.minimum(pv_kw, pump.rated_kw))
    return float(sum(flow[t] for t in slots))


def _fifo(st: State, owner_first: bool = False) -> list[str]:
    items = sorted(st.pending.values(), key=lambda p: (not p.req.owner if owner_first else False, p.req.day, p.req.id))
    return [p.req.id for p in items if p.remaining > 1e-6]


class OwnerOnly(Policy):
    name = "A_owner_only"
    owner_only = True
    metered = True
    tariff_attr = "tariff_d"

    def slot_plan(self, st, di, t):
        if t not in st.cfg.operator_slots:
            return "idle", []
        return ("water", _fifo(st)) if st.pending else ("idle", [])


class Chakhaji(Policy):
    name = "B_chakhaji"
    hourly_billing = True
    metered = False
    owner_first = True

    def slot_plan(self, st, di, t):
        if t not in st.cfg.operator_slots:
            return "idle", []
        q = _fifo(st, owner_first=True)
        return ("water", q) if q else ("idle", [])


class ChakhajiPlusLoads(Chakhaji):
    """The owner sells water by the hour as today, and runs the same mill and cutter when nobody asks for water."""

    name = "B_plus_loads"
    loads = frozenset({"mill", "chaff", "battery"})

    def slot_plan(self, st, di, t):
        action, q = super().slot_plan(st, di, t)
        if action == "water" and di.pv[t] > st.pump.p_cutoff_kw:
            return action, q
        if t not in st.cfg.operator_slots:
            return "idle", []
        return ("mill", []) if st.mill_queue else ("chaff", []) if st.chaff_left_h > 0 else ("idle", [])


class MeteredQueue(Policy):
    name = "C_metered_queue"
    loads = frozenset({"mill"})
    tariff_attr = "tariff_c"

    def slot_plan(self, st, di, t):
        if t not in st.cfg.operator_slots:
            return "idle", []
        q = _fifo(st)
        if q and di.pv[t] > st.pump.p_cutoff_kw:
            return "water", q
        if st.mill_queue:
            return "mill", []
        return "idle", []


class MeteredQueuePlusLoads(MeteredQueue):
    name = "C_plus_loads"
    loads = frozenset({"mill", "chaff", "battery"})

    def slot_plan(self, st, di, t):
        action, q = super().slot_plan(st, di, t)
        if action == "idle" and t in st.cfg.operator_slots and st.chaff_left_h > 0:
            return "chaff", []
        return action, q


class SinchaiSlot(Policy):
    """Policy D. Plans each morning on the forecast, re-plans intraday when the sun departs from it."""

    name = "D_sinchaislot"
    loads = frozenset({"mill", "chaff", "battery"})
    tariff_attr = "tariff_d"
    forecast = "model"  # "model" | "persistence" | "oracle" | "noisy"
    # sure: the share of the expected water that is promised; None promises everybody everything (the ablation).
    # finish_first: water goes by the order of the promises (_turn), whatever field the plan names for the hour.
    # Both were chosen on 2022-23 weather (sinchai_sim.tuning), not on the years that are compared.

    def __init__(self, forecast: str | None = None, noise_sd: float = 0.35, seed: int = 0,
                 loads: frozenset[str] | None = None, sure: float | None = SURE, finish_first: bool = True):
        if loads is not None:
            self.loads = loads
        self.sure = sure
        self.finish_first = finish_first
        if forecast:
            self.forecast = forecast
            self.name = {"model": "D_sinchaislot", "persistence": "D_persistence", "oracle": "D_oracle",
                         "noisy": "D_noisy"}[forecast]
        self.noise_sd = noise_sd
        self.rng = np.random.default_rng(seed)
        self.plan_actions: dict[int, str] = {}
        self.plan_orders: dict[int, list[str]] = {}
        self.scen: list[Scenario] = []
        self.replans_today = 0
        self.promised: set[str] = set()
        self.rank: list[str] = []
        self.left_out: set[str] = set()  # households whose last field was not finished
        self.recent_m3: list[float] = []  # water the measured sun could have pumped on the last seven days
        self.recent_sun: list[np.ndarray] = []
        self._today: np.ndarray | None = None
        self._seen = 0

    # ---- forecast scenarios ----
    def _scenarios(self, di: DayInputs) -> list[Scenario]:
        if self.forecast == "oracle":
            return [Scenario("P50", 1.0, di.pv.copy())]
        if self.forecast == "persistence":
            return [Scenario("P50", 1.0, di.persist.copy())]
        q10, q50, q90 = di.q10.copy(), di.q50.copy(), di.q90.copy()
        if self.forecast == "noisy":
            f = float(np.exp(self.rng.normal(0, self.noise_sd)))
            q10, q50, q90 = q10 * f, q50 * f, q90 * f
        return [Scenario("P10", 0.3, q10), Scenario("P50", 0.4, q50), Scenario("P90", 0.3, q90)]

    def _solve(self, st: State, di: DayInputs, from_slot: int, frozen_action: dict[int, str] | None = None):
        cfg = st.cfg
        reqs = []
        for p in st.pending.values():
            if p.remaining <= 1e-6:
                continue
            waited, due = (di.day - p.req.day).days, di.day >= p.req.deadline
            yes = p.req.id in self.promised
            prio = 1.0 + 0.5 * waited + (4.0 if yes else 0.0) + (1.5 if yes and due else 0.0) + \
                (2.0 if p.first_water is not None else 0.0)  # a field that has been started is finished first
            reqs.append(Request(p.req.id, p.req.household, p.remaining, prio, due_today=yes and due, tenant=p.req.tenant))
        tot = sum(r.remaining_m3 for r in reqs)
        mill_kg = sum(k for k, _ in st.mill_queue)
        loads = Loads(
            mill_backlog_kg=mill_kg, mill_kwh_per_kg=cfg.mill_kwh_per_kg, mill_min_kw=cfg.mill_min_kw,
            mill_max_kw=cfg.mill_max_kw, mill_value_rs_per_kwh=cfg.mill_rs_per_kg / cfg.mill_kwh_per_kg,
            chaff_hours=st.chaff_left_h if "chaff" in self.loads else 0.0, chaff_kw=cfg.chaff_kw, chaff_value_rs_per_kwh=cfg.chaff_rs_per_h / cfg.chaff_kw,
            battery_kwh_demand=st.battery_left_kwh, battery_max_kw=cfg.battery_max_kw,
            battery_value_rs_per_kwh=cfg.pack_rs / cfg.pack_kwh,
        )
        scen = []
        for s in self.scen:
            pv = s.pv_kw.copy()
            pv[:from_slot] = 0
            scen.append(Scenario(s.name, s.prob, pv))
        frozen = {t: "idle" for t in range(from_slot)}
        if frozen_action:
            frozen.update(frozen_action)
        inp = PlanInput(
            slot_starts=[f"{di.day.isoformat()}T{h:02d}:30" for h in SLOT_HOURS], slot_h=1.0,
            scenarios=scen, requests=reqs, loads=loads,
            budget_remaining_m3=st.budget.remaining(di.day) if st.budget is not None else float("inf"),
            operator_slots=cfg.operator_slots, frozen=frozen, time_limit_s=5.0, mip_rel_gap=5e-3,
            water_early=20.0,
        )
        plan = solve(inp, st.pump)
        st.solve_times.append(plan.solve_s)
        if st.budget is not None:
            planned = max(plan.total("water", s.name) for s in scen)
            if tot > 0 and planned >= st.budget.remaining(di.day) - 1e-3 and planned < tot - 1e-3:
                st.budget_bound_days += 1
        self.plan_actions = {}
        self.plan_orders = {}
        self.rank = [r.id for r in sorted(reqs, key=lambda r: (-r.priority, r.remaining_m3))]
        for sp in plan.slots:
            if sp.slot >= from_slot:
                water = sp.action.startswith("req:")
                self.plan_actions[sp.slot] = "water" if water else sp.action
                if water:
                    self.plan_orders[sp.slot] = [sp.action[4:]]
        return plan

    def begin_day(self, st, di):
        if self._today is not None and self._today.any():  # a day out of service says nothing about the sun
            self.recent_m3 = [*self.recent_m3, self._water(st, self._today)][-7:]
            self.recent_sun = [*self.recent_sun, self._today][-7:]
        self._today = di.pv
        self.scen = self._scenarios(di)
        self.replans_today = 0
        self._promise(st, di)
        self._solve(st, di, 0)
        st.told += [(di.day, rid, hour) for rid, hour in expected_starts(st, self, di, self._expected_sun(di)).items() if rid in self.promised]

    def _expected_sun(self, di: DayInputs) -> np.ndarray:
        return next((s.pv_kw for s in self.scen if s.name == "P50"), di.persist)

    @staticmethod
    def _water(st: State, pv_kw: np.ndarray) -> float:
        """What the pump can lift in the working hours of a day with this sun, m3."""
        return day_water_m3(st.pump, pv_kw, st.cfg.operator_slots)

    def _expected_today(self, st: State, di: DayInputs) -> float:
        return float(sum(x.prob * self._water(st, x.pv_kw) for x in self.scen))

    def _promise(self, st, di) -> None:
        """Say yes only to fields that can be finished in time. The owner's own field always gets a yes."""
        for p in st.done[self._seen:]:
            if p.solar_m3 >= 0.95 * p.req.gross_m3:
                self.left_out.discard(p.req.household)
            else:
                self.left_out.add(p.req.household)
        self._seen = len(st.done)
        today = self._expected_today(st, di)
        later = float(np.mean(self.recent_m3)) if self.recent_m3 else today  # the days ahead are judged by the days behind
        self.promised &= st.pending.keys()
        if self.sure is None:
            self.promised = set(st.pending)
            return
        self.promised = promises(
            [Field(p.req.id, p.remaining, max((p.req.deadline - di.day).days, 0),
                   promised=p.req.owner or p.req.id in self.promised, left_out_before=p.req.household in self.left_out)
             for p in st.pending.values() if p.remaining > 1e-6], [self.sure * today, self.sure * later],
            st.budget.remaining(di.day) if st.budget is not None else math.inf)
        st.promised |= self.promised

    def _turn(self, st: State, rid: str) -> tuple:
        """Promised fields first, and of those the one already started (half a watering still needs a diesel pump), then
        the one that dries out first, as the promise counted them."""
        p = st.pending[rid]
        return (rid not in self.promised, p.first_water is None, p.req.deadline, p.remaining, rid)

    def slot_plan(self, st, di, t):
        a = self.plan_actions.get(t, "idle")
        # Water goes by the order of the promises; the plan picks the hours for the machines, which wait while a field is
        # unfinished. Without finish_first the plan's own field goes first, then the next ones in line.
        first = self.plan_orders.get(t, [])
        order = first + [i for i in self.rank if i not in first]
        order = [i for i in order if i in st.pending and st.pending[i].remaining > 1e-6]
        if self.finish_first:
            order.sort(key=lambda i: self._turn(st, i))
        if order and t in st.cfg.operator_slots and (a == "water" or di.pv[t] > st.pump.p_cutoff_kw):
            return "water", order
        if a == "water":
            a = "mill" if st.mill_queue else "idle"
        if a == "mill" and not st.mill_queue:
            return "idle", []
        return a, []

    def after_slot(self, st, di, t):
        """When this hour's sun left the forecast, expect less (or more) of the next hours and plan again."""
        if self.forecast == "oracle" or t + 1 >= len(SLOT_HOURS) or self.replans_today >= nowcast.MOST_A_DAY:
            return
        expected = float(next((s for s in self.scen if s.name == "P50"), self.scen[0]).pv_kw[t])
        measured = float(di.pv[t])
        if not nowcast.left_forecast(measured, expected):
            return
        r = nowcast.ratio(measured, expected)
        self.scen = [Scenario(s.name, s.prob, nowcast.scaled(s.pv_kw, t, r, 1.0, st.cfg.pv_kwp)) for s in self.scen]
        frozen_next = {}
        if t + 1 < len(SLOT_HOURS):
            nxt = self.plan_actions.get(t + 1)
            if nxt == "water" and self.plan_orders.get(t + 1):
                frozen_next = {t + 1: f"req:{self.plan_orders[t + 1][0]}"}
            elif nxt in ("mill", "chaff"):
                frozen_next = {t + 1: nxt}
        if frozen_next and list(frozen_next.values())[0].startswith("req:") and \
                list(frozen_next.values())[0][4:] not in st.pending:
            frozen_next = {}
        self._solve(st, di, t + 1, frozen_next)
        self.replans_today += 1
        st.replans += 1


class Notebook(SinchaiSlot):
    """The same yes and no, worked out by hand each morning. It shows what the rule does and what the software adds."""

    name = "N_notebook"

    def _expected_today(self, st, di):
        # On the very first day nobody has written anything down yet: yesterday's sun is what people remember.
        return float(np.mean(self.recent_m3)) if self.recent_m3 else self._water(st, di.persist)

    def _expected_sun(self, di):
        return np.mean(self.recent_sun, axis=0) if self.recent_sun else di.persist

    def _solve(self, st, di, from_slot, frozen_action=None):
        self.rank = sorted((i for i, p in st.pending.items() if p.remaining > 1e-6), key=lambda i: self._turn(st, i))

    def slot_plan(self, st, di, t):
        if t not in st.cfg.operator_slots:
            return "idle", []
        order = [i for i in self.rank if i in st.pending]
        if order and di.pv[t] > st.pump.p_cutoff_kw:
            return "water", order
        return ("mill", []) if st.mill_queue else ("chaff", []) if st.chaff_left_h > 0 else ("idle", [])

    def after_slot(self, st, di, t):
        pass


def all_policies(seed: int = 0) -> list[Policy]:
    return [OwnerOnly(), Chakhaji(), MeteredQueue(), SinchaiSlot()]
