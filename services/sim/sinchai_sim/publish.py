"""`make publish`: render README.md, submission/form-notes.md and the deck from reports/proof.json and
reports/evals.json, so every published number is copied from the files `make proof` / `make evals`
wrote. Nothing here computes a result."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from sinchai_schemas import constants as C

ROOT = Path(__file__).resolve().parents[3]


def pct(x: float, d: int = 0) -> str:
    return f"{x * 100:.{d}f}%"


def spct(x: float, d: int = 0) -> str:
    return f"{'+' if x >= 0 else '−'}{abs(x) * 100:.{d}f}%"


def n(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}"


def band(b: dict, f=n, d: int = 0) -> str:
    return f"{f(b['p50'], d)} (P10 {f(b['p10'], d)} to P90 {f(b['p90'], d)})"


def load() -> tuple[dict, dict]:
    proof = json.loads((ROOT / "reports" / "proof.json").read_text())
    ev_path = ROOT / "reports" / "evals.json"
    ev = json.loads(ev_path.read_text()) if ev_path.exists() else {}
    return proof, ev


def numbers(p: dict, ev: dict) -> dict:
    pol, g, h = p["policies"], p["gains"], p["headline"]
    D, B, Cp = pol["D"], pol["B"], pol["C"]
    out = {
        "util_D": n(D["utilisation_kwh_per_kwp"]["p50"]),
        "util_D_band": band(D["utilisation_kwh_per_kwp"]),
        "util_B": n(B["utilisation_kwh_per_kwp"]["p50"]),
        "util_C": n(Cp["utilisation_kwh_per_kwp"]["p50"]),
        "util_A": n(pol["A"]["utilisation_kwh_per_kwp"]["p50"]),
        "gain_B": spct(g["utilisation_D_vs_B"]["p50"]),
        "gain_B_band": f"P10 {spct(g['utilisation_D_vs_B']['p10'])} to P90 {spct(g['utilisation_D_vs_B']['p90'])}",
        "gain_C": spct(g["utilisation_D_vs_C"]["p50"]),
        "gain_Cl": spct(g["utilisation_D_vs_Cloads"]["p50"], 1),
        "share_D": pct(D["solar_share_used"]["p50"]),
        "share_B": pct(B["solar_share_used"]["p50"]),
        "rsm3_D": f"₹{D['farmer_rs_per_m3_solar']['p50']:.2f}",
        "rsm3_B": f"₹{B['farmer_rs_per_m3_solar']['p50']:.2f}",
        "rsm3_C": f"₹{Cp['farmer_rs_per_m3_solar']['p50']:.2f}",
        "rsm3_diesel": f"₹{h['diesel_rs_per_m3']:.2f}",
        "share_C": pct(Cp["solar_share_used"]["p50"]),
        "wait_p95_B": n(B["wait_days_p95"]["p50"]),
        "rs_irrig_D": f"₹{n(D['farmer_rs_per_irrigation']['p50'])}",
        "rs_irrig_diesel": f"₹{n(D['farmer_rs_per_irrigation_diesel_only']['p50'])}",
        "tenant_D": pct(D["tenant_share_served_by_solar"]["p50"]),
        "tenant_B": pct(B["tenant_share_served_by_solar"]["p50"]),
        "gini_D": f"{D['gini_solar_share_by_household']['p50']:.2f}",
        "gini_B": f"{B['gini_solar_share_by_household']['p50']:.2f}",
        "diesel_D": n(D["diesel_l_avoided"]["p50"]),
        "diesel_B": n(B["diesel_l_avoided"]["p50"]),
        "co2_D": n(D["co2_kg_avoided"]["p50"]),
        "solar_m3_D": n(D["solar_m3"]["p50"]),
        "solar_m3_B": n(B["solar_m3"]["p50"]),
        "need_m3": n(D["need_m3"]["p50"]),
        "m3_acre_D": n(D["m3_per_acre"]["p50"]),
        "m3_acre_B": n(B["m3_per_acre"]["p50"]),
        "overapp_B": n(B["over_application_m3"]["p50"]),
        "wait_p95_D": n(D["wait_days_p95"]["p50"]),
        "budget_days": n(D["budget_bound_days"]["p50"]),
        "budget_cap": n(D["budget_cap_m3"]["p50"]) if "budget_cap_m3" in D else "",
        "budget_exceed_D": pct(pol["D"]["runs_exceeding_budget_share"]),
        "budget_exceed_B": pct(pol["B"]["runs_exceeding_budget_share"]),
        "rev_D": f"₹{n(D['revenue_rs']['p50'])}",
        "rev_B": f"₹{n(B['revenue_rs']['p50'])}",
        "rev_mill_D": f"₹{n(D['revenue_mill_rs']['p50'])}",
        "rev_batt_D": f"₹{n(D['revenue_battery_rs']['p50'])}",
        "owner_D": f"₹{n(D['owner_fpo_income_rs']['p50'])}",
        "owner_B": f"₹{n(B['owner_fpo_income_rs']['p50'])}",
        "mitra_D": f"₹{n(D['saur_mitra_rs_per_month']['p50'])}",
        "payback_D": f"{D['payback_years']['p50']:.1f}",
        "payback_B": f"{B['payback_years']['p50']:.1f}",
        "platform_D": f"₹{n(D['platform_rs_per_year']['p50'])}",
        "solve_p95": f"{D['solve_s_p95']['p50']:.2f}" if "solve_s_p95" in D else "",
        "runs": str(p["setup"]["runs_per_policy"]),
        "seeds": str(p["setup"]["seeds"]),
        "years": ", ".join(map(str, p["setup"]["years"])),
        "fc_skill_p": pct(p["forecast"]["skill_vs_persistence"]),
        "fc_skill_c": pct(p["forecast"]["skill_vs_climatology"]),
        "fc_pin": f"{p['forecast']['sinchaislot_meta']['pinball_w_m2']}",
        "fc_pin_p": f"{p['forecast']['persistence']['pinball_w_m2']}",
        "fc_pin_c": f"{p['forecast']['climatology']['pinball_w_m2']}",
        "fc_cov": pct(p["forecast"]["sinchaislot_meta"]["p10_p90_coverage"]),
        "fc_hours": n(p["forecast"]["n_test_hours"]),
        "neg_mon": spct(p["negative_results"].get("gain_vs_Cloads_monsoon", 0), 1),
        "neg_dry": spct(p["negative_results"].get("gain_vs_Cloads_dry", 0), 1),
        "neg_text": p["negative_results"].get("explanation", ""),
        "neg_list": "\n".join(f"- {x}" for x in p["negative_results"].get("statements", [])),
        "diesel_C": n(Cp["diesel_l_avoided"]["p50"]),
        "gini_Cl": f"{pol['C+loads']['gini_solar_share_by_household']['p50']:.2f}" if "C+loads" in pol else "",
        "budget_lost": n(p["negative_results"].get("budget_tradeoff", {}).get("solar_m3_lost_to_budget_p50", 0)),
        "budget_text": p["negative_results"].get("budget_tradeoff", {}).get("explanation", ""),
        "demo_day": p["demo_day"]["date"],
        "generated_at": p["generated_at"],
    }
    if "D-persistence" in pol:
        out["gain_fc"] = spct(g["utilisation_D_vs_Dpersistence"]["p50"], 1)
        out["gain_oracle"] = spct(g["utilisation_Doracle_vs_D"]["p50"], 1)
    if ev.get("agent"):
        a, f = ev["agent"], ev.get("first_heldout_run", ev["agent"])
        out.update({
            "ev_cases": str(f["cases"]), "ev_case": pct(f["case_success"], 1), "ev_book": pct(f["booking_success"], 1),
            "ev_wrong": pct(f["wrong_booking_rate"], 1), "ev_tool": pct(f["tool_call_accuracy"], 1),
            "ev_pass": "yes" if f.get("passes_thresholds") else "no",
            "ev2_case": pct(a["case_success"], 1), "ev2_book": pct(a["booking_success"], 1), "ev2_wrong": pct(a["wrong_booking_rate"], 1),
            "ev_lang": pct(a["reply_language_match"], 1), "ev_lat": f"{a['latency_ms_p50']:.0f}",
        })
    return out


def unverified() -> list[str]:
    reg = yaml.safe_load((ROOT / "docs/schneider/register_map.yaml").read_text())["registers"]
    regs = [r["mnemonic"] for r in reg if not r.get("verified")]
    flt = yaml.safe_load((ROOT / "docs/schneider/fault_codes.yaml").read_text())["faults"]
    fl = [f["mnemonic"] for f in flt if not f.get("verified")]
    return regs, fl


def render_readme(v: dict) -> str:
    regs, fl = unverified()
    assumptions = [k for k, c in C.all_constants().items() if c.kind == "assumption"]
    return f"""# SinchaiSlot

**Every shared solar pump in a Bihar village is a 5 kW power plant that sleeps most of the day.**
Ride-sharing for solar pumps: water rides first, the empty seats go to the mill and batteries.
SinchaiSlot runs the pump as a village micro-utility: water first for the farmers who book it, then the flour
mill, chaff cutter and battery packs with the sun that is left, all inside the village's groundwater
budget. A Schneider Altivar Solar drive runs the pump and meters it; a forecast-driven optimiser plans
tomorrow's sun; a Hindi, Maithili and Bhojpuri voice agent lets a farmer book with a free missed call;
and every booking leaves a verified receipt of water, diesel and CO₂ avoided.

Schneider Electric Yuva Yodha Energy Tech Hackathon 2026 · Challenge 1: Sustainable Agriculture ·
Pilot geography: Samastipur district, Bihar.

**Live demo:** https://sinchaislot.prashantthakur.dev (start at the [90-second tour](https://sinchaislot.prashantthakur.dev/judge))

![architecture](docs/architecture.png)

## The proof (from `reports/proof.json`, generated {v['generated_at']})
{v['runs']} simulated years per policy ({v['seeds']} synthetic villages × held-out weather years {v['years']}), real
NASA POWER sun and real archived forecasts. P50 with P10 to P90 across runs.

| Metric | SinchaiSlot (D) | Chakhaji-style first-come (B, primary baseline) | Per-m³ operator, first-come (C) |
|---|---|---|---|
| Solar energy put to work | **{v['share_D']}** of what the panels give | {v['share_B']} | {v['share_C']} |
| Solar kWh used per kWp per year | **{v['util_D_band']}** | {v['util_B']} | {v['util_C']} |
| Gain in solar used vs B | **{v['gain_B']}** ({v['gain_B_band']}) | | {v['gain_C']} vs C |
| Farmer price, solar water | **{v['price_solar']}** | ₹100 an hour, {v['rsm3_B']}/m³ over the year | {v['rsm3_C']}/m³ · diesel {v['price_diesel']} |
| Share of tenant water need met by solar | **{v['tenant_D']}** | {v['tenant_B']} | |
| Fairness of access (Gini, lower is fairer) | **{v['gini_D']}** | {v['gini_B']} | |
| Diesel avoided per pump-year | **{v['diesel_D']} L** ({v['co2_D']} kg CO₂; {v['diesel_ha']}) | {v['diesel_B']} L | {v['diesel_C']} L (no cap) |
| Wait for water, 95th percentile | **{v['wait_p95_D']} days** | {v['wait_p95_B']} days | |
| Seasons over the groundwater cap | **{v['budget_exceed_D']} of runs** | {v['budget_exceed_B']} of runs | |
| Pump revenue per year | **{v['rev_D']}** (mill {v['rev_mill_D']}, battery packs {v['rev_batt_D']}) | {v['rev_B']} | |
| Saur Mitra income | **{v['mitra_D']}/month** | | |

Owner-only use of the pump (policy A, context): {v['util_A']} kWh/kWp/yr.

**Where the gain comes from (published on purpose).** The extra loads make the energy gain: the pump's spare
sun goes to the mill, chaff cutter and battery packs. The planner decides who gets the water: fairness of access,
the groundwater cap held in every run, and a re-plan with a call to each farmer when a cloud comes. All
canonical numbers, with their sources, are in `reports/numbers.json` (served at `/api/numbers`).
{v['neg_list']}

**Forecast (held-out {v['years']}).** Pinball loss {v['fc_pin']} W/m² vs {v['fc_pin_p']} (persistence) and
{v['fc_pin_c']} (climatology): {v['fc_skill_p']} and {v['fc_skill_c']} skill; P10-P90 coverage {v['fc_cov']} over
{v['fc_hours']} daylight hours.

**Agent (Saathi).** First run on {v.get('ev_cases', '–')} held-out scripted conversations: {v.get('ev_case', '–')} right,
{v.get('ev_book', '–')} of bookings completed, {v.get('ev_wrong', '–')} wrong bookings (met pre-set thresholds: {v.get('ev_pass', '–')}).
After two fixes from that run (test set no longer strictly held-out): {v.get('ev2_case', '–')}, {v.get('ev2_book', '–')},
{v.get('ev2_wrong', '–')}. Median reply {v.get('ev_lat', '–')} ms offline: Saathi runs on word rules by design, so it works on a
weak line with no per-call cost; a language model can be switched on for open questions behind the same tools and
confirmation gate. Real Indic ASR word error rate is not measured (no
hosted speech service configured); a simulated ASR-noise sweep is in `reports/evals.json`.

## Quickstart (no paid keys)
```bash
docker compose up --build          # web :3000, api :8000, Modbus drive simulator :5020, MQTT :1883
make seed                           # demo database (also done automatically on first start)
make demo                           # the scripted day in the terminal
make soak                           # the 13:40 cloud scenario 10 times, checked for identical results
make proof                          # regenerate reports/proof.json and figures (about 20-30 min)
make evals                          # agent evals, ASR robustness, optimiser benchmark
make test                           # Python tests + Playwright end-to-end and accessibility
```
Without Docker: `uv sync -p 3.12`, `make api`, and in `apps/web`: `pnpm install && pnpm dev`.

Demo: open http://localhost:3000, press **Run 2 March live** or **Jump to 13:45**. Screens: 90-second
tour, Village twin, Day planner (with the priority rules), Farmer phone (missed call → Maithili callback →
press 1), Altivar drive (switch the drive from pump to mill, inject a fault, follow the Copilot, the retrofit
table), Receipts (verify the chain, build a claim pack), Proof lab (all numbers), Agent trace, Ask the accounts,
Pump cluster (three pumps on a Sentinel-2 image, data health, move an overflow booking to a
neighbour), Pump Passport (`/passport/P1`, one-page PDF), Saur Mitra app (`/mitra`: soil card, pay after harvest).

## What is in the box
| Module | What it does | Where |
|---|---|---|
| Surya Planner | Quantile solar forecast (3 NWP sources + meta-model), FAO-56 demand, two-stage stochastic MILP, re-planner with reasons | `services/planner` |
| Jal Prahari | Seasonal groundwater budget (hard), AWD, dry-run cut-off | `services/jalprahari`, `services/edge` |
| Rasid / Anudan Meter | Receipts, hash chain, Merkle proofs, anomaly audit, funder PDF, claim packs | `services/rasid` |
| Schneider drive | Register map from Altivar manuals, Modbus adapter, drive simulator, drive-as-meter | `services/devices`, `docs/schneider` |
| SinchaiSlot Edge | Offline plan, unlock codes, metering, cut-offs (Python + ESP32 firmware) | `services/edge` |
| One drive, three motors | Pump, mill and chaff cutter on one Altivar output: multimotor configurations, interlocked contactors, changeover state machine; batteries on a DC-side charger | `services/devices/sinchai_devices/changeover.py` |
| Edge kit | The same Edge on another vendor's controller: relay, energy meter, optional flow meter; capability table | `services/devices/sinchai_devices/edge_kit.py` |
| Saathi, Copilot, Hisaab, Auditor | Agents over typed tools with confirmation gate and trace store; MCP server | `services/api` |
| Channels and speech | IVR callback, WhatsApp, USSD, ASR/TTS, all with local simulators | `services/channels`, `services/speech` |
| Paani Khata | Diesel and electric sellers as overflow agents | `services/api` |
| Prayogshala | Village twin, policies A-D, ablations, Monte Carlo, sensitivity | `services/sim` |
| Cluster | Three pumps on one forecast, booking transfer within channel reach, data-health monitor | `services/api/sinchai_api/cluster.py`, `services/edge` |
| Pump Passport | Utilisation, uptime, faults, receipts, repayment record, scorecard, PDF | `services/rasid` |
| Harvest-linked repayment | Part now, rest after harvest at the KCC rate; limit grows with on-time repayment | `services/rasid` |
| Soil and water | Soil Health Card reader (texture sets TAW), borewell water-quality card, recharge pairing | `services/planner`, `services/jalprahari` |
| Bharat-VISTAAR handoff | Agronomy questions go to the national advisory line with the farm context | `services/channels` |
| Pump Doctor | Dust, module, bearing and falling-water faults found from drive readings; misses and false alarms published | `services/devices/sinchai_devices/doctor.py`, `services/sim/sinchai_sim/doctor_eval.py` |
| Rollout calculator | 14 districts on real sun, site check for usable loads, who earns what | `services/data/sinchai_data/scale.py`, `apps/web/src/lib/economics.ts` |
| Sentinel-2 crop map | NDVI phenology classes and a true-colour basemap from 30 clear scenes | `services/data` |
| Web | Story page, dashboards, phone simulator, Saur Mitra PWA | `apps/web` |

More: `docs/architecture.md`, `docs/agents.md`, `docs/optimiser.md`, `docs/data.md`, `docs/edge-protocol.md`,
`docs/decisions/`.

## Data labels
Weather and forecasts: **REAL** (NASA POWER 2016-2025; Open-Meteo archived ECMWF IFS, GFS, ICON 2022-2025).
Satellite: **REAL** Sentinel-2 L2A imagery (Jun 2024-May 2025); crop-season classes **DERIVED**, not validated
against field labels.
Village, bookings, pump and drive telemetry, ledger history: **SIMULATED**. Prices, factors, capex,
subsidy rules: **PUBLISHED** with source URLs in `packages/schemas/sinchai_schemas/constants.yaml`.
Modelling values not found in a publication are marked **ASSUMPTION** there ({len(assumptions)} of them) and the
ones that move the headline are swept in the sensitivity analysis.

## UNVERIFIED (check before field use)
- Altivar registers with no published Modbus address: {', '.join(regs)}. They are never read over Modbus.
- Fault codes without a confirmed numeric value: {', '.join(fl) or 'none'}.
- Schneider brand green value (`--se: #3DCD58`) used in the UI.
- Samastipur pilot block CGWB category (assumed Safe) and the 450 mm annual extraction cap.
- Maithili and Bhojpuri phrasing (native-speaker review pending, docs/decisions/0005).
- Real Indic ASR accuracy (no hosted speech service configured).
- Bharat-VISTAAR integration API (no public API found; the HTTP adapter is a placeholder shape).
- Recharge shaft yield and cost (CGWB planning norm from a Rajasthan block plan, not Bihar).
- Site coordinates: the configured point is Samastipur town; re-run the crop map on the pilot cluster.
"""


def render_form_notes(v: dict, N: dict | None = None) -> str:
    """Fact bullets per Phase 2 form field. The team writes the final answers in its own words."""
    N = N or {}
    t = lambda k: N[k]["text"] if k in N else "–"  # noqa: E731
    val = lambda k: N[k]["value"] if k in N else 0  # noqa: E731
    sp = val("split") or {"operator": 0, "platform": 0, "owner": 0}
    return f"""# Phase 2 form: facts, numbers and links per field

Fact bullets only. The final answers are written by the team in its own words (the competition terms bar
unauthorised AI-generated submission text). Every number is copied from `reports/numbers.json` (canonical),
`reports/proof.json` (generated {v['generated_at']}), `reports/evals.json` or `constants.yaml`.
Check each field's character limit on the portal before writing.

Challenge chosen in Phase 1: Sustainable Agriculture.

## Project Name *
- SinchaiSlot: ride-sharing for solar pumps.

## Prototype stage *
- Working software prototype, live on the web, with a year-long simulation on real Samastipur weather.
- Real: NASA POWER sun and weather, archived weather forecasts, Sentinel-2 imagery, published prices; the
  planner, agents, receipts and drive logic are real code running live.
- Simulated: the village (50 households, 8.09 ha), the Altivar Solar ATV320 (behaviour model over the register map
  taken from the manuals, served over Modbus TCP), the phone line. ESP32 edge firmware builds; not yet run on hardware.
- Runs with no paid keys: `docker compose up`. Tests: Python unit/invariant/API tests, 42 Playwright end-to-end
  tests with an accessibility check.

## What the prototype does, key features built *
- One line: a shared solar pump run as a village utility. Water first, for farmers who book it; spare sun to a
  flour mill, a chaff cutter and battery packs; inside a groundwater budget; a receipt for every litre.
- Saathi (farmer phone): free missed call, callback in Maithili / Hindi / Bhojpuri / English, water sized to the
  crop (FAO-56), quote per m³, books only on a clear yes. Rules-first language understanding, offline.
- Surya day planner: quantile solar forecast + stochastic MILP; water first, then mill, cutter, batteries;
  re-plans when a cloud or a no-show changes the day ({t('replans')}), calls every moved farmer.
- Jal Prahari: seasonal groundwater cap for the cluster ({t('cap')}).
- Altivar drive page: the drive runs and meters the pump (speed and power → m³ via the pump curve), fault
  injection, Saur Mitra Copilot guided fix from the drive's fault code.
- One drive, three motors: changeover sequence pump → mill → cutter on one Altivar Solar ATV320 (multimotor mode,
  interlocked contactors K1-K3, checked at 0 Hz); battery packs charge on the DC side, never from the drive output.
- Edge kit for pumps with other vendors' controllers (relay + energy meter + optional flow meter) and a
  retrofit table ("Does it work on my existing pump?") showing what works with each.
- Saur Mitra operator app (Hindi first, offline cash book and unlock codes).
- Rasid receipts: hash-chained ledger, verify the whole chain, anomaly audit, funder PDF; Anudan Meter turns
  receipts into a subsidy claim. Hisaab: ask the accounts in plain words (read-only SQL).
- Pump cluster (booking moves to a neighbour pump), Pump Passport (scorecard, PDF), "Will it pay here?" calculator
  for 14 districts, Proof lab with every result and negative result, agent trace, 90-second tour (/judge).

## Solution architecture or flow diagram * (upload)
- `submission/architecture.pdf` (one page) or `docs/architecture.png`; text in `docs/architecture.md`.
- Shows users → platform (agents, planner, Jal Prahari, Rasid, storage, MQTT) → field single line (PV → DC bus →
  Altivar Solar ATV320 → K1/K2/K3 → pump / mill / cutter; DC MPPT charger → battery packs) → Edge and Edge kit.

## Technologies used *
- Languages: Python 3.12, TypeScript, C++ (ESP32 firmware).
- Backend: FastAPI, Pydantic, SQLAlchemy, uvicorn; Postgres 16 + TimescaleDB + PostGIS, Redis, Mosquitto MQTT; MCP server.
- Optimisation and ML: HiGHS (stochastic MILP), LightGBM (quantile solar forecast), scikit-learn (Isolation
  Forest anomaly audit, TF-IDF), pvlib, pandas / numpy / scipy, rasterio (Sentinel-2 reads).
- Field: pymodbus (Modbus TCP drive simulator), paho-mqtt; ESP32 with PlatformIO / Arduino (ModbusMaster,
  PubSubClient, ArduinoJson, mbedTLS HMAC for offline unlock codes).
- Frontend: Next.js 16, React 19, Tailwind 4, GSAP, Lenis, Motion, d3, MapLibre GL; Playwright + axe tests.
- Reports: ReportLab (PDFs), matplotlib (figures).
- Cloud: web as a static export on Cloudflare Workers; API on AWS EC2 (t3.small, Mumbai) with Docker Compose
  behind Caddy (HTTPS).
- Hardware (target, simulated in the demo): Schneider Electric Altivar Solar ATV320, ESP32 + RS-485, contactors.
- AI: rules-first language understanding (default, offline); an optional hosted LLM adapter (provider SDK listed
  in pyproject.toml) and an optional hosted Indic speech adapter, both off in the demo.

## Third-party integrations or APIs used
- Data APIs (free, no key): NASA POWER (hourly sun and weather), Open-Meteo historical forecast API, Earth Search
  STAC (Sentinel-2 L2A on AWS).
- Adapters built, not connected in the demo: WhatsApp Cloud API (needs a token; the demo uses an in-app simulated
  chat), IVR provider, UPI deep links (test mode), hosted LLM, hosted Indic speech.

## Data used: source, real / sample / simulated
- Real: NASA POWER hourly, Samastipur 2016-2025; Open-Meteo archived forecasts (ECMWF IFS, GFS, ICON) 2022-2025;
  Sentinel-2 L2A; FAO-56 crop coefficients; published prices and factors (Chakhaji study, CEEW, IWMI, ACIAR,
  India GHG Program, CGWB); Altivar manuals (register map).
- Held out: weather years {v['years']} are never used for training.
- Simulated: the village and its households, the drive, the phone line, the receipts in the demo ledger.
- Sample: the Soil Health Card reader uses a sample card. Full table with labels: `docs/data.md`.

## Demo video link, 3-5 minutes *
- (add the link)

## Live demo, app or website link
- https://sinchaislot.prashantthakur.dev (start at the "90-second tour")

## Source code repository link *
- https://github.com/Prashant-thakur77/SinchaiSlot

## Presentation deck (PDF, max 15 slides) *
- `submission/deck/deck.pdf` (15 slides, 1920x1080).

## Screenshots or photos (zip)
- `submission/screenshots.zip`: architecture plus 16 screens, desktop and mobile.

## The problem today, with numbers *
- Solar pumps use about {pct(C.get('ceew_solar_pump_utilisation'))} of the energy they could give (CEEW, 1,131 pumps): {C.entry('ceew_solar_pump_utilisation').source_url}
- {pct(C.get('bihar_diesel_structures_share'))} of Bihar's groundwater structures run on diesel (IWMI): {C.entry('bihar_diesel_structures_share').source_url}
- {pct(C.get('bihar_farmers_buying_irrigation'), 1)} of farmers buy irrigation as a service (India Forum): {C.entry('bihar_farmers_buying_irrigation').source_url}
- Diesel water ₹{C.get('diesel_water_rs_per_hour')}/h vs solar water ₹{C.get('solar_water_rs_per_hour')}/h in Chakhaji, Samastipur: {C.entry('diesel_water_rs_per_hour').source_url}
- Selling solar water by the hour charges the farmer for clouds: {t('price_hourly_seller')}.
- 5 HP diesel pump ≈ {C.get('diesel_l_per_hour_5hp')} L/h (ACIAR); {C.get('co2_kg_per_l_diesel')} kg CO₂/L (India GHG Program).
- India's stage of groundwater extraction {pct(C.get('india_gw_extraction_stage'), 2)} (CGWB 2025).

## Results achieved or expected, and how measured *
- Method: simulation. {t('sim_scale')}. Same crop-water demand (FAO-56) for every policy: A owner waters only own
  land, B water sold by the hour (primary baseline), C per-m³ operator with water only, C+loads the same mill,
  cutter and batteries run greedily, D SinchaiSlot. Weather years {v['years']} held out.
- Solar energy put to work: {t('solar_used')} ({N.get('solar_used', {}).get('baseline_text', '')}).
- {t('utilisation')}.
- Price: {t('price_solar')} vs diesel {t('price_diesel')}: {t('price_cheaper')}.
- Diesel avoided: {t('diesel_avoided')}; {t('diesel_per_ha')}.
- Fairness (Gini, lower is fairer): {t('fairness')}. Tenants' need met by solar: {t('tenant_need')}.
- Groundwater cap held: {t('cap_held')}.
- Wait for water (95th percentile): {t('wait_p95')}; the same as selling by the hour ({v['wait_p95_B']} days), so
  no shorter wait is claimed.
- Solar forecast: {t('forecast_skill')}, on the held-out years.
- Agent: {v.get('ev_cases', '–')} held-out conversations, {v.get('ev_case', '–')} fully right and {v.get('ev_wrong', '–')} wrong bookings on the
  first run; now {v.get('ev2_case', '–')} right, {v.get('ev2_wrong', '–')} wrong; {t('nlu_latency')}.
- Changeover and Edge kit: tested state machines on the simulated drive (`tests/test_changeover.py`, 11 tests).
- Negative results (verbatim from proof.json):
{v['neg_list']}
- Not yet measured: field hardware, real ASR word error rate, real farmers.

## Key success metric and the improvement shown *
- Solar energy put to work: {t('solar_used')} vs {pct(N.get('solar_used', {}).get('baseline', 0))} when water is sold by the hour
  ({t('gain_from_loads')}; {t('utilisation')}).
- Farmer price: {t('price_solar')} vs diesel {t('price_diesel')} ({t('price_cheaper')}).
- Honest framing: the energy gain comes from the extra loads; against the same loads run greedily the planner is
  {t('planner_vs_greedy')}. The planner's gain is fairness (Gini) and the cap.

## Cost to build the prototype, and estimated cost to scale *
- Build: software only; no hardware bought. Data APIs free. Running cost: one AWS EC2 t3.small in Mumbai for the
  API (on-demand, billed hourly; check the AWS bill for the exact figure) and the web on Cloudflare Workers
  (static assets). Domain already owned. [exact rupee total: from the team's bills]
- Unit capex for a 5 HP / 5 kWp shared unit ≈ ₹{n(C.get('unit_capex_rs'))} (IWMI) [published].
- Retrofit on an existing pump (drive, edge controller, cabling) ≈ ₹{n(C.get('retrofit_kit_rs'))} [assumption; no vendor quote yet].
- A universal controller adds ₹{n(C.get('uspc_extra_cost_rs_5hp'))} to a 5 HP set (GIZ) [published].
- O&M ₹{n(C.get('om_rs_per_year'))} a year [assumption].
- Software per pump at scale: not yet measured; the demo runs the whole stack on one small server.

## Business model, revenue / cost model
- Payers: farmers (water per m³), mill and battery users (per kg / hour / pack), CSR, lenders and programmes
  (verified receipts, Pump Passport), owners (retrofit via financing).
- Split of pump revenue: operator (Saur Mitra) {sp['operator'] * 100:.0f}%, platform {sp['platform'] * 100:.0f}%, owner or FPO {sp['owner'] * 100:.0f}% before upkeep.
- Simulated per pump-year: revenue {v['rev_D']} (B: {v['rev_B']}); mill {v['rev_mill_D']}, battery packs {v['rev_batt_D']};
  owner/FPO {t('owner_income')}; Saur Mitra {t('operator_income')}; platform {v['platform_D']}; payback {t('payback')} (B: {v['payback_B']} years).
- Prices are assumptions, swept in the sensitivity analysis (Proof lab).

## Plan for next steps: who will use it and how it will be rolled out *
- Users: tenant and small farmers (missed call), pump owners or FPOs, a paid Saur Mitra per pump, district
  agriculture office and funders (receipts).
- Pilot: ten existing shared pumps in Samastipur; Altivar Solar drive + Edge where a drive can go in, Edge kit where
  another controller stays.
- Then clusters of pumps per village (bookings move to a neighbour), receipts as diesel-subsidy claims (Anudan
  Meter), scale through operators, FPOs and the {C.get('kusum_standalone_pumps'):,}+ standalone PM-KUSUM pumps.
- Before the pilot: field-test the drive register map and the changeover on hardware, native-speaker review of
  Maithili / Bhojpuri, a real ASR test set, vendor quotes, the CGWB block category for the cap.
- Ask: Altivar Solar drives for the pilot, an operator's field data, a Schneider mentor for EcoStruxure.

## Broader impact (social, environmental, economic)
- Environmental: {t('diesel_avoided')} per pump; groundwater cap held ({t('cap_held')}).
- Social: tenants' need met by solar {t('tenant_need')}; fairer access (Gini {t('fairness')}); booking by a free missed
  call in the farmer's language.
- Economic: water {t('price_cheaper')}; owner/FPO {t('owner_income')}; a local operator job at {t('operator_income')}.
- Scale estimates are per pump-year from the simulation; multiply only after a pilot confirms them.

## Schneider Electric Talent Community Registration * (owner action)
- Each team member registers at https://careers.se.com/event-5999/talentcommunity/form?lang=en-US
  and the team confirms the field on the portal. Nothing to fill from the repo.

## Team (deck slide 15)
- Bhavya Aggarwal (team lead), Prashant Thakur, Harsh Bhushan Pathak, Dev Prashant.

## Changed since Phase 1 (say so plainly in the answers)
- Price. Phase 1: about ₹60 an hour, "roughly half the diesel price". Now: {t('price_solar')}, {t('price_cheaper')}
  ({t('price_diesel')}). Source: `reports/numbers.json` price_solar, price_diesel, price_cheaper.
- Solar use. Phase 1: "only 40 to 60% of a solar pump's yearly energy reaches irrigation". Now: the published figure
  is {t('ceew_baseline')}; the simulation puts {t('solar_used')} to work. Source: constants.yaml (CEEW), numbers.json solar_used.
- Pump income. Phase 1: ₹54,000 a year. Now: owner/FPO {t('owner_income')}, Saur Mitra {t('operator_income')},
  payback {t('payback')}, total pump revenue {v['rev_D']} a year. Source: numbers.json owner_income, operator_income, payback.
- Farmer channel. Phase 1: a Hindi call or a WhatsApp voice note. Now: a free missed call and a callback in Maithili,
  Hindi or Bhojpuri, rules-first language understanding offline; WhatsApp text and voice notes run as a simulated
  in-app chat, with a WhatsApp Cloud API adapter built but not connected. Source: services/channels.
- Waiting time. Phase 1: cut waiting from 4+ days to 2 or 3. Now: {t('wait_p95')} in the simulation, the same as
  selling by the hour ({v['wait_p95_B']} days). Source: numbers.json wait_p95, proof.json policy B.
- Targets. Phase 1: solar use above 80%, 15 to 20 farmers per pump. Now: {t('solar_used')} (target met in
  simulation); the simulated command area has 50 households on 8.09 ha (about 20 acres). Source: proof.json setup.
- Persona. Phase 1: Ramesh farms one acre. Canonical choice in app, deck and film: Ramesh rents half an acre (0.20 ha) of wheat
  (services/api/sinchai_api/seed.py).
- Hardware. Phase 1: a "smart starter". Now: the Schneider Altivar Solar ATV320 drive plus the SinchaiSlot Edge,
  with the Edge kit for pumps on other vendors' controllers (estimated BOM ₹60,000 in `constants.yaml`).
- Regulatory & groundwater basis. PM-KUSUM Component B funds standalone pumps (grid export prohibited); MNRE USPC
  guidelines endorse secondary loads, and NISE's August 2026 draft specifies 150% torque overload for 30 s. Samastipur
  district is assessed Safe in CGWB Dynamic Groundwater Resources (~50–68% extraction stage); confirm pilot-block report.
- Operators. Phase 1: JEEViKA self-help groups run pumps as Saur Mitras. Now: the app shows a paid Saur Mitra
  (operator Sunita Kumari in the demo) or "the owner or group" running the pump (rollout screen); JEEViKA and
  self-help groups are not named in the app.
"""


def main() -> None:
    p, ev = load()
    from .numbers import write as write_numbers

    canon = write_numbers(p, ev)["numbers"]
    v = numbers(p, ev)
    v.update({"price_solar": canon["price_solar"]["text"], "price_diesel": canon["price_diesel"]["text"],
              "diesel_ha": canon["diesel_per_ha"]["text"]})
    (ROOT / "README.md").write_text(render_readme(v))
    (ROOT / "submission").mkdir(exist_ok=True)
    (ROOT / "submission" / "form-notes.md").write_text(render_form_notes(v, canon))
    (ROOT / "submission" / "deck").mkdir(parents=True, exist_ok=True)
    (ROOT / "submission" / "deck" / "numbers.json").write_text(json.dumps(v, indent=2, ensure_ascii=False))
    tpl = ROOT / "submission" / "video" / "storyboard.template.md"
    if tpl.exists():
        import re

        story = json.loads((ROOT / "reports" / "proof.json").read_text())
        vv = {**v, "diesel_rate": str(C.get("diesel_water_rs_per_hour")),
              "ceew": pct(C.get("ceew_solar_pump_utilisation"))}
        try:
            import httpx

            off = httpx.get("http://localhost:8000/api/story", timeout=5).json().get("offer") or {}
            vv["ramesh_need"] = str(round(off.get("numbers", {}).get("need_m3", 0)))
        except Exception:
            vv["ramesh_need"] = "{ramesh_need: run the API and re-publish}"
        text = re.sub(r"\{(\w+)\}", lambda m: vv.get(m.group(1), m.group(0)), tpl.read_text())
        text = text.replace("are filled from", "were filled from").replace("(see\n`storyboard.md`)", "")
        (ROOT / "submission" / "video" / "storyboard.md").write_text(text)
        _ = story
    from .deck import build_deck
    build_deck(v, ROOT / "submission" / "deck")
    print("wrote reports/numbers.json, README.md, submission/form-notes.md, submission/deck/")


if __name__ == "__main__":
    main()
