"""`make publish`: write reports/numbers.json, README.md, submission/form-notes.md and the deck from the files that
`make proof`, `make evals` and `make firmware-evidence` wrote. Nothing here computes a result."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from sinchai_schemas import constants as C
from sinchai_schemas.money import inr

ROOT = Path(__file__).resolve().parents[3]
LIVE = "https://sinchaislot.prashantthakur.dev"
REPO = "https://github.com/Prashant-thakur77/SinchaiSlot"
FILM = "https://youtu.be/C9O-axQyVFM"


def pct(x: float, d: int = 0) -> str:
    return f"{x * 100:.{d}f}%"


def read(name: str) -> dict:
    f = ROOT / "reports" / name
    return json.loads(f.read_text()) if f.exists() else {}


def sky_test() -> dict:
    """How the day forecast did on real days it was not fitted on (`make sky`)."""
    return json.loads((ROOT / "services" / "data" / "snapshots" / "day_water_model.json").read_text())["test"]


def src(key: str) -> str:
    return C.entry(key).source_url


def unverified() -> tuple[list[str], list[str]]:
    reg = yaml.safe_load((ROOT / "docs/schneider/register_map.yaml").read_text())["registers"]
    flt = yaml.safe_load((ROOT / "docs/schneider/fault_codes.yaml").read_text())["faults"]
    return ([r["mnemonic"] for r in reg if not r.get("verified")], [f["mnemonic"] for f in flt if not f.get("verified")])


def compare_table(canon: dict) -> str:
    w = canon["ways"]
    out = [f"| In one year, one 5 HP pump | {w['A']} | {w['B']} | **{w['D']}** |", "|---|---|---|---|"]
    out += [f"| {r['label']}<br><sub>{r['note']}</sub> | {r['A']['text']} | {r['B']['text']} | **{r['D']['text']}** |" for r in canon["compare"]]
    return "\n".join(out)


def pump_table(p: dict) -> str:
    rows = "\n".join(f"| {x['pump']} | {x['logged_h']:,.0f} | {x['simulated_h']:,.0f} | {(x['simulated_h'] / x['logged_h'] - 1) * 100:+.0f}% |"
                     for x in p["field_check"]["pumps"])
    return "| Pump | Hours sold, seller's log | Hours sold, simulated | Difference |\n|---|---|---|---|\n" + rows


def what_if_table(p: dict) -> str:
    """One line for each assumption that might be wrong."""
    h = p["headline"]
    keep = lambda v: inr(round(v, -3))  # noqa: E731
    out = ["| If this is different | Fields finished | Sun used | The owner keeps |", "|---|---|---|---|",
           f"| **As published** | **{pct(h['finished_D'])}** | **{pct(h['solar_used_D'])}** | **{keep(round(h['owner_cash_D']))}** |"]
    for r in sorted(p["what_if"], key=lambda r: r["owner_cash_rs"]):
        full, sun = (pct(r[k]) if k in r else "same" for k in ("full_service_share", "solar_share_used"))
        if r["group"] == "No machines":
            sun = "less"
        out.append(f"| {r['group']}: {r['point']} | {full} | {sun} | {keep(r['owner_cash_rs'])} |")
    return "\n".join(out)


def render_readme(canon: dict, p: dict, ev: dict, fw: dict) -> str:
    n = canon["numbers"]
    t = lambda k: n[k]["text"]  # noqa: E731
    regs, faults = unverified()
    n_assumed = sum(c.kind == "assumption" for c in C.all_constants().values())
    limits = "\n".join(f"- {x}" for x in canon["limits"])
    passed = [f"- {r['rule']}." for r in fw.get("results", []) if r["passed"]]
    rules = "\n".join(passed[:6]) + f"\n\n<details><summary>All {len(passed)} rules it passed</summary>\n\n" + "\n".join(passed[6:]) + "\n\n</details>"
    agent = ev.get("agent", {})
    sky = sky_test()
    now = ev.get("consent", {}).get("now", {})
    yes, real = sum(x["yes_understood"] for x in now.values()), sum(x["real_yes"] for x in now.values())
    asked = f" It understood {yes} of {real} real yeses at once and asked the others again." if real else ""
    return f"""# SinchaiSlot

**A solar pump given to one farmer in Bihar runs {t('hours_today')}. The farmer next door burns diesel.**

SinchaiSlot is ride-sharing for solar pumps: water rides first, and the empty seats go to the flour mill. Neighbours book
water with a missed call. The planner says yes only to fields the sun can finish. A Schneider Electric Altivar Solar drive runs the
pump and measures the water. Every run leaves a receipt.

| | |
|---|---|
| Live demo | {LIVE} |
| 90-second tour | {LIVE}/judge |
| Film | {FILM} |
| Where we would start | Pusa block, Samastipur district, Bihar |
| Entry | Schneider Electric Yuva Yodha Energy Tech Hackathon 2026, Challenge 1: Sustainable Agriculture |

![One day at the pump, from the running app: the morning plan, a missed call, the new plan, the drive, the 13:40 cloud, the receipt](docs/img/one-day.gif)

## The problem
- {pct(C.get('bihar_farmers_buying_irrigation'))} of Bihar's farmers buy water from somebody else's pump ([survey of 2019]({src('bihar_farmers_buying_irrigation')})).
- Diesel water cost ₹{C.get('diesel_water_rs_per_hour')} an hour in Chakhaji, Samastipur ([field paper]({src('diesel_water_rs_per_hour')})).
- Solar pumps given out one to a farmer run {t('hours_today')}. The same pump runs {C.get('shared_pump_hours_low'):,} to
  {C.get('shared_pump_hours_high'):,} hours when its owner sells water ([India Forum]({src('bihar_owner_pump_hours_low')})).
- Where owners do sell, they sell by the hour. The farmer pays the same under cloud, for less water: {t('price_hourly_seller')}.

## What changes
{compare_table(canon)}

The middle of {n['sim_scale']['value']} simulated years for each way of running the pump. The villages are built from the logs of seven
real pumps in Samastipur, and run on the real weather of {' and '.join(map(str, p['setup']['years']))}. Diesel per pump: {t('diesel_avoided')},
{n['diesel_avoided']['range_text']}; {t('co2_avoided')}.

## How a day works
1. **Missed call.** The farmer rings and hangs up; it costs nothing. Saathi calls back in Hindi, Maithili, Bhojpuri or English, works out the
   water the crop needs (FAO-56) and offers a time and a price.
2. **A promise that can be kept.** The planner offers a time only if the sun can finish the field. {t('promises_kept')}.
3. **The drive runs and measures.** The Altivar Solar drive starts the pump. Its speed and power give the cubic metres. When a cloud
   comes the day is planned again, and every farmer whose time moves gets a call.
4. **Spare sun works.** The same drive switches to the flour mill and the chaff cutter, one motor at a time.
5. **A receipt for every run.** Water, energy, price and diesel saved, chained so that a changed receipt shows.

![The software plans, the controller at the pump decides: people, server, and the controller with the Altivar Solar drive](docs/architecture.png)

## Can you trust the numbers?
**We tested the simulation on real pumps first.** Seven sellers in one Samastipur village logged their hours from April 2017 to March 2018.
We gave the simulation their land, their buyers and that year's sun and rain. One number was fitted, to the total only.

{pump_table(p)}

Correlation {n['field_check']['value']:.2f}, average error {pct(p['field_check']['predicted']['mean_error_per_pump'])}. A second check was not fitted at all: {t('hours_check')}.

**We compared with what people do today,** not with nothing: the owner's land only, and water sold by the hour.

**We opened the comparison years last.** The planner and the forecast were set on 2022 and 2023. The solar forecast has {t('forecast_skill')}, on 2024 and 2025.

**We check it against the real sky, up to yesterday.** Three weather services say each evening what sun to expect; our model turns that into water.
On {sky['days']} days of 2026, none of them used for the fit, the sun gave at least our dim-day figure on {pct(sky['at_least_low'])}. The middle figure was off by
{sky['off_by_m3']:.0f} m³ a day; guessing "the same as yesterday" was off by {sky['yesterday_off_by_m3']:.0f} m³. The home page shows today and the last 30 days, misses included (`make sky`).

**We changed the assumptions.** What the owner keeps when one of them is wrong:

{what_if_table(p)}

**We tested the yes.** {t('consent')}.{asked} On {agent.get('cases', 0)} full test conversations it got {pct(agent.get('case_success', 0), 1)} right with
{agent.get('wrong_bookings', 0)} wrong bookings, after fixes from a first run that is kept in `reports/evals.json`.

**We ran the controller.** The real ESP32 firmware runs in an emulator against the simulated drive (`make firmware-evidence`):
{rules}

## What it does not do
{limits}
- It has not run in a village. The farmers, the drive and the phone line in the demo are simulated.

## What it costs, and who earns
| | |
|---|---|
| Kit for a pump that already stands there | {t('kit')}, [part by part](docs/schneider/design-pack.md) |
| Water | {t('price_solar')}; {t('price_cheaper')}, {n['price_cheaper']['range_text']} |
| The owner keeps | {t('owner_income')}; {n['owner_income']['baseline_text']} |
| The kit is paid back in | {t('payback')} |
| Without a mill or a cutter | {t('without_machines')} |
| If a group hires an operator | {t('hired_operator')} |
| Our fee | {t('platform_fee')} |

Farmers save {t('farmers_save')}. {t('break_even').capitalize()}, so an owner who already sells water gains little and the farmers gain most.

## Water and carbon
Cheaper water can empty a well, so the cap comes first. {t('groundwater').capitalize()}. Two of the district's 20 blocks are critical and four
semi-critical ([CGWB, 2025]({src('samastipur_stressed_blocks')})); there the cap is cut and the planner refuses bookings above it. No field gets
more than its crop needs. CO₂ counts only the diesel that was not burned.

## Why the Altivar Solar drive
| The drive | What SinchaiSlot does with it |
|---|---|
| Finds the best working point of the panels by itself | The pump gives water from early morning, without a battery |
| Reports speed and power over Modbus | The meter: both give the flow through the pump curve |
| Holds settings for several motors | One drive for the pump, the mill and the cutter, changed over at standstill through interlocked contactors |
| Reports fault codes | The Copilot tells the operator what to check, from the drive's manual |
| Stops by itself when the controller goes silent | No pump runs away when the network or the board fails |

The voltages, currents, fuses, wiring and parts are worked out in the [design pack](docs/schneider/design-pack.md); each limit has its page in
Schneider's manual. A pump with another maker's controller can join with a relay and an energy meter, without the mill.

## Run it
```bash
docker compose up --build    # web on :3000, API on :8000, a simulated drive on Modbus :5020
make test                    # Python tests, then the browser tests
make proof                   # the yearly comparison, about half an hour
make evals                   # conversations, the yes test, the optimiser
make firmware-evidence       # the controller rules on the emulated ESP32
make publish                 # README, deck and numbers from the files above
```
No key or account is needed. Without Docker: `uv sync -p 3.12`, `make api`, and in `apps/web`: `pnpm install && pnpm dev`.

## Where things are
| Part | Folder |
|---|---|
| Forecast, crop water, promises, day plan | `services/planner` |
| Groundwater cap | `services/jalprahari` |
| Altivar register map, drive simulator, three-motor changeover, design pack | `services/devices`, `docs/schneider` |
| Controller: Python and ESP32 firmware | `services/edge` |
| Receipts, audit, pump passport | `services/rasid` |
| Assistant, operator's helper, accounts, API | `services/api` |
| Phone line, WhatsApp, USSD, speech, with simulators | `services/channels`, `services/speech` |
| Yearly comparison and the check against real pumps | `services/sim` |
| Web app | `apps/web` |
| Why things are the way they are | `docs/decisions` |

More: [the plan for the first pump](docs/pilot.md), [architecture](docs/architecture.md), [planner](docs/optimiser.md), [agents](docs/agents.md), [data](docs/data.md),
[messages between controller and platform](docs/edge-protocol.md).

## Real, simulated, assumed
- **Real:** sun and weather (NASA POWER, 2016 to 2025), archived forecasts (ECMWF, GFS, ICON), today's forecast and the satellite's sunlight
  (Open-Meteo, refreshed every hour), Sentinel-2 images, the seven pumps' logs, prices with a source.
- **Simulated:** who asks for water on which day, the pump, the drive, the phone line.
- **Assumed:** {n_assumed} values we found no source for, each marked with its reason in `packages/schemas/sinchai_schemas/constants.yaml`.
- **To check before a field trial:** Altivar registers without a published address ({', '.join(regs)}; never read), fault codes without a
  confirmed number ({', '.join(faults) or 'none'}), a vendor quote for the kit, today's diesel and mill prices, and our Maithili and Bhojpuri
  sentences with a native speaker.
"""


def render_form_notes(canon: dict, p: dict, ev: dict, fw: dict) -> str:
    """Fact bullets for each Phase 2 form field. The team writes the final answers in its own words."""
    n = canon["numbers"]
    t = lambda k: n[k]["text"]  # noqa: E731
    limits = "\n".join(f"- {x}" for x in canon["limits"])
    table = "\n".join(f"- {r['label']} ({r['note']}): own land only {r['A']['text']}; by the hour {r['B']['text']}; SinchaiSlot {r['D']['text']}."
                      for r in canon["compare"])
    rules = "\n".join(f"  - {r['rule']}." for r in fw.get("results", []) if r["passed"])
    sky = sky_test()
    return f"""# Phase 2 form: facts for each field

Facts only. The team writes the answers in its own words: the competition's terms bar unauthorised AI-generated text. Every number is
copied from `reports/numbers.json` (proof of {canon['proof_generated_at'][:16]}).

## Change these if you pasted the older text
| Older answer | Now |
|---|---|
| ₹3.00 per m³, 25% cheaper than diesel at ₹4.00 | {t('price_solar')}; diesel {t('price_diesel')}; {t('price_cheaper')} ({n['price_cheaper']['range_text']}) |
| 94% of the sun used | {t('solar_used')}; {n['solar_used']['baseline_text']} |
| Diesel avoided, one exact figure | {t('diesel_avoided')}, {n['diesel_avoided']['range_text']} |
| Cap held in 100% of runs against 0% | Drop it. {t('groundwater')} |
| Owner or FPO income, payback of the ₹6 lakh unit | The owner keeps {t('owner_income')}; the kit is {t('kit')}, paid back in {t('payback')} |
| Income from battery packs | None is counted |
| Platform share of revenue | {t('platform_fee')} |
| 10 synthetic villages, 50 households | {t('sim_scale')}; about {p['setup']['households']} buyer households and {p['setup']['area_ha']:.0f} ha in the middle village |
| Wait of 3 days or less for 95% of requests | Drop it. Say: {t('finished')} |

## Project name
- SinchaiSlot.

## Prototype stage
- Working software prototype, live on the web. The controller firmware runs in an ESP32 emulator against a simulated Altivar drive. Not yet on
  physical hardware, not yet in a village.

## What the prototype does, key features built
- Missed call, callback in Hindi, Maithili, Bhojpuri or English, water sized to the crop, booking only on a clear yes ({t('consent')}).
- Promises only what the sun can finish: {t('promises_kept')}.
- Plans the day from a solar forecast and plans again when a cloud comes; calls every farmer whose time moves.
- Runs and meters the pump through the Altivar Solar ATV320 register map; switches one drive between pump, mill and cutter.
- Receipt for every run, chained; accounts in plain questions; groundwater cap for each block.
- Works through a network cut; controller rules shown on the real firmware:
{rules}

## Architecture diagram (upload)
- `submission/architecture.pdf`; text in `docs/architecture.md`; electrical design in `docs/schneider/design-pack.md`.

## Technologies used
- Python 3.12, TypeScript, C++ (ESP32). FastAPI, Postgres with TimescaleDB and PostGIS, MQTT (Mosquitto), Modbus TCP and RTU.
- HiGHS (stochastic MILP), LightGBM (quantile solar forecast), pvlib, scikit-learn.
- Next.js 16, React 19, Tailwind 4, MapLibre. Playwright with accessibility checks.
- Cloudflare Workers for the web, AWS EC2 (Mumbai) with Docker Compose and Caddy for the API.
- Target hardware: Schneider Electric Altivar Solar ATV320, TeSys contactors, ESP32-S3 with isolated RS-485.

## Third-party integrations or APIs
- NASA POWER, Open-Meteo (archived forecasts; and live, once an hour: today's forecast and the satellite's sunlight), Sentinel-2 through
  Earth Search. All free, no key.
- Built but not connected in the demo: WhatsApp Cloud API, a phone-line provider, UPI links (test mode), hosted language model, hosted speech.

## Data used: source, real, sample or simulated
- Real: weather 2016 to 2025; archived forecasts 2022 to 2025; satellite images; logs of seven shared pumps in Samastipur, 2017-18 (published field
  paper); published prices; Altivar manuals.
- Simulated: who asks for water when, the pump and drive, the phone line, the receipts in the demo.
- Sample: one Soil Health Card.

## Links
- Live {LIVE} · Code {REPO} · Film {FILM} · Deck `submission/deck/deck.pdf` · Screenshots `submission/screenshots.zip`

## The problem today, with numbers
- Subsidised solar pumps run {t('hours_today')}; the same pump runs {C.get('shared_pump_hours_low'):,} to {C.get('shared_pump_hours_high'):,} when water is sold: {src('bihar_owner_pump_hours_low')}
- {pct(C.get('bihar_farmers_buying_irrigation'), 1)} of Bihar's farmers buy irrigation (2019 survey): {src('bihar_farmers_buying_irrigation')}
- Diesel water ₹{C.get('diesel_water_rs_per_hour')} an hour, solar ₹{C.get('solar_water_rs_per_hour')} an hour in Chakhaji: {src('diesel_water_rs_per_hour')}
- By the hour the farmer pays for clouds: {t('price_hourly_seller')}.
- Two of Samastipur's 20 blocks are critical, four semi-critical (CGWB 2025): {src('samastipur_stressed_blocks')}

## Results, and how measured
{table}
- Method: {t('sim_scale')}. {t('field_check').capitalize()}.
- Second check: {t('hours_check')}.
- {t('diesel_per_ha')}; {t('co2_avoided')}.
- Planner alone: {t('planner_vs_queue')}; {t('half_watered')}.
- Forecast: {t('forecast_skill')}.
- On the real sky of 2026, {sky['days']} days: at least the dim-day water on {pct(sky['at_least_low'])}; the middle figure off by {sky['off_by_m3']:.0f} m³ a day, "same as
  yesterday" by {sky['yesterday_off_by_m3']:.0f} m³. The home page shows today and the last 30 days.
- Limits, in our own published words:
{limits}

## Key success metric
- Per hectare a year, against a pump that waters only its owner's land: {t('diesel_per_ha')}; farmers save {t('farmers_save')}.

## Cost to build and to scale
- Build: software only, no hardware bought. [Exact rupees: from the team's bills.]
- Kit on an existing pump: {t('kit')}. {n['kit']['how']}.
- Running: ₹{C.get('om_fixed_rs_per_year'):,} a year and ₹{C.get('om_rs_per_hour')} an hour of pumping for upkeep; our fee {t('platform_fee')}.

## Business model
- Farmers pay {t('price_solar')}. The mill takes ₹{C.get('mill_rs_per_kg'):.0f} a kg, the cutter ₹{C.get('chaff_cutter_rs_per_hour')} an hour.
- The owner keeps {t('owner_income')} ({n['owner_income']['baseline_text']}). Payback of the kit: {t('payback')}.
- {t('break_even').capitalize()}. Without machines: {t('without_machines')}.
- With a hired operator: {t('hired_operator')}.
- We earn {t('platform_fee')}. Buyers of the kit: owners of subsidised pumps, FPOs, women's groups, state programmes.

## Next steps
- Two pumps first, one watering season: measure flow against the drive's reading, count buyers, log every refused request.
- Go where there is no farm power line yet: a neighbour with electric power sells at ₹80 to {C.get('electric_water_rs_per_hour_2021')} an hour.
- Then ten pumps through an FPO, then state programmes.
- Before the first pump: vendor quote, changeover on a real drive, native-speaker check, NBPDCL's list of connections.

## Broader impact
- Environment: {t('diesel_per_ha')}. {t('groundwater').capitalize()}.
- Social: {t('tenants')}. Booking needs no smartphone, no reading and no money on the phone.
- Economy: farmers save {t('farmers_save')}; flour and fodder machines next to the pump.

## For each team member
- Register at https://careers.se.com/event-5999/talentcommunity/form?lang=en-US
"""


def main() -> None:
    from .deck import build_deck
    from .numbers import write as write_numbers
    from .pilot_doc import render as render_pilot

    p, ev, fw = read("proof.json"), read("evals.json"), read("firmware.json")
    canon = write_numbers(p, ev)
    (ROOT / "README.md").write_text(render_readme(canon, p, ev, fw))
    if pilot := read("pilot.json"):
        (ROOT / "docs" / "pilot.md").write_text(render_pilot(canon, p, pilot))
    sub = ROOT / "submission"
    (sub / "deck").mkdir(parents=True, exist_ok=True)
    (sub / "form-notes.md").write_text(render_form_notes(canon, p, ev, fw))
    build_deck(canon, p, sub / "deck")
    print("wrote reports/numbers.json, README.md, docs/pilot.md, submission/form-notes.md, submission/deck/")


if __name__ == "__main__":
    main()
