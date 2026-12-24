"""Villages built from real pumps, and the check of the model against what those pumps did.

Seven shared 5 HP solar pumps in one village of Samastipur were logged in 2017-18, which we take as April to March (constants:
field_pumps). Each simulated village is one of them: its winter and summer area and its number of buyers.

One number is fitted: the share of irrigations that buyers take from this pump (the rest is skipped, rained off or
bought elsewhere). It is set so that hourly selling, run on the real sun and rain of 2017-18, sells the same total
hours as the seven logs (the paper's revenue is these hours times the price, so they are hours sold). Everything else in the field check is a prediction, and the comparison of policies uses
other years (2024 and 2025).

    python -m sinchai_sim.field      # writes reports/field_check.json
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd
from sinchai_jal.budget import SEASON_SHARE, season_of
from sinchai_planner import fao56
from sinchai_schemas import constants as C

from . import data
from . import engine as E
from .village import Household, IrrRequest, Plot, Village, habit

LOG_YEAR = (date(2017, 4, 1), date(2018, 3, 31))
CHECK = data.REPORTS / "field_check.json"


def pumps() -> list[dict]:
    return C.get("field_pumps")


def field_village(seed: int, years: tuple[int, ...], spec: dict | None = None) -> Village:
    """One of the seven pumps with its land and buyers (or `spec`). Plot sizes and crops are drawn; `seed` fixes the draw."""
    spec = spec or pumps()[seed % len(pumps())]
    rng = np.random.default_rng(5000 + seed)
    net_ha = max(spec["winter_ha"], spec["summer_ha"])
    n = max(spec["winter_buyers"], spec["summer_buyers"])
    owner_ha = C.get("owner_plot_ha")
    households = [Household("H000", tenant=False, owner=True, language="mai")]
    households += [Household(f"H{i:03d}", tenant=bool(rng.random() < C.get("tenant_share")), owner=False, language="mai")
                   for i in range(1, n + 1)]
    raw = rng.lognormal(0.0, 0.6, size=n)
    own = max(round(owner_ha / (net_ha / n)), 1)  # the owner's land lies in plots of the size everyone else has
    areas = [owner_ha / own] * own + (raw / raw.sum() * (net_ha - owner_ha)).tolist()
    plots = []
    for i, (h, a) in enumerate(zip([households[0]] * own + households[1:], areas, strict=True)):
        p = Plot(f"{h.id}P{i if h.owner else 0}", h.id, float(a))
        h.plots.append(p.id)
        plots.append(p)
    for y in years:
        for season, mix, used_ha in (("rabi", "field_crop_mix_winter", spec["winter_ha"]),
                                     ("zaid", "field_crop_mix_summer", spec["summer_ha"])):
            sown = _until(rng.permutation(len(plots)), areas, used_ha)
            crops, share = zip(*C.get(mix).items(), strict=True)
            for i, p in enumerate(plots):
                p.crops.setdefault(y, {})[season] = str(rng.choice(crops, p=share)) if i in sown else "fallow"
        for p in plots:
            p.crops[y]["kharif"] = "paddy"
    return Village(households, plots, seed)


def _until(order: np.ndarray, areas: list[float], ha: float) -> set[int]:
    out: set[int] = set()
    total = 0.0
    for i in order:
        if total >= ha - 1e-9:
            break
        out.add(int(i))
        total += areas[int(i)]
    return out


def field_demand(village: Village, daily: pd.DataFrame, start: date, end: date, share: float | None = None,
                 lost: float = 0.0, window: int | None = None) -> list[IrrRequest]:
    """Irrigations asked from this pump in [start, end]. `share` is the fitted number; `lost` is the part of the
    buyers who have left for another source, such as a grid connection; `window` is how many days a farmer waits."""
    share = bought_here() if share is None else share
    rng = np.random.default_rng(village.seed + 7919)
    gone_rng = np.random.default_rng(village.seed + 104729)
    eff, window = C.get("application_efficiency"), int(window or C.get("request_window_days"))
    spread = C.get("sowing_spread_days")
    hh = {h.id: h for h in village.households}
    leaves = {h.id: gone_rng.random() for h in village.households}
    out: list[IrrRequest] = []
    k = 0
    for p in village.plots:
        h = hh[p.household]
        for y, seasons in sorted(p.crops.items()):
            for crop_key in seasons.values():
                if crop_key == "fallow":
                    continue
                base = fao56.CROPS[crop_key]
                sow = base.sowing_date(y) + timedelta(days=int(round(np.clip(rng.normal(0, spread[crop_key]), -45, 45))))
                crop = fao56.Crop(**{**base.__dict__, "sow_month": sow.month, "sow_day": sow.day})
                for ev in _events(crop, daily, sow.year):
                    draw = rng.random()
                    if not start <= ev.day <= end or (not h.owner and (draw >= share or leaves[h.id] < lost)):
                        continue
                    k += 1
                    out.append(IrrRequest(
                        id=f"Q{village.seed}-{k:05d}", plot=p.id, household=h.id, tenant=h.tenant, owner=h.owner,
                        crop=crop_key, stage=ev.stage, day=ev.day,
                        deadline=ev.day + timedelta(days=window - 1 if crop.is_paddy else window),
                        net_mm=ev.net_mm, gross_m3=fao56.gross_m3(ev.net_mm, p.area_ha, eff)))
    out.sort(key=lambda r: (r.day, r.id))
    return out


def drawn_by_season(village: Village, daily: pd.DataFrame, year: int, share: float | None = None) -> dict[str, float]:
    """Water the fields asked for in a year, m3 in each season, whichever pump gave it."""
    out = dict.fromkeys(SEASON_SHARE, 0.0)
    for r in field_demand(village, daily, date(year, 1, 1), date(year, 12, 31), share=share):
        out[season_of(r.day)] += r.gross_m3
    return out


def hours_per_kattha(year: int = 2018) -> float:
    """Hours at full flow that a kattha gets over a crop's life if all its waterings are bought. Winter and summer crops of the
    seven pumps; paddy is left out, as in the field paper."""
    m3 = ha = 0.0
    for seed in range(len(pumps())):
        vil = field_village(seed, (year - 1, year))
        for p in vil.plots:
            for y, season in ((year - 1, "rabi"), (year, "zaid")):
                if (key := p.crops[y][season]) != "fallow":
                    ha += p.area_ha
                    m3 += sum(fao56.gross_m3(e.net_mm, p.area_ha, C.get("application_efficiency"))
                              for e in _events(fao56.CROPS[key], data.daily_weather(), y))
    return m3 / C.get("pump_rated_flow_m3h") / (ha * C.get("katha_per_ha"))


_SEASONS: dict[tuple, list[fao56.IrrigationEvent]] = {}


def _events(crop: fao56.Crop, daily: pd.DataFrame, year: int) -> list[fao56.IrrigationEvent]:
    """The weather is the same for the whole village, so a crop sown on the same day needs water on the same days."""
    key = (crop.key, crop.sow_month, crop.sow_day, year, id(daily))
    if key not in _SEASONS:
        _SEASONS[key] = fao56.simulate_plot(crop, daily, year, habit=habit(), efficiency=C.get("application_efficiency"))
    return _SEASONS[key]


@lru_cache(maxsize=1)
def bought_here() -> float:
    if not CHECK.exists():
        raise FileNotFoundError("reports/field_check.json is missing: run `python -m sinchai_sim.field`")
    return float(json.loads(CHECK.read_text())["fitted"]["share_of_irrigations_bought_here"])


# ---------------------------------------------------------------------------
# The check against the logs
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _log_year() -> E.YearData:
    pv = data.pv_actual()
    nothing = pd.DataFrame({q: pv * 0 for q in ("q10", "q50", "q90")})  # hourly selling uses no forecast
    return E.build_year_data(pv, nothing, *LOG_YEAR)


def _hourly_seller(seed: int, share: float) -> dict:
    from . import policies as P

    vil = field_village(seed, (2016, 2017, 2018))
    reqs = field_demand(vil, data.daily_weather(), *LOG_YEAR, share=share)
    st = E.run_year(P.Chakhaji(), vil, reqs, _log_year())
    sold = sum(p.hours_billed for p in st.done)
    own = sum(p.solar_m3 for p in st.done if p.req.owner)
    ha = max(pumps()[seed % 7]["winter_ha"], pumps()[seed % 7]["summer_ha"])
    m3 = sum(p.solar_m3 for p in st.done)
    hours = sum(d.get("pump_h", 0.0) for d in st.daily)
    return {"hours": hours, "hours_sold": sold, "h_per_ha": sold / ha, "m3": m3, "own_m3": own,
            "revenue_rs": sum(p.paid_rs - p.diesel_m3 * st.cfg.diesel_rs_per_m3 for p in st.done if not p.req.owner),
            "buyers": len({p.req.household for p in st.done if p.solar_m3 > 0 and not p.req.owner}),
            "need_m3": sum(p.req.gross_m3 for p in st.done), "unmet": 1 - m3 / sum(p.req.gross_m3 for p in st.done)}


def check(draws: int = 4) -> dict:
    """Fit the one number, then set simulated against logged for each pump (mean over `draws` random villages)."""
    logged = [p["hours"] for p in pumps()]
    n = len(logged)

    def run(share: float) -> list[dict]:
        rows = [[_hourly_seller(i + n * d, share) for d in range(draws)] for i in range(n)]
        return [{k: float(np.mean([r[k] for r in per])) for k in per[0]} for per in rows]

    lo, hi = 0.05, 1.0
    for _ in range(9):
        mid = (lo + hi) / 2
        if sum(r["hours_sold"] for r in run(mid)) < sum(logged):
            lo = mid
        else:
            hi = mid
    share = round((lo + hi) / 2, 3)
    rows = run(share)
    sim = [r["hours_sold"] for r in rows]
    mean = lambda k: float(np.mean([r[k] for r in rows]))  # noqa: E731
    return {
        "generated_by": "python -m sinchai_sim.field",
        "label": "SIMULATED hourly selling on the real sun and rain of April 2017 to March 2018, against sellers' logs of "
                 "seven pumps in one Samastipur village",
        "fitted": {"share_of_irrigations_bought_here": share, "fitted_on": "total hours sold by the seven pumps",
                   "logged_total_h": round(sum(logged), 1), "simulated_total_h": round(sum(sim), 1)},
        "pumps": [{"pump": i + 1, "logged_h": logged[i], "simulated_h": round(sim[i], 1),
                   "logged_h_per_ha": round(logged[i] / max(pumps()[i]["winter_ha"], pumps()[i]["summer_ha"]), 1),
                   "simulated_h_per_ha": round(rows[i]["h_per_ha"], 1)} for i in range(n)],
        "predicted": {
            "correlation_of_hours_across_pumps": round(float(np.corrcoef(logged, sim)[0, 1]), 3),
            "mean_error_per_pump": round(float(np.mean([abs(a - b) / a for a, b in zip(logged, sim, strict=True)])), 3),
            "worst_error_per_pump": round(float(max(abs(a - b) / a for a, b in zip(logged, sim, strict=True))), 3),
            "revenue_rs_mean": round(mean("revenue_rs")),
            "revenue_rs_field_mean": round(float(np.mean(logged)) * C.get("solar_water_rs_per_hour")),
            "own_field_hours_mean": round(mean("hours") - mean("hours_sold")),
            "hours_per_kattha": round(hours_per_kattha(), 2), "hours_per_kattha_field": C.get("solar_hours_per_kattha"),
            "buyers_mean": round(mean("buyers")), "buyers_field_mean_winter": round(float(np.mean([p["winter_buyers"] for p in pumps()]))),
        },
        "unmet_share_of_requests_m3": round(mean("unmet"), 3),
    }


def main() -> None:
    out = check()
    CHECK.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
