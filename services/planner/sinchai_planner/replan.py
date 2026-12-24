"""Rolling re-planner and plain-language plan diffs.

Re-plan rule: every 30 minutes, or immediately when the P50 forecast for the
remaining day moves by more than `shift_threshold`; slots starting within `freeze_min` minutes are
frozen so nobody's water is moved at the last moment.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .optimizer import Plan, PlanInput, Scenario, solve


@dataclass
class Change:
    kind: str  # "moved" | "added" | "dropped" | "load_moved"
    subject: str  # request id or load name
    household: str | None
    old_slots: list[str]
    new_slots: list[str]
    reason_en: str
    reason_hi: str


def forecast_shift(old: list[Scenario], new: list[Scenario], from_slot: int) -> float:
    """Relative change in remaining-day P50 energy."""
    o = next(s for s in old if s.name == "P50").pv_kw[from_slot:]
    n = next(s for s in new if s.name == "P50").pv_kw[from_slot:]
    base = float(np.sum(o))
    return abs(float(np.sum(n)) - base) / base if base > 0 else 0.0


def should_replan(old: list[Scenario], new: list[Scenario], from_slot: int, minutes_since: float,
                  shift_threshold: float = 0.15, period_min: float = 30) -> bool:
    return minutes_since >= period_min or forecast_shift(old, new, from_slot) > shift_threshold


def replan(inp: PlanInput, prev: Plan, now_slot: int, new_scenarios: list[Scenario],
           freeze_min: float = 60, delivered_m3: dict[str, float] | None = None) -> Plan:
    """Re-solve from `now_slot` with the new forecast, freezing past and near-term slots."""
    freeze_slots = int(np.ceil(freeze_min / (inp.slot_h * 60)))
    frozen = {t: a for t, a in prev.assignment().items() if t < now_slot + freeze_slots}
    reqs = inp.requests
    if delivered_m3:
        reqs = [replace(r, remaining_m3=max(r.remaining_m3 - delivered_m3.get(r.id, 0.0), 0.0)) for r in reqs]
    # Past slots stay frozen but deliver nothing further in the re-solve.
    scen = []
    for s in new_scenarios:
        pv = np.array(s.pv_kw, dtype=float).copy()
        pv[:now_slot] = 0.0
        scen.append(Scenario(s.name, s.prob, pv))
    frozen_future = {t: a for t, a in frozen.items() if t >= now_slot}
    frozen_past = {t: "idle" for t in range(now_slot)}
    new_inp = replace(inp, requests=reqs, scenarios=scen, frozen={**frozen_past, **frozen_future})
    plan = solve(new_inp)
    # Restore the historical actions for display.
    for sp in plan.slots:
        if sp.slot < now_slot:
            old = prev.slots[sp.slot]
            sp.action, sp.household = old.action, old.household
    return plan


def _slots_of(plan: Plan, action: str) -> list[str]:
    return [s.start[11:16] for s in plan.slots if s.action == action]


def why_gone(plan: Plan, labels: list[str], sun_changed: bool) -> str:
    """What a machine lost these half hours to: a field that gets water then, weak sun, or neither."""
    if any(s.start[11:16] in labels and s.action.startswith("req:") for s in plan.slots):
        return "water"
    return "dark" if sun_changed else ""


def ranges(labels: list[str], step: int = 30) -> str:
    """['10:00','10:30','11:00','14:00'] -> '10:00-11:30, 14:00-14:30'. `step` is the length of a slot in minutes."""
    if not labels:
        return "-"
    mins = [int(x[:2]) * 60 + int(x[3:5]) for x in labels]
    out, start, prev = [], mins[0], mins[0]
    for m in mins[1:] + [None]:
        if m is not None and m == prev + step:
            prev = m
            continue
        end = prev + step
        out.append(f"{start // 60:02d}:{start % 60:02d}-{end // 60:02d}:{end % 60:02d}")
        if m is not None:
            start = prev = m
    return ", ".join(out)


MACHINES = {"mill": ("Flour mill", "आटा चक्की"), "chaff": ("Chaff cutter", "कुट्टी मशीन"),
            "battery": ("Battery charging", "बैटरी चार्जिंग")}


def cause_of(old: Plan, old_scen: list[Scenario], new_scen: list[Scenario], step: int = 30) -> tuple[str, str]:
    """What the sky did between two plans, in English and Hindi; empty when the expected sun is the same."""
    o50 = next(s for s in old_scen if s.name == "P50").pv_kw
    n50 = next(s for s in new_scen if s.name == "P50").pv_kw
    drops = [old.slots[t].start[11:16] for t in range(len(o50)) if n50[t] < 0.85 * o50[t] and o50[t] > 0.3]
    rises = [old.slots[t].start[11:16] for t in range(len(o50)) if n50[t] > 1.15 * o50[t] + 0.2]
    if drops:
        return f"less sun now expected {ranges(drops, step)}", f"{ranges(drops, step)} बजे कम धूप का अनुमान"
    if rises:
        return f"more sun now expected {ranges(rises, step)}", f"{ranges(rises, step)} बजे ज़्यादा धूप का अनुमान"
    return "", ""


def say(kind: str, subject: str, who: str, old: list[str], new: list[str], *, cause: tuple[str, str] = ("", ""),
        done: bool = False, why_not: str = "water", m3: tuple[float, float] | None = None, step: int = 30) -> tuple[str, str]:
    """One change of the plan as a sentence, in English and Hindi. `done`: this farmer already has all the water.
    `why_not`: a machine lost its time to a field ("water"), to weak sun ("dark") or to neither ("")."""
    was, now = ranges(old, step), ranges(new, step)
    if subject in MACHINES:
        name, naam = MACHINES[subject]
        if not new and not why_not:
            en, hi = f"{name}: no longer at {was}", f"{naam}: अब {was} नहीं"
        elif not new and why_not == "dark":
            en, hi = f"{name}: not at {was} today, too little sun to turn it", f"{naam}: आज {was} नहीं, इतनी धूप में नहीं चलेगी"
        elif not new:
            en, hi = f"{name}: not at {was} today, water goes first", f"{naam}: आज {was} नहीं, पहले पानी"
        elif not old:
            en, hi = f"{name}: runs {now}", f"{naam}: {now} बजे चलेगी"
        else:
            en, hi = f"{name}: now {now}, was {was}", f"{naam}: अब {now}, पहले {was}"
    elif kind == "less" and m3:
        en = f"{who}: same time, about {m3[1]:.0f} m³ instead of {m3[0]:.0f}"
        hi = f"{who}: समय वही, {m3[0]:.0f} की जगह लगभग {m3[1]:.0f} घन मीटर"
    elif new and old:
        en, hi = f"{who}: now {now}, was {was}", f"{who}: अब {now}, पहले {was}"
    elif new:
        en, hi = f"{who}: water at {now}", f"{who}: {now} बजे पानी"
    elif done:
        en, hi = f"{who} has all the water, so {was} is free", f"{who} का पानी पूरा, {was} का समय खाली"
    elif cause[0]:
        en, hi = f"{who}: no sun left today, goes first tomorrow", f"{who}: आज धूप नहीं बची, कल सबसे पहले"
    else:
        en, hi = f"{who}: {was} is free again", f"{who}: {was} का समय फिर खाली"
    return (f"{cause[0]}. {en}", f"{cause[1]}। {hi}") if cause[0] else (en, hi)


def explain_diff(old: Plan, new: Plan, old_scen: list[Scenario], new_scen: list[Scenario],
                 names: dict[str, str] | None = None) -> list[Change]:
    """Compare two plans and attach a reason drawn from the forecast change. `names`: booking to farmer."""
    a0, a1 = (int(x.start[11:13]) * 60 + int(x.start[14:16]) for x in old.slots[:2])
    step = a1 - a0
    cause = cause_of(old, old_scen, new_scen, step)
    actions = {a for a in old.assignment().values()} | {a for a in new.assignment().values()}
    hh_of = {s.action: s.household for p in (old, new) for s in p.slots if s.household}
    changes: list[Change] = []
    for a in sorted(actions - {"idle"}):
        os_, ns_ = _slots_of(old, a), _slots_of(new, a)
        if os_ == ns_:
            continue
        booking = a.startswith("req:")
        subj = a[4:] if booking else a
        kind = "load_moved" if not booking else "moved" if os_ and ns_ else "added" if ns_ else "dropped"
        who = (names or {}).get(subj) or hh_of.get(a) or subj
        changes.append(Change(kind, subj, hh_of.get(a) if booking else None, os_, ns_,
                              *say(kind, subj, who, os_, ns_, cause=cause, why_not=why_gone(new, os_, bool(cause[0])), step=step)))
    ob, nb = old.total("battery"), new.total("battery")
    if abs(nb - ob) > 0.2:
        en, hi = f"Battery charging: {nb:.1f} kWh, was {ob:.1f}", f"बैटरी चार्जिंग: {nb:.1f} kWh, पहले {ob:.1f}"
        if cause[0]:
            en, hi = f"{cause[0]}. {en}", f"{cause[1]}। {hi}"
        changes.append(Change("load_moved", "battery", None, [], [], en, hi))
    return changes
