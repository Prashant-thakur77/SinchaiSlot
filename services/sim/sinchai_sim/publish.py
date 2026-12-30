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


def cap(text: str) -> str:
    return text[:1].upper() + text[1:]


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
    out = [f"| Same pump, same mill, same cutter | {w['B+loads']} | {w['C+loads']} | {w['N']} | **{w['D']}** |", "|---|---|---|---|---|"]
    out += [f"| {r['label']}<br><sub>{r['note']}</sub> | {r['B+loads']['text']} | {r['C+loads']['text']} | {r['N']['text']} | **{r['D']['text']}** |"
            for r in canon["same_machines"]["rows"]]
    return "\n".join(out)


def payback_table(canon: dict) -> str:
    keep = lambda v: inr(round(v, -3))  # noqa: E731
    back = lambda y: "never" if y is None else f"{max(round(y * 12), 1)} months" if y < 1 else f"{y:.1f} years"  # noqa: E731
    rows = "\n".join(f"| {r['what']} | {keep(r['rs'])} | {keep(r['cash_rs'])} | {back(r['years'])} | {keep(r['after_loan_rs'])} |" for r in canon["numbers"]["payback"]["rows"])
    return "| What is bought | Price | Cash a year | Paid back in | Left a year while a loan for it is paid back |\n|---|---|---|---|---|\n" + rows


def choices_table(canon: dict) -> str:
    """The figures that decide the purchase, together: what a group keeps with each way of running the pump."""
    out = ["| | It buys | Price of water | Fields finished | The group keeps a year | The families save |", "|---|---|---|---|---|---|"]
    for r in canon["numbers"]["group_choices"]["rows"]:
        ours = r["key"].startswith("step_one")
        cells = [r["what"], inr(round(r["kit_rs"], -3)) if r["kit_rs"] else "nothing", r["price"], pct(r["finished"]) if r["finished"] else "not counted", r["group_text"],
                 inr(round(r["farmers_save_rs"], -3)) if r["farmers_save_rs"] else "not counted"]
        out.append("| " + " | ".join(f"**{c}**" if ours else c for c in cells) + " |")
    return "\n".join(out)


def _minutes_milled() -> int:
    """How long the mill ran on the replayed day, from its receipts."""
    clock = lambda s: int(s[11:13]) * 60 + int(s[14:16])  # noqa: E731
    return sum(clock(r["end"]) - clock(r["start"]) for r in read("story_replay.json")["receipts"] if r["kind"] == "mill")


def years(y: float | None) -> str:
    return "never" if y is None or y > 30 else f"{y:.1f} years"


def buyers_table(p: dict) -> str:
    """Step one is only as good as its buyers: what is left while a part of them has come."""
    keep = lambda v: inr(round(v, -3)) if abs(v) >= 500 else "nothing"  # noqa: E731
    out = ["| Step one, when so many buyers come | The owner keeps a year | Paid back in | With an operator, a quarter of the sales | Paid back in |", "|---|---|---|---|---|"]
    out += [f"| {r['buyers'][:1].upper() + r['buyers'][1:]} | {keep(r['owner_cash_rs'])} | {years(r['owner_years'])} | {keep(r['hired_cash_rs'])} | {years(r['hired_years'])} |" for r in p["money"]["slow_start"]]
    return "\n".join(out)


def size_table(p: dict) -> str:
    """Who gains how much from our rules: the small group and the seven real pumps, by the land they water."""
    keep = lambda v: inr(round(v, -3))  # noqa: E731
    out = ["| Land within reach, families that buy | By the hour | Plain queue | **SinchaiSlot** | Kept a year with step one | With both steps |", "|---|---|---|---|---|---|"]
    out += [f"| {x['ha']:g} ha, {x['families']} | {pct(x['finished']['B'])} | {pct(x['finished']['C+loads'])} | **{pct(x['finished']['D'])}** | {keep(x['step_one_cash_rs'])} | {keep(x['both_steps_cash_rs'])} |"
            for x in p["by_size"]]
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


# The rules the README shows first; the others are behind a click.
FIRST_RULES = ("With the link down", "When the board loses power", "Water, flour mill and chaff cutter", "Mill and cutter start only",
               "After the emergency stop", "A board that no longer hears", "The water meter decides", "Plans, resets and the time")


def tuning_table(t: dict) -> str:
    """How the promise was chosen (`make tuning`); the rule we kept is in bold."""
    out = [f"| {t['table'][0]['runs']} village-years of {' and '.join(map(str, t['years']))} | Fields finished | Half watered | No solar water | Promises kept |", "|---|---|---|---|---|"]
    for r in t["table"]:
        cells = [r["rule"], pct(r["full_service_share"], 1), pct(r["half_watered_share"], 1), pct(r["no_solar_share"], 1),
                 pct(r["promises_kept"], 1) if "promises_kept" in r else "none made"]
        kept = r["setting"] == {"sure": t["kept"]["sure"]}
        out.append("| " + " | ".join(f"**{c}**" if kept else c for c in cells) + " |")
    return "\n".join(out)


def speech(noise: dict) -> str:
    """How much is lost when the speech is misheard."""
    points = noise.get("points", [])
    if not points:
        return ""
    few, many = points[0], points[-1]
    wrong = max(x["wrong_booking_rate"] for x in points)
    return (f" With {pct(few['wer'])} of the words misheard on purpose {pct(few['case_success'])} went right, with {pct(many['wer'])} misheard {pct(many['case_success'])}, "
            f"and {'none' if wrong == 0 else pct(wrong, 1)} led to a wrong booking. No real speech service has been tried on these voices.")


def fill(text: str, name: str, body: str) -> str:
    """Put `body` between the two marks of that name in a page that is otherwise written by hand."""
    start, end = f"<!-- {name}: written by make publish -->", f"<!-- end of {name} -->"
    before, rest = text.split(start)
    return before + start + "\n" + body + "\n" + end + rest.split(end)[1]


def render_pages(canon: dict, p: dict, ev: dict, fw: dict) -> dict[str, str]:
    """The README, short enough to be read, and the two pages behind it."""
    n = canon["numbers"]
    t = lambda k: n[k]["text"]  # noqa: E731
    regs, faults = unverified()
    beside = n["group_pump"]["beside"]
    n_assumed = sum(c.kind == "assumption" for c in C.all_constants().values())
    top_limits, more = canon["limits"][:6], canon["limits"][6:]
    passed = [f"- {r['rule']}." for r in fw.get("results", []) if r["passed"]]
    shown = [r for start in FIRST_RULES for r in passed if r.startswith(f"- {start}")]
    rest = [r for r in passed if r not in shown]
    rules = "\n".join(shown) + f"\n\n<details><summary>The other {len(rest)} of the {len(passed)} rules it passed</summary>\n\n" + "\n".join(rest) + "\n\n</details>"
    agent, first = ev.get("agent", {}), ev["first_heldout_run"]
    sky, week = sky_test(), read("week_live.json")
    then, now = (ev.get("consent", {}).get(k, {}) for k in ("first_run", "now"))
    yes = lambda runs: sum(x["yes_understood"] for x in runs.values())  # noqa: E731
    asked = ""
    if now:
        asked = (f" Of {sum(x['real_yes'] for x in now.values())} real yeses it understood {yes(then)} on first contact and asked the others again; {yes(now)} since we widened the rules on "
                 "those same sentences.")
    if "questions" in n:
        asked += f" {t('questions')}. {n['questions']['how'].split('. ')[1]}. A question it does not know now goes to the operator."
    bad = json.loads((ROOT / "evals" / "agents" / "bad_day_first_runs.json").read_text())["bad_day_blind_3.json"]
    asked += (f" On a bad day, when the water was short or the crop is dead, it was right at the first try with {bad['right']} of {bad['sentences']} sentences by a writer who had seen no "
              f"rule, and booked {bad['booked'] or 'nothing'} by mistake.")
    told = json.loads((ROOT / "evals" / "agents" / "told_no_first_runs.json").read_text())
    last = told["told_no_blind_3.json"]
    asked += (f" After a no it was right at the first try with {last['right']} of {last['sentences']} such sentences, and in {sum(x['no_clear_yes'] for x in told.values())} answers without a "
              f"clear yes it asked {'nobody' if not sum(x['asked_without_a_yes'] for x in told.values()) else 'somebody'} else for a pump.")
    noise = ev.get("asr_robustness", {})
    same = {k: v["text"] for k, v in canon["same_machines"]["rows"][0].items() if isinstance(v, dict)}
    slow = {r["buyers"]: r for r in p["money"]["slow_start"]}
    return {
        "README.md": f"""# SinchaiSlot

**Ride-sharing for solar pumps. It says yes only when the sun can finish your field.**

A farmers' group in Samastipur, Bihar, had a solar pump. In a whole year it ran {C.get('group_pump_hours_employee')} hours. The pumps around it, the same size, ran {beside[0]} to {beside[-1]}. The sun was
the same. What was missing was somebody who earns when a field is watered ([field paper]({src('group_pump_hours_employee')}), p. 7) and, we think, somebody who knows whose field comes next.

With SinchaiSlot neighbours book water with a missed call. They hear yes only if the sun can finish the field, and no while there is still time to hire another pump. When a cloud
comes, everybody whose time moves gets a call. Every run leaves a receipt, and whoever runs the pump earns from every cubic metre. We begin with a small box beside the controller on the wall. Later a
Schneider Electric Altivar Solar drive can run the pump, a flour mill and a chaff cutter: water rides first, and the empty seats go to the mill.

| | |
|---|---|
| Live demo | {LIVE} |
| 90-second tour | {LIVE}/judge |
| Film | {FILM} (its figures come from an earlier test; the current ones, from a stricter test, are on the [proof page](https://sinchaislot.prashantthakur.dev/lab)) |
| Where we would start | Pusa block, Samastipur district, Bihar |
| Entry | Schneider Electric Yuva Yodha Energy Tech Hackathon 2026, Challenge 1: Sustainable Agriculture |

![One day at the pump, from the running app: the morning plan, a missed call, the new plan, the drive, the cloud, the receipt](docs/img/one-day.gif)

We did not pick a good day. This is the dry day of {' and '.join(map(str, p['setup']['years']))} that lost the most water to a cloud the forecast had missed.

## The problem
- {pct(C.get('bihar_farmers_buying_irrigation'))} of Bihar's farmers buy water from somebody else's pump ([survey of 2019]({src('bihar_farmers_buying_irrigation')})). From a hired diesel pump it cost ₹{C.get('diesel_water_rs_per_hour')} an hour in
  Chakhaji, Samastipur, in 2016 to 2018 ([field paper]({src('diesel_water_rs_per_hour')})). So two in three wheat growers in Bihar water only once or twice ([1,440 farmers]({src('diesel_water_rs_per_hour_2021')})).
- A missed watering costs more than the water: {t('watering_worth')} ([survey of 7,649 growers]({src('wheat_t_per_ha_for_one_more_watering')})).
- Solar pumps stand still. The small ones that Bihar gave out one to a farmer run {t('hours_today')} ([India Forum]({src('bihar_owner_pump_hours_low')})).
- Owners who sell water mostly sell it by the hour. The farmer pays the same under cloud, for less water, and an hour is no promise that the field will be finished.
- None of the sellers in the field paper knew what the pump earned them. Its authors ask for an app that records every watering (p. 13).

## What changes
{compare_table(canon)}

The middle of {n['sim_scale']['value']} simulated years for each way of running the pump, in villages built from the logs of seven real pumps, on the real weather of {' and '.join(map(str, p['setup']['years']))}.
Where the pump stood still before, {t('village_saves')}. Over a pump that already sells by the hour the gain in diesel is small, {n['diesel_net']['value']} L a year; a pump that waters only its owner's land saves its neighbours nothing.

**The three rules make the difference.** Finish the field that has started. Then water the one that dries out first. Say no at once when the sun is short. With the same mill and cutter for everybody,
a plain queue finishes {same['C+loads']} of fields, the three rules kept in a notebook {same['N']}, and SinchaiSlot {same['D']}.

**So the notebook is right, and SinchaiSlot is the person who keeps it:** who answers at five in the morning, in four languages, tells each farmer a time, calls again when the cloud comes, and counts the
water. {cap(t('fee_buys'))}. A group that has such a person gets [the board](docs/img/pump-board.png) and the rules from us for nothing.

[All results](docs/results.md): by field, by area and by water, for small and big groups, in good and poor years.

## How a day works
1. **Missed call.** The farmer rings and hangs up; it costs nothing. Saathi calls back in Hindi, Maithili, Bhojpuri or English, works out the
   water the crop needs (FAO-56) and offers a time and a price for the field, in kattha.
2. **A promise that can be kept, or a clear no.** A field gets a yes only if the sun can finish it before the crop needs the water, inside the
   groundwater cap. Everyone else hears no at once, with the reason and, when another pump can finish in time, its hours and its price. When a place becomes free we call.
   {cap(t('promises_kept'))}.
3. **The pump runs, the water is counted.** A meter on the pipe counts the cubic metres. The Altivar Solar drive's speed, or the power meter of step one,
   gives the same figure a second time, and stands in when the meter is silent. When a cloud comes the day is planned again, and every farmer whose time moves gets a call.
4. **Spare sun works.** The same drive switches to the flour mill, or to the chaff cutter when the sun is too weak for the mill, one motor at a time.
5. **A receipt for every run.** Water, energy, price and diesel saved, chained so that a changed receipt shows. Whoever says the field stayed dry is
   written down first, with what the meter counted, and the operator or the owner rings back.

![Who pays whom, what the server does, and what stands at the pump: step one beside the old controller, step two with the Altivar Solar drive](docs/architecture.png)

## Can you trust the numbers?
- **Real pumps first.** We gave the simulation the land, the buyers and the weather of seven real pumps. {cap(t('field_check'))}.
- **Other years.** The rules and the forecast were set on 2022 and 2023, and the comparison runs on 2024 and 2025.
- **A real weather station.** {cap(t('station'))}.
- **The yes.** {t('consent')}. After a no, {last['right']} of {last['sentences']} answers by a writer who had seen no rule were understood at the first try, and nobody was asked for a pump without a clear yes.
- **A week, live.** With farmers we made up, the app itself ran for seven days in a row, with evening calls, new mornings and one restart of the server: {week['kept']} of {week['due_in_the_week']} promises kept on the day the farmer was told.
- **The controller.** The real ESP32 firmware passes {len(passed)} rules in an emulator against the simulated drive: with the link down, after a power cut, after the emergency stop.
- **Our own assumptions.** We changed them one by one, and [show what is left](docs/results.md#can-you-trust-the-numbers) when each is wrong.

## What it does not do
{chr(10).join(f"- {x}" for x in top_limits)}

[{len(more)} more things we found out against ourselves](docs/results.md#what-we-found-out-against-ourselves).

## What it costs, and who earns
Nobody has to begin with the big kit.

| | What | Price | What it brings |
|---|---|---|---|
| Before any kit | A mechanical water meter that needs no power, a phone, a notebook and [the board](docs/img/pump-board.png) | about {inr(round(n['first_kit']['notebook'], -3))}, [meter, fittings, plumber](docs/schneider/first_kit.yaml) | The three rules, kept by hand |
| **Step one** | Our controller beside the one on the wall: it says when that one may run, counts the water and stops a dry pump. No new drive | {t('first_kit')}, [drawing, risks, test sheet and parts](docs/schneider/step-one.md) | Bookings by phone, a receipt for every run, a plan that follows the sky |
| **Step two** | The Altivar Solar drive in place of the old controller, with a flour mill and a chaff cutter | {t('step_two')}, [part by part](docs/schneider/design-pack.md) | The spare sun earns; one drive looks after three motors |

The farmer pays {t('price_solar')}. The owner keeps {t('without_machines')}, or {t('owner_income')} with both steps, and pays us {t('platform_fee')}.
With every buyer from the first day step one is paid back in {years(slow['every buyer']['owner_years'])}, with half of them in {years(slow['half of the buyers']['owner_years'])}.
[Every price, every way to run the pump, and what happens when buyers come slowly](docs/money.md).

## Water and carbon
Cheaper water can empty a well, so every pump has a limit: what the ground can give its fields, or what they drew the year before. In a critical block we do not start, and we begin with
[the stricter limit](docs/money.md#water-and-carbon). CO₂ counts only the diesel that was not burned: {t('co2_avoided')}.

## Why the Altivar Solar drive
| The drive | What SinchaiSlot does with it |
|---|---|
| Finds the best working point of the panels by itself | The pump gives water from early morning, without a battery |
| Reports speed and power over Modbus | A second water meter: both give the flow through the pump curve, which checks the meter on the pipe and stands in for it |
| Holds settings for several motors | One drive for the pump, the mill and the cutter, changed over at standstill through interlocked contactors |
| Reports fault codes | The operator app says what to check, from the drive's manual |
| Stops by itself when the controller goes silent | No pump runs away when the network or the board fails |

The voltages, currents, fuses, wiring and parts are worked out in the [design pack](docs/schneider/design-pack.md); each limit has its page in
Schneider's manual. With another maker's controller (step one) a relay in its remote-stop input and an energy meter take the drive's place: the pump is watched and counted, and there is no second motor.

## Run it
```bash
docker compose up --build    # web on :3000, API on :8000, a simulated drive on Modbus :5020
make test                    # Python tests, then the browser tests
make proof                   # the yearly comparison, about half an hour
make evals                   # conversations, the yes test, the optimiser
make firmware-evidence       # the controller rules on the emulated ESP32
make publish                 # README, deck and numbers from the files above
```
**The missed call with a real voice:** put a [Sarvam AI](https://www.sarvam.ai) key into `.env` as `SARVAM_API_KEY`, then `make voice-check` and `make call`. [How the call works, and on a phone](docs/voice-call.md).

**A real small pump that runs the booking:** two ESP32 boards on the table, `make bench-usb`; `make bench-replay` rehearses it without them. [How to build, load and show it](docs/bench.md).

The first start builds everything, then the API takes about a minute to fill the demo. No key or account is needed. If a port is taken: `WEB_PORT=3100 API_PORT=8100 docker compose up`. Without Docker: `uv sync -p 3.12`, `make api`, and in `apps/web`: `pnpm install && pnpm dev`. Two settings matter then: `DATABASE_URL` (a local SQLite file by default) and `API_INTERNAL_URL`, where the web looks for the API (`http://localhost:8000` by default). [.env.example](.env.example) explains the others.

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
[messages between the box and the server](docs/edge-protocol.md).

## Real, simulated, assumed
- **Real:** sun and weather (NASA POWER, 2016 to 2025), archived forecasts (ECMWF, GFS, ICON), today's forecast and the satellite's sunlight
  (Open-Meteo, refreshed every hour), Sentinel-2 images, the seven pumps' logs, prices with a source.
- **Simulated:** who asks for water on which day, the pump, the drive, the phone line.
- **Assumed:** {n_assumed} values we found no source for, each marked with its reason in `packages/schemas/sinchai_schemas/constants.yaml`.
- **To check before a field trial:** Altivar registers without a published address ({', '.join(regs)}; never read), fault codes without a
  confirmed number ({', '.join(faults) or 'none'}), whether the controllers on the walls in Bihar have an input for a remote stop, on which step one stands, a vendor quote for the kit, today's diesel and mill prices, and our Maithili and Bhojpuri
  sentences with a native speaker.
""",
        "docs/results.md": f"""# Results in full

The short version is in the [README](../README.md). `make publish` writes this page from `reports/`.

## The comparison
{compare_table(canon)}

**What it is worth, where the pump stood still before.** {cap(t('village_saves'))}, and whoever runs the pump keeps {t('without_machines')}, or {t('owner_income')} with the mill and the cutter. {cap(t('at_scale'))}. Nobody has found a thousand of them yet ("How many pumps is that?" below).

The middle of {n['sim_scale']['value']} simulated years for each way of running the pump. The villages are built from the logs of seven
real pumps in Samastipur, and run on the real weather of {' and '.join(map(str, p['setup']['years']))}. Diesel not burned: {t('diesel_avoided')},
{n['diesel_avoided']['range_text']}, which is {t('co2_avoided')}. We count only fields that buy water. Over today's sellers the gain is small: {t('diesel_net')}.

**Is it the planning, or only the mill?** We gave everybody the same mill and cutter, and we kept our own three rules in a notebook too:

{machines_table(canon)}

The helper, the operator and the upkeep cost the same in all columns. An hourly seller with a mill earns the most.

**The three rules make the difference, and not the software.** Finish the field that has started. Then water the one that dries out first. Say no at once when the sun is short.
The result: {t('planner_fields')}, more in {n['planner_fields']['better_in']}; and {t('half_watered')}. A notebook does this as well as we do and has no fee.
The yes or no by itself finishes no extra field, and it has a price: {t('without_yes')}. It is there because whoever hears no hears it
in time to hire another pump, and whoever hears yes can count on it: {t('promises_kept')}.

**What the fee buys is the person who keeps the rules.** {cap(t('fee_buys'))}. {n['fee_buys']['how']}. The phone answers at five in the morning, in four languages, tells each a time
({t('told_time')}), calls again when a cloud comes, counts the water and gives the mill what is left. If the server and the forecast are gone, the operator goes on from the list on the board. A group that has a
reliable person with a phone and a pencil does not need us, and we will give it [the board](img/pump-board.png) and the rules.

**What a finished field is worth.** One watering bought from us saves a family little: {t('family_saves')}, against {n['family_saves']['baseline_text']}. A watering that is missed costs far more: {t('watering_worth')}. Our rules save few of those, though: {t('wheat_worth')}.
And {t('extra_income')} ([field paper]({src('field_paper_extra_income_rs')}), p. 9). {n['extra_income']['how'].split('. ')[1]}.

**It depends on the size.** Fields finished in time, for the seven real pumps and for one with as little land as the women in Muzaffarpur water today:

{size_table(p)}

A small group is served as well by a plain queue, and water alone does not pay for its upkeep. {cap(t('size'))}. {cap(t('three_hp'))}: too small to share.
The minutes in which the pipe is carried cost everybody about the same: {t('moving')}.

**So this is who we would start with:** a 5 HP pump that belongs to a group and stands still for most of the year, with about {n['size']['value']:.0f} ha and 80 families in reach, no farm line nearby, and one person
who will run it for a share of the sales. Then owners whose pump waters only their own land. Not the seller next door: {t('extra_over_hourly')}.

**How many pumps is that?** Few, in Bihar, and we have not found ours yet. {cap(t('pumps_that_fit'))}. {n['pumps_that_fit']['how']}. The first weeks of the [pilot](pilot.md) are spent on the phone to find out.

**The {C.get('solar_didi_pumps')} women in Muzaffarpur** who [each run a 5 HP solar pump of their own]({src('solar_didi_pumps')}) are not customers for our box. They water about {C.get('solar_didi_ha_per_pump'):g} ha for {C.get('solar_didi_farmers_per_pump')} farmers each and
sell water well already. We would offer them the three rules and the board, and ask what we have not understood.

## Can you trust the numbers?
**We tested the simulation on real pumps first.** Seven sellers in one Samastipur village logged their hours in 2017-18.
We gave the simulation their land, their buyers and that year's sun and rain. One number was fitted, to the total only: the fields of these buyers need about
three times the water that the pumps sold, so {pct(p['field_check']['fitted']['share_of_irrigations_bought_here'])} of the waterings are asked for here, and the rest are skipped or bought elsewhere.

{pump_table(p)}

Correlation {n['field_check']['value']:.2f}, average error {pct(p['field_check']['predicted']['mean_error_per_pump'])}. A second figure was not used for the fit: {t('per_kattha')}. But {t('land_rule')}. So this
table shows that the simulation is not far off, and no more. The real test is the first season, and [what it should show](pilot.md) is written down already.

**A good year and a poor one.** Finished in time: {t('finished_by_year')}, against {n['finished_by_year']['by_the_hour_text']} by the hour. {n['finished_by_year']['how']}.

**The app runs the rule we tested.** The yes or no on the phone, the water for each field, the cloud rule and the price come from the code of the comparison, and a test fails when they differ. Each of
the three pumps in the app has {C.get('command_area_ha'):.0f} hectares, like the real ones, and {C.get('households_per_pump')} households, about half as many.

**We compared with what people do today,** not with nothing: the owner's land only, and water sold by the hour. The prices are the village's own from 2016 to 2018, when its pumps were logged:
₹{C.get('solar_water_rs_per_hour')} for an hour of solar water and ₹{C.get('diesel_water_rs_per_hour')} for an hour of diesel water, on the phone too. The kit is at the prices of 2026. Diesel water cost ₹{C.get('diesel_water_rs_per_hour_2021')} five years later, which only makes the solar pump look better.

**The rules were chosen on other years.** The planner and the forecast were set on 2022 and 2023, and the comparison runs on 2024 and 2025. We ran it again after every change to
the model; the changes are in [the decision notes](decisions). On 2024 and 2025 the solar forecast is {t('forecast_skill')}.

**We check it against the real sky, up to yesterday.** Three weather services say each evening what sun to expect; our model turns that into water.
On {sky['days']} of the {sky['of_days']} days from 1 January to 30 November 2026, none of them used for the fit, the sun gave at least our dim-day figure on {pct(sky['at_least_low'])}. The middle figure was off by
{sky['off_by_m3']:.0f} m³ a day; guessing "the same as yesterday" was off by {sky['yesterday_off_by_m3']:.0f} m³. The other {sky['of_days'] - sky['days']} days, most of them from {sky['gaps']}, are left out because
the satellite record has gaps there, so this says little about the first weeks of the monsoon. The home page shows today and the last 30 days, misses included (`make sky`).

**We changed the assumptions.** What the owner keeps when one of them is wrong. If farmers can wait longer, {t('waits')}.

{what_if_table(p)}

**We tested the yes.** {t('consent')}.{asked} On {agent.get('cases', 0)} full test conversations, typed, it got {pct(agent.get('case_success', 0), 1)} right with
{agent.get('wrong_bookings', 0)} wrong bookings. That is after fixes; the first run, on sentences we had never tuned for, got {pct(first['case_success'])} of the conversations and
{pct(first['booking_success'])} of the bookings right, also with none wrong (`reports/evals.json`).{speech(noise)}

**We let the village live for a week.** The yearly comparison runs the rules; this runs the app. Seven days in a row, 24 February to 1 March 2024, with the real sun and the forecast that was
known the evening before, and farmers we made up. In the evening the phone rings everybody whose water did not come, and in the morning it tells them the new hour. {cap(t('week'))}.
{'The one' if len(week['late']) == 1 else f"The {len(week['late'])}"} that came late fell on a cloudy day. {len(week['still_open'])} more were promised for a day after the week (`make week`, `reports/week_live.json`).

**We ran the controller.** The real ESP32 firmware runs in an emulator against the simulated drive (`make firmware-evidence`). The rules cover what the program does. They say nothing
about real contactors, noise on the RS-485 cable, the heat in the box or the mobile signal at a pump; that needs the bench and then a village.

{rules}

## What we found out against ourselves
{chr(10).join(f"- {x}" for x in canon["limits"])}
""",
        "docs/money.md": f"""# What it costs, who earns, and the water

The short version is in the [README](../README.md). `make publish` writes this page from `reports/` and the parts lists.

## What it costs, and who earns
Nobody has to begin with the big kit.

| | What | Price | What it brings |
|---|---|---|---|
| Before any kit | A mechanical water meter that needs no power, a phone, a notebook and [the board](img/pump-board.png) | about {inr(round(n['first_kit']['notebook'], -3))}, [meter, fittings, plumber](schneider/first_kit.yaml) | The three rules, kept by hand |
| **Step one** | Our controller beside the one on the wall: it says when that one may run, counts the water and stops a dry pump. No new drive | {t('first_kit')}, [drawing, risks, test sheet and parts](schneider/step-one.md) | Bookings by phone, a receipt for every run, a plan that follows the sky |
| **Step two** | The Altivar Solar drive in place of the old controller, with a flour mill and a chaff cutter | {t('step_two')}, [part by part](schneider/design-pack.md) | The spare sun earns; one drive looks after three motors |

**What a group can do with its pump.** An operator gets a quarter of the sales in every row but the first. The pipe is laid, and there is no mill.

{choices_table(canon)}

So money is no reason to buy our box. At the price the hourly seller gets, the three rules in a notebook take nothing from the group once the water meter is paid, and {pct(n['group_choices']['rows'][2]['finished'])} of fields are finished instead of {pct(n['group_choices']['rows'][1]['finished'])}. The box
costs a group about its fee, and does the asking, writing and calling. The lower price moves money from the group to the farmers, and the group decides on it. A contract is not
safe money either. {n['group_choices']['how']}.

{payback_table(canon)}

Every buyer comes from the first day in this table, and that will not happen. So this is step one again while the buyers are still coming:

{buyers_table(p)}

Of the kit, {t('schneider_parts')}.
The loan is our assumption: {pct(p['money']['loan']['rate'])} over {p['money']['loan']['years']} years, no subsidy. Buried pipe is {t('pipe')}. All these years are counted against a pump that earns nothing today.
**Against the notebook step one is never paid back:** it costs more and earns no more. It is for a group that has nobody to keep the notebook. **Step two does not pay for itself through the mill alone.** It is for a pump whose
controller has to be replaced, for a village where much grain comes, and for pumps not bought yet.

| | |
|---|---|
| Water | {t('price_solar')}; {t('price_cheaper')}, {n['price_cheaper']['range_text']} |
| The owner keeps | {t('without_machines')}; {t('owner_income')} with both steps; {n['owner_income']['baseline_text']} |
| If a group hires an operator | {t('hired_operator')} |
| Our fee | {t('platform_fee')}; calls, SIM and server cost us about ₹{C.get('service_cost_rs_per_month')} of it |

Farmers save {t('farmers_save')}. {cap(t('break_even'))}. {n['break_even']['how']}.

**A pump that still has its supplier's care.** Suppliers of subsidised pumps must maintain them for five years ([ministry rules, 5.4]({C.source('mnre_kusum_2024')})). We start with
older pumps, or with the supplier's and the agency's written consent. In step one the old controller stays in use; in step two it stays on the wall and can be connected again in an hour.
**A pump not bought yet** should be ordered with a controller that runs several machines, which adds about {inr(C.get('uspc_extra_cost_rs_5hp'))} to a 5 HP set; the same rules ask states to offer it, for a chaff
cutter or a flour mill. Our kit is for the pumps that stand there already, and it adds the water meter, the third motor and the booking.

## Water and carbon
Cheaper water can empty a well, so there is a limit. {cap(t('groundwater'))}. {n['groundwater']['how'].split('. ')[1]}.
The seven real pumps draw from the deep, confined aquifer, because the shallow one was too weak for three crops (field paper, p. 2 and 8). CGWB counts both together, so at the first pump the level in the well is measured every month.

The rule: in a safe block a pump may give its fields what the ground can give them, or what the same fields drew in the year before the pump joined, whichever is more. In a
semi-critical block it may give no more than that year. In a critical block we do not start. {cap(t('limit_days'))}.

**In a safe block this limit protects nothing yet**, because it leaves out what all the other wells draw. So we start with the stricter one: {t('strict_limit')}. {n['strict_limit']['how']}. Two of the blocks are critical and four
semi-critical ([CGWB, 2025]({src('samastipur_stressed_blocks')})). No field gets more water than its soil lacks.
{C.get('samastipur_arsenic_blocks')} blocks of the district have arsenic in the ground water ([public health department]({src('samastipur_arsenic_blocks')})), so the water is tested before the first season and nobody drinks at the outlet until then.

**What one pump cannot do.** {cap(t('whole_village'))}. A farmer we refuse can still hire a diesel pump. Bringing the total down takes other
crops and less waste, not a better pump.

CO₂ counts only the diesel that was not burned: {t('co2_avoided')}. It would be {t('diesel_if_half_is_new')}, and some of it will be: {n['diesel_if_half_is_new']['how'][0].lower() + n['diesel_if_half_is_new']['how'][1:]}.
""",
    }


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
| Owner or FPO income, payback of the ₹6 lakh unit, or 3.1 years for the kit | Two steps now. Step one is {t('first_kit')}; step two is {t('step_two')}. The owner keeps {t('owner_income')} with both. {t('payback')} |
| One kit for everything, paid back in 3 to 5 years | {n['payback']['full_text']}; {n['payback']['two_text']} |
| "The same pump runs 1,000 to 1,500 hours when its owner sells" | Not the same pump: small ones of 2 to 3 kW against 5 to 6 HP pumps with buried pipe |
| The cloud at 13:40 on 2 March 2024 | The replay is now 24 February 2024, the cloud comes at 11:30 |
| 154 m³ or half an acre for Ramesh | Six kattha of wheat, ₹284 for the whole field |
| Income from battery packs | None is counted |
| Platform share of revenue | {t('platform_fee')} |
| "Women's groups in Muzaffarpur" as first customers | They are {C.get('solar_didi_pumps')} women who each own a pump and sell water already. First customer: a farmers' group whose pump stands still |
| A water meter and a notebook for ₹19,000 | {n['payback']['notebook_text']} |
| ₹77 crore for Schneider | Drop it. Slide 14 says what comes in 2027, in 2028 and what step two needs to sell |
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
- Goes on after sundown: in the evening it rings whoever got no water, in the morning whoever has a new hour. With farmers we made up, {t('week')}.
- Rings a farmer whose big field does not fit and offers the part that does.
- Runs the pump through the Altivar Solar ATV320 register map and puts the drive's own count of the water beside the meter's on every receipt; switches one drive between pump, mill and cutter.
- Receipt for every run, chained; accounts in plain questions; groundwater cap for each block.
- Works through a network cut; controller rules shown on the real firmware:
{rules}

## Architecture diagram (upload)
- `docs/architecture.svg`; text in `docs/architecture.md`; electrical design in `docs/schneider/design-pack.md`.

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
- {cap(t('group_pump'))}: {src('group_pump_hours_employee')}
- Small subsidised pumps of 2 to 3 kW run {t('hours_today')}; bigger pumps with buried pipe run {C.get('shared_pump_hours_low'):,} to {C.get('shared_pump_hours_high'):,} when water is sold: {src('bihar_owner_pump_hours_low')}
- {pct(C.get('bihar_farmers_buying_irrigation'), 1)} of Bihar's farmers buy irrigation (2019 survey): {src('bihar_farmers_buying_irrigation')}
- Diesel water ₹{C.get('diesel_water_rs_per_hour')} an hour, solar ₹{C.get('solar_water_rs_per_hour')} an hour in Chakhaji: {src('diesel_water_rs_per_hour')}
- By the hour the farmer pays for clouds: {t('price_hourly_seller')}.
- Two of Samastipur's 20 blocks are critical, four semi-critical (CGWB 2025): {src('samastipur_stressed_blocks')}

## Results, and how measured
{table}
- Method: {t('sim_scale')}. {t('field_check').capitalize()}.
- Second check: {t('hours_check')}.
- {t('diesel_per_ha')}; {t('co2_avoided')}.
- Same mill and cutter for everybody: {"; ".join(f"{r['label'].lower()} {r['B+loads']['text']} by the hour, {r['C+loads']['text']} per m³ in a queue, {r['N']['text']} with our rules in a notebook, {r['D']['text']} with us" for r in canon['same_machines']['rows'])}.
- What is new is the answer: {t('without_yes')}. The order does the finishing: {t('notebook')}; ours {pct(n['finished']['value'])}. {t('planner_vs_queue').capitalize()}; {t('half_watered')}.
- Year by year: {t('finished_by_year')}; {n['finished_by_year']['how'][0].lower() + n['finished_by_year']['how'][1:]}.
- If farmers can wait longer, {t('waits')}.
- What a watering is worth: {t('watering_worth')}.
- {t('diesel_net')}.
- What it is worth: {t('village_saves')} ({n['village_saves']['baseline_text']}). {cap(t('wheat_worth'))}. {n['wheat_worth']['how']}.
- At scale: {t('at_scale')}. {n['at_scale']['how']}.
- What the fee buys: {t('fee_buys')}. {n['fee_buys']['how']}.
- A seller by the hour at any flow: {t('any_flow')}.
- Solar forecast: {t('forecast_skill')}.
- On the real sky of 2026, {sky['days']} of {sky['of_days']} days (the satellite record has gaps on the others, most of them from {sky['gaps']}): at least the dim-day water on {pct(sky['at_least_low'])}; the middle figure off by {sky['off_by_m3']:.0f} m³ a day, "same as
  yesterday" by {sky['yesterday_off_by_m3']:.0f} m³. The home page shows today and the last 30 days.
- Limits, in our own published words:
{limits}

## Key success metric
- Farmers' fields finished in time: {t('finished')}.
- Diesel: {t('diesel_per_ha')}; {t('diesel_net')}. {t('family_saves')}.

## Cost to build and to scale
- Build: software only, no hardware bought. [Exact rupees: from the team's bills.]
- Before any kit: {n['payback']['notebook_text']}.
- Step one: {t('first_kit')}, drawing, risks, test sheet and parts in `docs/schneider/step-one.md`. Step two: {t('step_two')}, part by part in `docs/schneider/design-pack.md`. Pipe {t('pipe')}.
- Kit of step two alone, with nothing reused: {t('kit')}. {n['kit']['how']}. Mill and cutter {t('machines')}.
- Running: ₹{C.get('om_fixed_rs_per_year'):,} a year and ₹{C.get('om_rs_per_hour')} an hour of pumping for upkeep; our fee {t('platform_fee')}.

## Business model
- Farmers pay {t('price_solar')}. The mill takes ₹{C.get('mill_rs_per_kg'):.0f} a kg, the cutter ₹{C.get('chaff_cutter_rs_per_hour')} an hour.
- The owner keeps {t('owner_income')} ({n['owner_income']['baseline_text']}). Payback: {t('payback')}; {n['payback']['full_text']}; {n['payback']['two_text']};
  {n['payback']['small_text']}. These include no loan; the README has a column with one.
- While the buyers are still coming, step one is paid back: {t('slow_start')}. Against the notebook never.
- First customers: a 5 HP pump that belongs to a group and stands still for most of the year, with one person who runs it for a share of the sales ({t('group_pump')}). Then owners whose pump waters only their own land. We have not found the first one yet.
- How many: {t('pumps_that_fit')}. {n['pumps_that_fit']['how']}.
- The {C.get('solar_didi_pumps')} women in Muzaffarpur each own their 5 HP pump and sell water already (about {C.get('solar_didi_ha_per_pump'):g} ha a pump): we offer them the rules and the board, not the box.
- Not our customer: {t('extra_over_hourly')}. {n['extra_over_hourly']['how']}.
- A plain queue with the same mill leaves the owner {t('queue_owner')}; most of the difference to us is our fee.
- {cap(t('break_even'))}. {n['break_even']['how']}. Without machines: {t('without_machines')}.
- What a group can do with its pump: {t('group_choices')}. {n['group_choices']['how']}.
- With a hired operator: {t('hired_operator')}.
- We earn {t('platform_fee')}; calls, SIM and server cost about ₹{C.get('service_cost_rs_per_month')} of it, so a hundred pumps leave about ₹{(C.get('platform_fee_rs_per_month') - C.get('service_cost_rs_per_month')) * 100:,} a month for the team. Buyers of the kit: farmers' groups and FPOs with a pump of their own, owners of subsidised pumps, state programmes.

## Next steps
- January and February 2027: phone calls to thirty farmers and five groups, one place, one water meter. March to May 2027: one pump, one season on the notebook and the three rules; our phone line and our box join when they have
  passed their tests there. Two marks that can be missed: 95% of the promises kept, and {C.get('pilot_came_back_share') * 100:.0f}% of the buyers coming back. The Altivar Solar kit runs on a bench meanwhile.
- Go where there is no farm power line yet: a neighbour with electric power sold at ₹80 to {C.get('electric_water_rs_per_hour_2021')} an hour in 2021.
- October 2027 to May 2028: twelve pumps through an FPO, each compared with itself, then state programmes. The ministry's rules ask states to offer controllers that also run a chaff cutter or a flour mill: {C.source('mnre_kusum_2024')}
- Before the first pump: vendor quote, changeover on a real drive, native-speaker check, NBPDCL's list of connections.

## Broader impact
- Environment: {t('diesel_per_ha')}; {t('diesel_if_half_is_new')}. {t('groundwater').capitalize()}. {t('whole_village').capitalize()}.
- Social: {t('family_saves')}. {cap(t('size'))}. Booking needs no smartphone, no reading and no money on the phone.
- Economy: farmers save {t('farmers_save')}; flour and fodder machines next to the pump.

## For each team member
- Register at https://careers.se.com/event-5999/talentcommunity/form?lang=en-US
"""


def main() -> None:
    from .deck import build_deck
    from .diagram import render as render_diagram
    from .numbers import write as write_numbers
    from .pilot_doc import render as render_pilot

    p, ev, fw = read("proof.json"), read("evals.json"), read("firmware.json")
    canon = write_numbers(p, ev)
    for name, text in render_pages(canon, p, ev, fw).items():
        (ROOT / name).write_text(text)
    (ROOT / "docs" / "architecture.svg").write_text(render_diagram())
    if pilot := read("pilot.json"):
        (ROOT / "docs" / "pilot.md").write_text(render_pilot(canon, p, pilot))
    if tuning := read("tuning.json"):
        page = ROOT / "docs" / "optimiser.md"
        page.write_text(fill(page.read_text(), "tuning table", tuning_table(tuning)))
    sub = ROOT / "submission"
    (sub / "deck").mkdir(parents=True, exist_ok=True)
    (sub / "form-notes.md").write_text(render_form_notes(canon, p, ev, fw))
    build_deck(canon, p, sub / "deck")
    print("wrote reports/numbers.json, README.md, docs/results.md, docs/money.md, docs/pilot.md, docs/optimiser.md, docs/architecture.svg, submission/form-notes.md, submission/deck/")


if __name__ == "__main__":
    main()
