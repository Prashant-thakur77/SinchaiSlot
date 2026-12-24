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


def machines_table(canon: dict) -> str:
    w = canon["same_machines"]["ways"]
    out = [f"| Same pump, same mill, same cutter | {w['B+loads']} | {w['C+loads']} | **{w['D']}** |", "|---|---|---|---|"]
    out += [f"| {r['label']}<br><sub>{r['note']}</sub> | {r['B+loads']['text']} | {r['C+loads']['text']} | **{r['D']['text']}** |"
            for r in canon["same_machines"]["rows"]]
    return "\n".join(out)


def payback_table(canon: dict) -> str:
    rows = "\n".join(f"| {r['what']} | {inr(round(r['rs'], -3))} | {inr(round(r['cash_rs'], -3))} | {r['years']:.1f} years |" for r in canon["numbers"]["payback"]["rows"])
    return "| What is bought | Price | Cash a year | Paid back in |\n|---|---|---|---|\n" + rows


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


# The rules the README shows first; the others are behind a click.
FIRST_RULES = ("With the link down", "When the board loses power", "Water, flour mill and chaff cutter", "Mill and cutter start only",
               "After the emergency stop", "A board that no longer hears", "The water meter decides", "Plans, resets and the time")


def tuning_table(t: dict) -> str:
    """How the promise was chosen (`make tuning`); the rule we kept is in bold."""
    out = [f"| {t['table'][0]['runs']} village-years of {' and '.join(map(str, t['years']))} | Fields finished | Half watered | Promises kept |", "|---|---|---|---|"]
    for r in t["table"]:
        cells = [r["rule"], pct(r["full_service_share"], 1), pct(r["half_watered_share"], 1),
                 pct(r["promises_kept"], 1) if "promises_kept" in r else "none made"]
        kept = r["setting"] == {"sure": t["kept"]["sure"]}
        out.append("| " + " | ".join(f"**{c}**" if kept else c for c in cells) + " |")
    return "\n".join(out)


def fill(text: str, name: str, body: str) -> str:
    """Put `body` between the two marks of that name in a page that is otherwise written by hand."""
    start, end = f"<!-- {name}: written by make publish -->", f"<!-- end of {name} -->"
    before, rest = text.split(start)
    return before + start + "\n" + body + "\n" + end + rest.split(end)[1]


def render_readme(canon: dict, p: dict, ev: dict, fw: dict) -> str:
    n = canon["numbers"]
    t = lambda k: n[k]["text"]  # noqa: E731
    regs, faults = unverified()
    n_assumed = sum(c.kind == "assumption" for c in C.all_constants().values())
    limits = "\n".join(f"- {x}" for x in canon["limits"])
    passed = [f"- {r['rule']}." for r in fw.get("results", []) if r["passed"]]
    shown = [r for start in FIRST_RULES for r in passed if r.startswith(f"- {start}")]
    rest = [r for r in passed if r not in shown]
    rules = "\n".join(shown) + f"\n\n<details><summary>The other {len(rest)} of the {len(passed)} rules it passed</summary>\n\n" + "\n".join(rest) + "\n\n</details>"
    agent = ev.get("agent", {})
    sky = sky_test()
    now = ev.get("consent", {}).get("now", {})
    yes, real = sum(x["yes_understood"] for x in now.values()), sum(x["real_yes"] for x in now.values())
    asked = f" It understood {yes} of {real} real yeses at once and asked the others again." if real else ""
    if "questions" in n:
        asked += f" {t('questions')}. The others were asked again. We have widened the rules since, and a question it does not know now goes to the operator."
    return f"""# SinchaiSlot

**A solar pump given to one farmer in Bihar runs {t('hours_today')}. The farmer next door burns diesel.**

SinchaiSlot is ride-sharing for solar pumps: water rides first, and the empty seats go to the flour mill. Neighbours book
water with a missed call. The planner says yes only to fields the sun can finish. A Schneider Electric Altivar Solar drive runs the
pump and checks the water meter. Every run leaves a receipt.

| | |
|---|---|
| Live demo | {LIVE} |
| 90-second tour | {LIVE}/judge |
| Film | {FILM} |
| Where we would start | Pusa block, Samastipur district, Bihar |
| Entry | Schneider Electric Yuva Yodha Energy Tech Hackathon 2026, Challenge 1: Sustainable Agriculture |

![One day at the pump, from the running app: the morning plan, a missed call, the new plan, the drive, the cloud, the receipt](docs/img/one-day.gif)

The day was not picked by hand. It is the dry day of {' and '.join(map(str, p['setup']['years']))} that lost the most water to a cloud the forecast had missed. So the flour mill waits on this day; in the
comparison below it grinds on {round(p['policies']['D']['mill_days_share']['p50'] * 10)} days of 10.

## The problem
- {pct(C.get('bihar_farmers_buying_irrigation'))} of Bihar's farmers buy water from somebody else's pump ([survey of 2019]({src('bihar_farmers_buying_irrigation')})).
- Water from a hired diesel pump cost ₹{C.get('diesel_water_rs_per_hour')} an hour in Chakhaji, Samastipur, in 2016 to 2018 ([field paper]({src('diesel_water_rs_per_hour')})),
  and ₹{C.get('diesel_water_rs_per_hour_2021')} across Bihar in 2021-22 ([1,440 farmers]({src('diesel_water_rs_per_hour_2021')})). So two in three wheat growers water only once or twice.
- A missed watering costs more than the water: {t('watering_worth')} ([survey of 7,649 growers]({src('wheat_t_per_ha_for_one_more_watering')})).
- Solar pumps given out one to a farmer, small ones of 2 to 3 kW, run {t('hours_today')}. Bigger ones of 5 to 6 HP, whose owners laid pipe
  and sell water to their neighbours, run {C.get('shared_pump_hours_low'):,} to {C.get('shared_pump_hours_high'):,} hours ([India Forum]({src('bihar_owner_pump_hours_low')})).
- Those owners mostly sell by the hour. The farmer pays the same under cloud, for less water: {t('price_hourly_seller')}. Nobody says beforehand
  whether the field will be finished.

## What changes
{compare_table(canon)}

The middle of {n['sim_scale']['value']} simulated years for each way of running the pump. The villages are built from the logs of seven
real pumps in Samastipur, and run on the real weather of {' and '.join(map(str, p['setup']['years']))}. Diesel not burned: {t('diesel_avoided')},
{n['diesel_avoided']['range_text']}, which is {t('co2_avoided')}. We count only fields that buy water: {t('diesel_net')}.

**Is it the planning, or only the mill?** We gave the other sellers the same mill and cutter:

{machines_table(canon)}

The helper, the operator and the upkeep cost the same in all three columns. An hourly seller with a mill earns the most; a plain queue also leaves the
owner more than we do, and most of that is our fee. What the fee buys is for the farmers: {t('family_saves')}, against
{n['family_saves']['baseline_text']}, and a yes they can rely on.

**What makes the difference is three rules.** Finish the field that has started. Then water the one that dries out first. Say no at once when the sun is short.
The result: {t('planner_fields')}, more in {n['planner_fields']['better_in']}; and {t('half_watered')}.
The rules are simple enough for a notebook: {t('notebook')}. The yes or no by itself finishes no extra field: {t('without_yes')}. It is there
because whoever hears no in the morning can hire a pump the same day, and whoever hears yes can count on it.

**What the software is for** is to keep the rules for a hundred families at once: it answers the missed call, knows what the crop needs, tells each a time ({t('told_time')}), calls again when a cloud comes, counts the
water and gives the mill what is left. If the server and the forecast are gone, the operator can go on from the list on the board.

**So this is who we would start with:** a pump that belongs to a group and is run by one person who earns from every cubic metre. {t('group_pump')[:1].upper() + t('group_pump')[1:]}.
Then owners whose pump waters only their own land today. Not the seller who already sells by the hour: {t('extra_over_hourly')}.

## How a day works
1. **Missed call.** The farmer rings and hangs up; it costs nothing. Saathi calls back in Hindi, Maithili, Bhojpuri or English, works out the
   water the crop needs (FAO-56) and offers a time and a price for the field, in kattha.
2. **A promise that can be kept, or a clear no.** A field gets a yes only if the sun can finish it before the crop needs the water, inside the
   groundwater cap. Everyone else hears no at once, with the price of the nearest diesel pump, and gets a call when a place becomes free.
   {t('promises_kept')[:1].upper() + t('promises_kept')[1:]}.
3. **The drive runs, the water is counted.** The Altivar Solar drive starts the pump and a meter on the pipe counts the cubic metres. The
   drive's speed gives the same figure a second time, and stands in when the meter is silent. When a cloud comes the day is planned again, and every farmer whose time moves gets a call.
4. **Spare sun works.** The same drive switches to the flour mill, or to the chaff cutter when the sun is too weak for the mill, one motor at a time.
5. **A receipt for every run.** Water, energy, price and diesel saved, chained so that a changed receipt shows.

![The software plans, the controller at the pump decides: people, server, and the controller with the Altivar Solar drive](docs/architecture.png)

## Can you trust the numbers?
**We tested the simulation on real pumps first.** Seven sellers in one Samastipur village logged their hours in 2017-18.
We gave the simulation their land, their buyers and that year's sun and rain. One number was fitted, to the total only: the fields of these buyers need about
three times the water that the pumps sold, so {pct(p['field_check']['fitted']['share_of_irrigations_bought_here'])} of the waterings are asked for here, and the rest are skipped or bought elsewhere.

{pump_table(p)}

Correlation {n['field_check']['value']:.2f}, average error {pct(p['field_check']['predicted']['mean_error_per_pump'])}. But {t('land_rule')}. So this
table shows that the simulation is not far off, and no more. The real test is the first season, and [what it should show](docs/pilot.md) is written down already.

**A good year and a poor one.** Finished in time: {t('finished_by_year')}, against {n['finished_by_year']['by_the_hour_text']} by the hour. {n['finished_by_year']['how']}.

**The app runs the rule we tested.** The yes or no on the phone, the water for each field, the cloud rule and the price come from the code of the comparison. Each of
the three pumps in the app has {C.get('command_area_ha'):.0f} hectares, like the real ones, and {C.get('households_per_pump')} households, about half as many.

**We compared with what people do today,** not with nothing: the owner's land only, and water sold by the hour.

**The rules were chosen on other years.** The planner and the forecast were set on 2022 and 2023, and the comparison runs on 2024 and 2025. We ran it again after every change to
the model; the changes are in [the decision notes](docs/decisions). On 2024 and 2025 the solar forecast has {t('forecast_skill')}.

**We check it against the real sky, up to yesterday.** Three weather services say each evening what sun to expect; our model turns that into water.
On {sky['days']} days of 2026, none of them used for the fit, the sun gave at least our dim-day figure on {pct(sky['at_least_low'])}. The middle figure was off by
{sky['off_by_m3']:.0f} m³ a day; guessing "the same as yesterday" was off by {sky['yesterday_off_by_m3']:.0f} m³. The home page shows today and the last 30 days, misses included (`make sky`).

**We changed the assumptions.** What the owner keeps when one of them is wrong. If farmers can wait longer, {t('waits')}.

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
| Flour mill and chaff cutter | {t('machines')} |
| Buried pipe to the fields, 300 m | {t('pipe')} |
| Water | {t('price_solar')}; {t('price_cheaper')}, {n['price_cheaper']['range_text']} |
| The owner keeps | {t('owner_income')}; {n['owner_income']['baseline_text']} |
| Without a mill or a cutter | {t('without_machines')} |
| If a group hires an operator | {t('hired_operator')} |
| Our fee | {t('platform_fee')}; calls, SIM and server cost us about ₹{C.get('service_cost_rs_per_month')} of it |

{payback_table(canon)}

These years count every buyer from the first day and no loan. Farmers save {t('farmers_save')}. {t('break_even').capitalize()}, if neither
has a mill.

**A pump that still has its supplier's care.** Suppliers of subsidised pumps must maintain them for five years ([ministry rules, 5.4]({C.source('mnre_kusum_2024')})). We start with
older pumps, or with the supplier's and the agency's written consent; the old controller stays on the wall and can be connected again in an hour.
**A pump not bought yet** should be ordered with a controller that runs several machines, which adds about {inr(C.get('uspc_extra_cost_rs_5hp'))} to a 5 HP set; the same rules ask states to offer it, for a chaff
cutter or a flour mill. Our kit is for the pumps that stand there already, and it adds the water meter, the third motor and the booking.

## Water and carbon
Cheaper water can empty a well, so there is a cap. {t('groundwater')[:1].upper() + t('groundwater')[1:]}. {n['groundwater']['how'].split('. ')[1]}.
The rule: in a safe block a pump may give its fields what the ground can give them, or what the same fields drew the year before, whichever is more. In a
semi-critical block it may give no more than last year. In a critical block we do not start. Two of the district's 20 blocks are critical and four
semi-critical ([CGWB, 2025]({src('samastipur_stressed_blocks')})). The planner refuses bookings above the cap, and no field gets more than its crop needs.

**What one pump cannot do.** {t('whole_village')[:1].upper() + t('whole_village')[1:]}. A farmer we refuse can still hire a diesel pump. Bringing the total down takes other
crops and less waste, not a better pump.

CO₂ counts only the diesel that was not burned: {t('co2_avoided')}. It would be {t('diesel_if_half_is_new')}, and some of it will be: {n['diesel_if_half_is_new']['how'][0].lower() + n['diesel_if_half_is_new']['how'][1:]}.

## Why the Altivar Solar drive
| The drive | What SinchaiSlot does with it |
|---|---|
| Finds the best working point of the panels by itself | The pump gives water from early morning, without a battery |
| Reports speed and power over Modbus | A second water meter: both give the flow through the pump curve, which checks the meter on the pipe and stands in for it |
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
| ₹3.50 per m³, 42% cheaper than diesel | {t('price_solar')}; {t('price_cheaper')} ({n['price_cheaper']['range_text']}) |
| Owner or FPO income, payback of the ₹6 lakh unit, or 3.1 years for the kit | The owner keeps {t('owner_income')}. The kit is {t('kit')}, mill and cutter {t('machines')}, pipe {t('pipe')}. {t('payback')} |
| "The same pump runs 1,000 to 1,500 hours when its owner sells" | Not the same pump: small ones of 2 to 3 kW against 5 to 6 HP pumps with buried pipe |
| The cloud at 13:40 on 2 March 2024 | The replay is now 24 February 2024, the cloud comes at 11:30 |
| 154 m³ or half an acre for Ramesh | Six kattha of wheat, ₹284 for the whole field |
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
- Promises only what the sun can finish, and says a clear no to everyone else, with the price of a diesel pump: {t('promises_kept')}. The app and the
  yearly comparison use the same rule.
- Plans the day from a solar forecast and plans again when a cloud comes; calls every farmer whose time moves.
- Runs the pump through the Altivar Solar ATV320 register map and puts the drive's own count of the water beside the meter's on every receipt; switches one drive between pump, mill and cutter.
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
- Subsidised solar pumps run {t('hours_today')}; bigger pumps with buried pipe run {C.get('shared_pump_hours_low'):,} to {C.get('shared_pump_hours_high'):,} when water is sold: {src('bihar_owner_pump_hours_low')}
- {pct(C.get('bihar_farmers_buying_irrigation'), 1)} of Bihar's farmers buy irrigation (2019 survey): {src('bihar_farmers_buying_irrigation')}
- Diesel water ₹{C.get('diesel_water_rs_per_hour')} an hour, solar ₹{C.get('solar_water_rs_per_hour')} an hour in Chakhaji: {src('diesel_water_rs_per_hour')}
- By the hour the farmer pays for clouds: {t('price_hourly_seller')}.
- Two of Samastipur's 20 blocks are critical, four semi-critical (CGWB 2025): {src('samastipur_stressed_blocks')}

## Results, and how measured
{table}
- Method: {t('sim_scale')}. {t('field_check').capitalize()}.
- Second check: {t('hours_check')}.
- {t('diesel_per_ha')}; {t('co2_avoided')}.
- Same mill and cutter for everybody: {"; ".join(f"{r['label'].lower()} {r['B+loads']['text']} by the hour, {r['C+loads']['text']} per m³ in a queue, {r['D']['text']} with us" for r in canon['same_machines']['rows'])}.
- What is new is the answer: {t('without_yes')}. The order does the finishing: {t('notebook')}; ours {pct(n['finished']['value'])}. {t('planner_vs_queue').capitalize()}; {t('half_watered')}.
- Year by year: {t('finished_by_year')}; {n['finished_by_year']['how'][0].lower() + n['finished_by_year']['how'][1:]}.
- If farmers can wait longer, {t('waits')}.
- What a watering is worth: {t('watering_worth')}.
- {t('diesel_net')}.
- Forecast: {t('forecast_skill')}.
- On the real sky of 2026, {sky['days']} days: at least the dim-day water on {pct(sky['at_least_low'])}; the middle figure off by {sky['off_by_m3']:.0f} m³ a day, "same as
  yesterday" by {sky['yesterday_off_by_m3']:.0f} m³. The home page shows today and the last 30 days.
- Limits, in our own published words:
{limits}

## Key success metric
- Farmers' fields finished in time: {t('finished')}.
- Diesel: {t('diesel_per_ha')}; {t('diesel_net')}. {t('family_saves')}.

## Cost to build and to scale
- Build: software only, no hardware bought. [Exact rupees: from the team's bills.]
- Kit on an existing pump: {t('kit')}. {n['kit']['how']}. Mill and cutter {t('machines')}; pipe {t('pipe')}.
- Running: ₹{C.get('om_fixed_rs_per_year'):,} a year and ₹{C.get('om_rs_per_hour')} an hour of pumping for upkeep; our fee {t('platform_fee')}.

## Business model
- Farmers pay {t('price_solar')}. The mill takes ₹{C.get('mill_rs_per_kg'):.0f} a kg, the cutter ₹{C.get('chaff_cutter_rs_per_hour')} an hour.
- The owner keeps {t('owner_income')} ({n['owner_income']['baseline_text']}). Payback: {t('payback')}; {n['payback']['hired_text']}; {n['payback']['together_text']};
  {n['payback']['small_text']}.
- First customers: a pump that belongs to a group and is run by one person for a share of the sales ({t('group_pump')}). Then owners whose pump waters only their own land.
- Not our customer: {t('extra_over_hourly')}. {n['extra_over_hourly']['how']}.
- A plain queue with the same mill leaves the owner {t('queue_owner')}; most of the difference to us is our fee.
- {t('break_even').capitalize()}. Without machines: {t('without_machines')}.
- With a hired operator: {t('hired_operator')}.
- We earn {t('platform_fee')}; calls, SIM and server cost about ₹{C.get('service_cost_rs_per_month')} of it, so a hundred pumps leave about ₹{(C.get('platform_fee_rs_per_month') - C.get('service_cost_rs_per_month')) * 100:,} a month for the team. Buyers of the kit: owners of subsidised pumps, FPOs, women's groups, state programmes.

## Next steps
- January and February 2027: phone calls to thirty farmers and five groups, quotes, one kit. March to May 2027: one pump, one watering season: measure flow against the
  drive's reading, count buyers, log every refused request. Without the kit the season starts with a phone, a meter and a notebook.
- Go where there is no farm power line yet: a neighbour with electric power sold at ₹80 to {C.get('electric_water_rs_per_hour_2021')} an hour in 2021.
- October 2027: ten pumps through an FPO, then state programmes. The ministry's rules ask states to offer controllers that also run a chaff cutter or a flour mill: {C.source('mnre_kusum_2024')}
- Before the first pump: vendor quote, changeover on a real drive, native-speaker check, NBPDCL's list of connections.

## Broader impact
- Environment: {t('diesel_per_ha')}; {t('diesel_if_half_is_new')}. {t('groundwater').capitalize()}. {t('whole_village').capitalize()}.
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
    if tuning := read("tuning.json"):
        page = ROOT / "docs" / "optimiser.md"
        page.write_text(fill(page.read_text(), "tuning table", tuning_table(tuning)))
    sub = ROOT / "submission"
    (sub / "deck").mkdir(parents=True, exist_ok=True)
    (sub / "form-notes.md").write_text(render_form_notes(canon, p, ev, fw))
    build_deck(canon, p, sub / "deck")
    print("wrote reports/numbers.json, README.md, docs/pilot.md, docs/optimiser.md, submission/form-notes.md, submission/deck/")


if __name__ == "__main__":
    main()
