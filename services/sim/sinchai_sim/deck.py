"""The slide deck for the form: submission/deck/deck.html, 1920x1080, in the app's own palette and fonts.

Every figure comes from reports/numbers.json, proof.json, design.json or constants.yaml. Product pictures are taken from the
running app by `node apps/web/scripts/deck-shots.mjs`; `node apps/web/scripts/deck-pdf.mjs` prints the deck to PDF."""

from __future__ import annotations

import json
from pathlib import Path

from sinchai_schemas import constants as C
from sinchai_schemas.money import inr

from .numbers import pct

ROOT = Path(__file__).resolve().parents[3]
IMG = "img"  # relative to submission/deck/deck.html

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Yatra+One&family=Mukta:wght@400;500;600;700&family=Noto+Sans+Devanagari:wght@400;600&display=swap');
:root{--bg:#fbf5e7;--card:#fffcf4;--sand:#f3e9d2;--line:#e3d6b9;--mist:#6a6149;--fog:#443d2b;--ink:#2b2a1b;
--sun:#eba63a;--sun-deep:#d98a1c;--sun-ink:#8f5200;--water:#68aebf;--water-ink:#1d6478;--leaf:#7fa65a;--leaf-ink:#3d6a2c;
--terra:#cf6a43;--se:#3dcd58;--se-ink:#17702c}
*{box-sizing:border-box;margin:0;padding:0}
a{color:inherit}
@page{size:1920px 1080px;margin:0}
body{background:#ddd;font-family:Mukta,system-ui,sans-serif;color:var(--ink)}
.s{width:1920px;height:1080px;padding:84px 110px 110px;background:var(--bg);position:relative;overflow:hidden;page-break-after:always;display:flex;flex-direction:column}
.s.sun{background:var(--sun)} .s.sand{background:var(--sand)}
.s::before{content:"";position:absolute;left:0;top:0;bottom:0;width:14px;background:var(--sun)}
.s.sun::before{background:var(--ink)}
h1{font-family:'Yatra One';font-weight:400;font-size:168px;line-height:.95;color:var(--ink);letter-spacing:-.01em}
h2{font-family:'Yatra One';font-weight:400;font-size:64px;line-height:1.08;max-width:1600px;color:var(--ink)}
h3{font-family:'Yatra One';font-weight:400;font-size:36px;line-height:1.1;color:var(--ink);margin-bottom:8px}
.kick{font-size:24px;font-weight:600;letter-spacing:.02em;color:var(--sun-ink);margin-bottom:22px}
.s.sun .kick{color:var(--ink);opacity:.75}
p,li{font-size:28px;line-height:1.42;color:var(--fog)}
.small{font-size:22px;line-height:1.4;color:var(--mist)}
.num{font-variant-numeric:tabular-nums}
.big{font-family:Mukta;font-weight:700;font-size:104px;line-height:1;color:var(--sun-ink);font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.big.w{color:var(--water-ink)} .big.l{color:var(--leaf-ink)} .big.t{color:var(--terra)} .big.se{color:var(--se-ink)}
.lab{font-size:23px;line-height:1.35;color:var(--mist);margin-top:10px}
.grid{display:grid;gap:40px}
.g2{grid-template-columns:1fr 1fr} .g3{grid-template-columns:repeat(3,1fr)} .g4{grid-template-columns:repeat(4,1fr)}
.card{background:var(--card);border:1.5px solid var(--line);border-radius:18px;padding:28px 30px}
.tag{display:inline-block;font-size:15px;font-weight:600;letter-spacing:.06em;border:1.5px solid currentColor;border-radius:99px;padding:0 11px;margin-left:8px;vertical-align:3px;color:var(--mist)}
.tag.sim{color:var(--water-ink)} .tag.pub{color:var(--leaf-ink)} .tag.per{color:var(--terra)}
table{border-collapse:collapse;width:100%;font-size:24px}
td,th{padding:13px 16px;border-bottom:1.5px solid var(--line);text-align:left;color:var(--fog);vertical-align:top;line-height:1.35}
th{color:var(--mist);font-weight:600;font-size:20px;letter-spacing:.03em}
td.d{color:var(--sun-ink);font-weight:700;white-space:nowrap}
.foot{position:absolute;bottom:34px;left:110px;right:110px;display:flex;justify-content:space-between;font-size:18px;color:var(--mist)}
.shot{display:block;width:100%;border-radius:14px;border:1.5px solid var(--line);box-shadow:0 18px 40px -22px rgba(80,60,20,.35);object-fit:cover;object-position:top left;background:var(--card)}
.deva{font-family:'Noto Sans Devanagari'}
.row{display:flex;gap:56px;align-items:stretch}
.bars{display:flex;flex-direction:column;gap:14px;margin-top:8px}
.bar{display:grid;grid-template-columns:360px 1fr 90px;align-items:center;gap:18px;font-size:25px;color:var(--fog)}
.bar em{display:block;background:var(--sand);border-radius:6px}
.bar i{display:block;height:44px;border-radius:6px;background:var(--line)}
.bar.pub i{background:repeating-linear-gradient(135deg,var(--line) 0 10px,transparent 10px 18px);border:1.5px solid var(--line)}
.bar.us i{background:var(--sun)} .bar b{font-weight:700;text-align:right;font-variant-numeric:tabular-nums}
.steps{counter-reset:s;list-style:none}
.steps li{counter-increment:s;position:relative;padding-left:58px;margin-bottom:14px;font-size:24px}
.steps li::before{content:counter(s);position:absolute;left:0;top:2px;width:40px;height:40px;border-radius:50%;background:var(--ink);color:var(--bg);font-weight:700;font-size:21px;display:flex;align-items:center;justify-content:center}
.honest{border-left:6px solid var(--terra);background:var(--card);padding:22px 28px;border-radius:0 14px 14px 0}
.pill{display:inline-block;background:var(--ink);color:var(--bg);border-radius:99px;padding:4px 18px;font-size:20px;font-weight:600;margin-right:10px}
.cmp{font-size:27px;margin-top:34px}
.cmp td,.cmp th{padding:15px 20px;vertical-align:middle}
.cmp th{font-size:24px;color:var(--fog)} .cmp td:first-child{width:640px;color:var(--ink);font-weight:600;line-height:1.2}
.cmp td small{display:block;font-weight:400;font-size:19px;color:var(--mist);margin-top:3px}
.cmp td.v{font-size:38px;font-weight:600;color:var(--mist);font-variant-numeric:tabular-nums;white-space:nowrap}
.new{font-size:28px} .new th{font-size:24px;color:var(--fog)} .new td{padding:26px 24px;line-height:1.32} .new td:first-child{width:400px;font-weight:600;color:var(--ink)}
.new .us{background:#f7dca2;color:var(--ink);width:620px} .new td.us{font-weight:600}
.cmp .us{background:#f7dca2;color:var(--ink)!important} .cmp td.v.us{font-weight:700}
.day{display:grid;grid-auto-flow:column;gap:8px;height:170px;margin-top:20px}
.day div{border-radius:12px;padding:16px 18px;font-size:24px;font-weight:600;color:var(--ink);display:flex;flex-direction:column;justify-content:flex-end;line-height:1.15}
.day .w{background:var(--water)} .day .w2{background:#92c6d2} .day .w3{background:#b7dbe3} .day .m{background:var(--sun)} .day .c{background:#c8d9a9} .day .n{background:var(--sand);color:var(--mist)}
.hours{display:flex;justify-content:space-between;font-size:21px;color:var(--mist);margin-top:10px}
.box{border:2px solid var(--line);background:var(--card);border-radius:18px;padding:24px 28px;display:flex;flex-direction:column}
.box h3{font-size:34px} .box p{font-size:26px;line-height:1.36}
.box.se{border-color:var(--se)} .arrow{align-self:center;font-size:44px;color:var(--mist)}
.wi{display:grid;grid-template-columns:560px 1fr 130px 210px;gap:24px 24px;align-items:center;font-size:26px;color:var(--fog);margin-top:44px}
.wi em{display:block;position:relative;height:34px;background:var(--sand);border-radius:6px} .wi i{position:absolute;left:0;top:0;bottom:0;border-radius:6px}
.wi u{position:absolute;top:-6px;bottom:-6px;width:3px;background:var(--ink)} .wi b{text-align:right;font-variant-numeric:tabular-nums}
.pumps{display:grid;grid-template-columns:repeat(7,1fr);gap:26px;height:420px}
.pumps div{display:flex;flex-direction:column} .pumps span{flex:1;display:flex;align-items:flex-end;gap:8px}
.pumps i{flex:1;border-radius:8px 8px 0 0;font-style:normal;font-size:19px;font-weight:600;text-align:center;padding-top:8px;color:var(--bg)}
.pumps b{border-top:2px solid var(--line);padding-top:8px;text-align:center;font-size:21px;color:var(--mist);font-weight:500}
"""


def _bars(p: dict) -> str:
    pumps = p["field_check"]["pumps"]
    top = max(max(x["logged_h"], x["simulated_h"]) for x in pumps)
    h = lambda v: f"height:{v / top * 100:.0f}%"  # noqa: E731
    return "".join(f'<div><span><i style="{h(x["logged_h"])};background:var(--leaf-ink)">{x["logged_h"]:.0f}</i>'
                   f'<i style="{h(x["simulated_h"])};background:var(--sun);color:var(--ink)">{x["simulated_h"]:.0f}</i></span><b>Pump {x["pump"]}</b></div>'
                   for x in pumps)


def _table(canon: dict) -> str:
    w = canon["ways"]
    rows = "".join(f'<tr><td>{r["label"]}<small>{r["note"]}</small></td><td class="v">{r["A"]["text"]}</td><td class="v">{r["B"]["text"]}</td>'
                   f'<td class="v us">{r["D"]["text"]}</td></tr>' for r in canon["compare"])
    return f'<table class="cmp"><tr><th></th><th>{w["A"]}</th><th>{w["B"]}</th><th class="us">{w["D"]}</th></tr>{rows}</table>'


def _doubts(p: dict, most: int = 9) -> str:
    base = p["headline"]["owner_cash_D"]
    rows = sorted(p["what_if"], key=lambda r: r["owner_cash_rs"])
    worst, best = rows[: most - 3], rows[-3:]
    top = max(r["owner_cash_rs"] for r in rows) * 1.02
    near = lambda v: inr(round(v / 1000) * 1000)  # noqa: E731
    out = ""
    for r in [*worst, *best]:
        c = "var(--terra)" if r["owner_cash_rs"] < base else "var(--leaf)"
        done = f'{r["full_service_share"] * 100:.0f}% of fields' if r.get("full_service_share") is not None else ""
        out += (f'<span><b style="color:var(--ink)">{r["group"]}:</b> {r["point"]}</span><em><i style="width:{max(r["owner_cash_rs"], 0) / top * 100:.0f}%;background:{c}"></i>'
                f'<u style="left:{base / top * 100:.1f}%"></u></em><b>{near(r["owner_cash_rs"])}</b><span class="small">{done}</span>')
    return f'<div class="wi">{out}</div>'


def _schneider(design: dict) -> tuple[float, str]:
    """Rupees of Schneider parts on one pump, at the listed prices, and what they are."""
    mine = [b for b in design["bom"] if b.get("make") == "Schneider Electric" and b["kind"] == "listed"]
    kinds = [b["part"].split()[:2] for b in mine]
    names = [" ".join(k).lower() if k[0] in ("Solar", "Auxiliary", "Mechanical", "Emergency") else k[0].lower() for k in kinds]
    return sum(b["rs"] * b["qty"] for b in mine), ", ".join(f"{b['qty']} {x if x.endswith('s') else x + 's'}" if b["qty"] > 1 else x for x, b in zip(names, mine, strict=True))


def lakh(rs: float) -> str:
    return f"₹{rs / 1e7:,.0f} crore" if rs >= 1e8 else f"₹{rs / 1e7:.1f} crore" if rs >= 1e7 else f"₹{rs / 1e5:.1f} lakh"


def build_deck(canon: dict, p: dict, out_dir: Path) -> Path:
    n = canon["numbers"]
    t = lambda k: n[k]["text"]  # noqa: E731
    cap = lambda s: s[:1].upper() + s[1:]  # noqa: E731
    design = json.loads((ROOT / "reports" / "design.json").read_text())
    pilot = json.loads((ROOT / "reports" / "pilot.json").read_text())
    sky = json.loads((ROOT / "services" / "data" / "snapshots" / "day_water_model.json").read_text())["test"]
    c = C.get
    slides: list[str] = []
    missing: list[str] = []
    out_dir.mkdir(parents=True, exist_ok=True)

    def img(name: str, style: str = "") -> str:
        if not (out_dir / IMG / name).exists():
            missing.append(name)
        return f'<img class="shot" src="{IMG}/{name}" style="{style}" alt="">'

    def s(body: str, cls: str = "", note: str = "") -> None:
        slides.append(f'<section class="s {cls}">{body}<div class="foot"><span>SinchaiSlot</span><span>{note}</span>'
                      f'<span>{len(slides) + 1}</span></div></section>')

    lo, hi = c("bihar_owner_pump_hours_low"), c("bihar_owner_pump_hours_high")
    s(f"""<div class="row" style="flex:1;align-items:center">
<div style="flex:0 0 800px"><h1 style="font-size:150px">SinchaiSlot</h1>
<h2 style="margin-top:36px;font-size:62px">Ride-sharing for solar pumps.</h2>
<p style="margin-top:26px;font-size:34px">Water rides first, for any farmer who books it by phone.<br>The empty seats go to the flour mill.</p>
<p class="small" style="margin-top:44px">Built on the Schneider Electric Altivar Solar drive<br>Sustainable Agriculture · Yuva Yodha 2026<br>sinchaislot.prashantthakur.dev</p></div>
<div style="flex:1">{img("home.png", "aspect-ratio:1.35")}</div></div>""")

    s(f"""<h2>A solar pump given to one farmer runs {lo} to {hi} hours a year. The farmer next door hires a diesel pump.</h2>
<p style="margin-top:30px;max-width:1500px;font-size:31px">Ramesh rents half an acre of wheat in Samastipur, Bihar. Fifty metres from his field a subsidised solar pump
stands still at noon, because its owner's own land is already watered.</p>
<div class="grid g3" style="margin-top:auto;margin-bottom:auto">
<div class="card"><div class="big t">₹{c('diesel_water_rs_per_hour'):.0f}</div><div class="lab" style="font-size:27px">an hour for a hired diesel pump in Chakhaji, Samastipur: about ₹{n['price_diesel']['value']:.0f} for each cubic metre</div></div>
<div class="card"><div class="big">{c('bihar_farmers_buying_irrigation') * 100:.0f}%</div><div class="lab" style="font-size:27px">of Bihar's farmers buy their irrigation water (2019 national survey)</div></div>
<div class="card"><div class="big w" style="font-size:78px;line-height:104px;white-space:nowrap">{c('shared_pump_hours_low'):,} to {c('shared_pump_hours_high'):,}</div><div class="lab" style="font-size:27px">hours a year is what the same pump runs once its owner sells water to neighbours</div></div></div>""",
      note="Published figures: field study of seven solar pumps in Chakhaji; The India Forum. Ramesh is a made-up farmer.")

    s("""<h2>Water first. Then the sun that is left turns the flour mill.</h2>
<p style="margin-top:28px;max-width:1450px;font-size:31px">Each morning the planner looks at the sun that is coming and promises water only to fields it can finish before their crop needs it.
Everyone else is told at once, while they can still hire a pump. When a cloud comes, it plans again and calls the farmers whose time moved.</p>
<div style="margin-top:auto;margin-bottom:auto"><h3>One pump, one day</h3>
<div class="day" style="grid-template-columns:.8fr 2.2fr 1.6fr 1.9fr 2.2fr 1.1fr .9fr"><div class="n">no sun</div><div class="w">Ramesh, wheat</div><div class="w2">Gita, potato</div><div class="w3">Suresh, maize</div><div class="m">Flour mill</div><div class="c">Chaff cutter</div><div class="n">no sun</div></div>
<div class="hours"><span>6 am</span><span>9 am</span><span>noon</span><span>3 pm</span><span>6 pm</span></div>
<p class="small" style="margin-top:26px">Half a watering still needs a diesel pump, so a field that is started is finished before the next one begins.</p></div>""",
      note="Drawing of the idea, not a measured day")

    def step(k: int, title: str, body: str, pic: str) -> str:
        return (f'<div style="display:flex;flex-direction:column;gap:18px">{img(pic, "aspect-ratio:.98")}<div><h3>{k}. {title}</h3>'
                f'<p style="font-size:25px">{body}</p></div></div>')
    s(f"""<h2>A missed call is all it takes.</h2>
<div class="grid g4" style="margin-top:auto;margin-bottom:auto;gap:32px">
{step(1, "Call", "The farmer gives a missed call. Saathi calls back in Maithili, Hindi or Bhojpuri and books only after a clear yes.", "phone.png")}
{step(2, "Plan", "Water to the field, sized to the crop. Spare sun to the mill and the cutter.", "plan.png")}
{step(3, "Run", "The Altivar Solar drive runs the motor and measures it. No signal? The paid plan runs anyway.", "drive.png")}
{step(4, "Receipt", "Water, energy, price and diesel saved. Change one later and the check names it.", "receipt.png")}
</div>""", note="Pictures from the running app; the village, the phone and the drive are simulated")

    def new(today: str, gap: str, ours: str) -> str:
        return f'<tr><td>{today}</td><td>{gap}</td><td class="us">{ours}</td></tr>'
    s(f"""<h2>What is new: somebody decides who gets the sun, and says so before the crop suffers.</h2>
<table class="new" style="margin-top:auto;margin-bottom:auto"><tr><th>How a pump is shared today</th><th>What the farmer or the owner still lacks</th><th class="us">SinchaiSlot</th></tr>
{new("Water sold by the hour", "The hour costs the same under cloud, and nobody says whether the field will be finished", "You pay for water, not hours. A yes only if the sun can finish the field")}
{new("First come, first served", "Some fields get half their water and need diesel for the rest", f"{pct(n['finished']['value'])} of fields finished, against {pct(p['policies']['C+loads']['full_service_share']['p50'])} for a queue with the same machines")}
{new("A solar drive that can also run a second motor", "Somebody has to stand there and decide when", "The plan starts the mill only when no field is waiting for that sun")}
{new("A meter with an app", "It records what was used. It needs a smartphone and a network", "A missed call is enough, the paid plan runs without a network, and a changed receipt shows")}
</table>""", note=f"Fields finished: simulated, {n['sim_scale']['value']} years for each way")

    s(f"""<h2 style="font-size:56px">The same pump, run three ways.</h2>{_table(canon)}""",
      note=f"Simulated: {t('sim_scale')}. Middle year shown.")

    s(f"""<h2>Before we claimed anything, the simulation had to match seven real pumps.</h2>
<div class="row" style="margin-top:auto;margin-bottom:auto;gap:70px;align-items:center"><div style="flex:0 0 1060px"><div class="pumps">{_bars(p)}</div>
<p class="small" style="margin-top:18px"><b style="color:var(--leaf-ink)">Green</b>: hours sold, from the sellers' logs, April 2017 to March 2018. <b style="color:var(--sun-ink)">Yellow</b>: our simulation of the same year.</p></div>
<div style="flex:1"><div class="big l" style="font-size:84px">{p['field_check']['predicted']['mean_error_per_pump'] * 100:.0f}%</div><p>average error per pump. One number was fitted, to the total only.</p>
<div class="big w" style="font-size:84px;margin-top:26px">{p['policies']['A']['pump_h']['p50']:.0f} h</div><p>a year for a pump that waters only its owner's land. Published for Bihar: {lo} to {hi}. Nothing was fitted to this.</p>
<div class="big" style="font-size:84px;margin-top:26px">{pct(sky['at_least_low'])}</div><p>of {sky['days']} real days in 2026 brought at least the water our forecast gives for a dim day.</p></div></div>""",
      note="Logs: published field study, Chakhaji, Samastipur · 2026: archived forecasts against sunlight seen by satellite")

    s(f"""<h2 style="font-size:56px">What if we are wrong? One doubt at a time.</h2>
<p style="margin-top:14px">The owner's cash in a year. The dark line is our case, about {n['owner_income']['text'].split('about ')[1].split(' a year')[0]}. On the right, how many fields are finished in time.</p>
{_doubts(p)}""", note="Simulated · reports/proof.json")

    s(f"""<div class="row" style="flex:1;gap:70px"><div style="flex:0 0 880px;display:flex;flex-direction:column"><h2 style="font-size:54px">One Altivar Solar drive, three machines, one at a time.</h2>
<ul style="list-style:none;margin-top:26px;display:flex;flex-direction:column;gap:12px">
<li><b style="color:var(--ink)">Runs them.</b> Pump, flour mill and chaff cutter each have their own settings in the drive and their own contactor. Two can never be on together.</li>
<li><b style="color:var(--ink)">Measures them.</b> Speed and power become cubic metres through the pump's own curve.</li>
<li><b style="color:var(--ink)">Says what is wrong.</b> Its fault codes start a guided repair in Hindi.</li></ul>
<div style="margin-top:auto">{img("single-line.png", "box-shadow:none;object-fit:contain")}</div>
<div class="honest" style="margin-top:auto;border-color:var(--se)"><p>With Altivar Solar an owner gets all of it. On another maker's controller, booking, payment, the water cap and receipts still work.</p></div></div>
<div style="flex:1;display:flex;flex-direction:column;gap:16px"><h3>Checked against Schneider's manuals</h3><table style="font-size:23px">{"".join(f'<tr><td>{x["name"]}</td><td class="d" style="color:var(--se-ink)">{x["value"]}</td></tr>' for x in design["checks"])}</table>
<p class="small">{cap(t('firmware')) + '.' if 'firmware' in n else ''} No physical drive has been run yet.</p></div></div>""", note="Limits and manual pages: docs/schneider/design-pack.md")

    s("""<h2 style="font-size:56px">The plan is made in the cloud. The water runs without it.</h2>
<div style="display:grid;grid-template-columns:1fr 60px 1.15fr 60px 1.15fr 60px 1fr;gap:14px;margin-top:auto;margin-bottom:auto;align-items:stretch">
<div class="box"><h3>Farmer</h3><p>Any phone: missed call, keypad, WhatsApp or the operator's app. Maithili, Hindi, Bhojpuri, English.</p></div><div class="arrow">→</div>
<div class="box"><h3>Planner</h3><p>Sun forecast, crop water need, promises, groundwater cap. Rules decide; the assistant only talks. Nothing is booked without a clear yes.</p></div><div class="arrow">→</div>
<div class="box"><h3>Controller at the pump</h3><p>Keeps the paid plan when the network fails, checks the unlock code, switches the machines, counts the water. If it stops, the drive stops the motor.</p></div><div class="arrow">→</div>
<div class="box se"><h3>Altivar Solar</h3><p>Runs the pump, the mill or the cutter from the panels and measures speed, power and faults over Modbus.</p></div></div>
<div class="box" style="background:var(--sand)"><h3>Receipts</h3><p>Every run comes back as a sealed receipt: for the farmer, the owner, a lender, or a programme that pays for diesel saved.</p></div>""")

    s(f"""<h2>Less diesel, and a limit on the water.</h2>
<div class="grid g3" style="margin-top:auto;margin-bottom:auto">
<div class="card"><div class="big l">{n['diesel_per_ha']['value']:.0f} L</div><div class="lab" style="font-size:27px">of diesel not burned per hectare a year, against {p['policies']['A']['diesel_l_avoided_per_ha']['p50']:.0f} L when the pump waters only its owner's land. {cap(t('co2_avoided'))}.</div></div>
<div class="card"><div class="big w">{n['groundwater']['value']:.0f} mm</div><div class="lab" style="font-size:27px">of groundwater drawn a year. The cap is {c('seasonal_budget_mm')} mm in a safe block and lower in a stressed one; bookings above it are refused.</div></div>
<div class="card"><div class="big">0</div><div class="lab" style="font-size:27px">litres more than the crop needs. The booking is sized to the field, and the meter stops the pump there.</div></div></div>
<p class="small">The cap is our calculation from the Central Ground Water Board's figures for the district. A village needs its own reading before a pilot.</p>""",
      note="Simulated")

    s(f"""<h2>The farmer pays less, the owner earns, and the kit pays for itself.</h2>
<div class="grid g4" style="margin-top:50px;gap:26px">
<div class="card"><div class="big w" style="font-size:78px">₹{n['price_solar']['value']:.2f}</div><div class="lab">per m³ for the farmer, {n['price_cheaper']['value'] * 100:.0f}% less than diesel. By the hour it works out at ₹{n['price_hourly_seller']['value']:.2f}.</div></div>
<div class="card"><div class="big l" style="font-size:78px">{t('owner_income').split('about ')[1].split(' a year')[0]}</div><div class="lab">a year for the owner after upkeep, a helper and our fee</div></div>
<div class="card"><div class="big" style="font-size:78px">{t('kit').split('about ')[1].split(' with')[0]}</div><div class="lab">for the kit on a pump that already stands there, with GST. Listed prices; no supplier quote yet.</div></div>
<div class="card"><div class="big" style="font-size:78px">{n['payback']['value']:.1f} years</div><div class="lab">to pay back the kit, for an owner who waters only their own land today</div></div></div>
<div class="honest" style="margin-top:auto;margin-bottom:auto"><h3 style="color:var(--terra)">Where it adds little</h3><p>An owner who already sells water by the hour keeps {n['owner_income']['baseline_text'].split(' when')[0]} today. The two are equal at ₹{n['break_even']['value']:.2f} per m³; the group sets the price.
Our fee is {t('platform_fee').split(',')[0]}, the same in a bad month.</p></div>""", note="Simulated, middle year")

    per_pump, parts = _schneider(design)
    installed = c("kusum_standalone_pumps")
    s(f"""<h2>What Schneider Electric gains</h2>
<div class="grid g3" style="margin-top:44px">
<div class="card"><div class="big se" style="font-size:84px">{inr(per_pump)}</div><div class="lab" style="font-size:25px">of Schneider parts on every pump at list price: {parts}</div></div>
<div class="card"><div class="big se" style="font-size:84px">{lakh(per_pump * installed / 100)}</div><div class="lab" style="font-size:25px">if one in a hundred of India's {installed / 1e5:.0f} lakh standalone solar pumps takes the kit</div></div>
<div class="card"><div class="big se" style="font-size:84px">Every day</div><div class="lab" style="font-size:25px">of use is measured by the drive, so faults show early and spares are sold on facts</div></div></div>
<div class="grid g2" style="margin-top:auto;margin-bottom:auto"><div class="honest"><h3>“Farm power lines are coming. Why solar?”</h3><p>Where cheap farm power has arrived, electric water beats ours and we would not start there. We start where there is no line.</p></div>
<div class="honest"><h3>“Why would a competitor's pump need you?”</h3><p>Installed pumps run on many makers' controllers. The booking and receipts bring the owner in; the mill and the cutter are the reason to change to an Altivar.</p></div></div>""",
      note="Listed dealer prices, no discount assumed · pumps installed: published March 2026")

    e = pilot["expected"]
    hours = f"{round(e['pump_h']['low'], -1):.0f} to {round(e['pump_h']['high'], -1):.0f}"
    s(f"""<div class="row" style="flex:1;gap:60px"><div style="flex:1;display:flex;flex-direction:column"><h2>From one pump to a block</h2>
<div class="grid g3" style="margin-top:46px;gap:24px">
<div class="box"><div class="kick">First 3 months</div><h3>One pump, one season of truth</h3><p>One owner in Samastipur, one Altivar Solar kit, a water meter beside it. We have already written down what March to May should show, such as {hours} pump hours. We publish what it does show.</p></div>
<div class="box"><div class="kick">By 12 months</div><h3>Ten pumps, a fair test</h3><p>Each pump changes between our plan and selling by the hour every fortnight. By our own simulation, ten pumps have a {pct(pilot['chance_when_each_pump_changes_sides']['10'])} chance of showing the difference; five against five only {pct(pilot['chance_to_see_the_difference']['10'])}.</p></div>
<div class="box"><div class="kick">Then</div><h3>A block, through people who are there</h3><p>Farmer producer companies and women's groups own the pumps; dealers fit the kit; receipts open the door to loans and subsidy claims.</p></div></div>
<div class="honest" style="margin-top:auto;margin-bottom:auto"><h3 style="color:var(--terra)">What could stop us, and what we do</h3><p>The owner does not want to share: the owner's own field always gets a yes. The mill has no grain: water alone still pays the upkeep.
The village water table is lower than the district figure: the cap is set again from a local reading.</p></div></div>
<figure style="flex:0 0 440px;margin:auto 0">{img("pump-board.png", "object-fit:contain;height:auto")}<p class="small" style="margin-top:14px">The board for the pump house, printed from the app</p></figure></div>""", note="The whole plan, with what would prove us wrong: docs/pilot.md")

    s("""<h2>Give us one pump, and we will show you a year of receipts.</h2>
<div class="grid g3" style="margin-top:46px">
<div class="card"><h3>One Altivar Solar kit</h3><p style="font-size:25px">Drive, contactors and supply for the first pump in Samastipur</p></div>
<div class="card"><h3>One engineer's review</h3><p style="font-size:25px">Of our design pack: voltages, protection, contactors, and the filter question</p></div>
<div class="card"><h3>One introduction</h3><p style="font-size:25px">To an operator who already runs shared solar pumps in Bihar</p></div></div>
<div class="grid g4" style="margin-top:auto;margin-bottom:auto;gap:26px">
<div class="card"><h3>Bhavya Aggarwal</h3><p class="small">Team lead</p></div><div class="card"><h3>Prashant Thakur</h3></div>
<div class="card"><h3>Harsh Bhushan Pathak</h3></div><div class="card"><h3>Dev Prashant</h3></div></div>
<p style="margin-top:30px;color:var(--ink);font-size:28px">Try it: <a href="https://sinchaislot.prashantthakur.dev/judge">sinchaislot.prashantthakur.dev/judge</a> · Film: <a href="https://youtu.be/C9O-axQyVFM">youtu.be/C9O-axQyVFM</a> · Code: <a href="https://github.com/Prashant-thakur77/SinchaiSlot">github.com/Prashant-thakur77/SinchaiSlot</a></p>""", cls="sun")

    assert len(slides) <= 15, len(slides)
    f = out_dir / "deck.html"
    f.write_text("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>SinchaiSlot deck</title>"
                 f"<style>{CSS}</style></head><body>{''.join(slides)}</body></html>")
    if missing:
        print("deck: pictures to capture (node apps/web/scripts/deck-shots.mjs):", ", ".join(missing))
    return f
