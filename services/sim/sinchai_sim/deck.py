"""15-slide deck (HTML, 1920x1080) for the Phase 2 form, in the app's own palette and fonts.

Every figure comes from reports/numbers.json (canonical entries), reports/proof.json or constants.yaml.
Product pictures are real screenshots of the running app (submission/screenshots, submission/deck/img);
`node apps/web/scripts/deck-pdf.mjs submission/deck/deck.html submission/deck/deck.pdf` prints it to PDF."""

from __future__ import annotations

import json
from pathlib import Path

from sinchai_schemas import constants as C

ROOT = Path(__file__).resolve().parents[3]
SHOTS = "../screenshots"  # relative to submission/deck/deck.html
IMG = "img"

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Yatra+One&family=Mukta:wght@400;500;600;700&family=Noto+Sans+Devanagari:wght@400;600&display=swap');
:root{--bg:#fbf5e7;--card:#fffcf4;--sand:#f3e9d2;--line:#e3d6b9;--mist:#6a6149;--fog:#443d2b;--ink:#2b2a1b;
--sun:#eba63a;--sun-deep:#d98a1c;--sun-ink:#8f5200;--water:#68aebf;--water-ink:#1d6478;--leaf:#7fa65a;--leaf-ink:#3d6a2c;
--terra:#cf6a43;--se:#3dcd58;--se-ink:#17702c}
*{box-sizing:border-box;margin:0;padding:0}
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
"""


# Close crops of the full-page screenshots for the "How one day works" slide (box in 1920x1080 page pixels).
CROPS = {
    "day-phone": ("03-farmer-phone-booking-desktop.png", (440, 250, 1100, 778)),
    "day-planner": ("05-day-planner-desktop.png", (430, 225, 1390, 993)),
    "day-drive": ("09-altivar-drive-desktop.png", (436, 198, 1060, 697)),
    "day-ledger": ("13-receipts-ledger-desktop.png", (420, 200, 1090, 736)),
}


def _crops(out_dir: Path) -> None:
    try:
        from PIL import Image
    except ImportError:
        return
    (out_dir / IMG).mkdir(exist_ok=True)
    for name, (src, box) in CROPS.items():
        f = (out_dir / SHOTS / src).resolve()
        if f.exists():
            Image.open(f).convert("RGB").crop(box).save(out_dir / IMG / f"{name}.png")


def _canon() -> dict:
    return json.loads((ROOT / "reports" / "numbers.json").read_text())["numbers"]


def _proof() -> dict:
    return json.loads((ROOT / "reports" / "proof.json").read_text())


def build_deck(v: dict, out_dir: Path) -> Path:
    N = _canon()
    P = _proof()
    t = lambda k: N[k]["text"]  # noqa: E731
    vs = lambda k: N[k]["text"].split(" vs ", 1)[1]  # noqa: E731
    pol = P["policies"]
    slides: list[str] = []
    missing: list[str] = []
    _crops(out_dir)

    def img(rel: str, cls: str = "shot", style: str = "") -> str:
        full = (out_dir / rel).resolve()
        if not full.exists():
            missing.append(rel)
        return f'<img class="{cls}" src="{rel}" style="{style}" alt="">'

    def s(body: str, cls: str = "", note: str = "") -> None:
        page = len(slides) + 1
        slides.append(f'<section class="s {cls}">{body}<div class="foot"><span>SinchaiSlot · Yuva Yodha 2026 · '
                      f'Sustainable Agriculture</span><span>{note}</span><span>{page:02d}</span></div></section>')

    # 1. Title
    s(f"""<div class="row" style="flex:1;align-items:center">
<div style="flex:0 0 820px"><div class="kick">Samastipur, Bihar · shared solar irrigation</div>
<h1>SinchaiSlot</h1>
<h2 style="margin-top:34px;font-size:58px">Ride-sharing for solar pumps.</h2>
<p style="margin-top:26px">Water rides first, for the farmers who book it. The empty seats go to the flour mill, the chaff
cutter and battery packs, inside the village's groundwater budget.</p>
<p class="small" style="margin-top:30px">Live demo: sinchaislot.prashantthakur.dev<br>Code: github.com/Prashant-thakur77/SinchaiSlot</p></div>
<div style="flex:1">{img(f"{SHOTS}/01-home-desktop.png", style="aspect-ratio:16/9;object-fit:cover")}</div></div>""")

    # 2. The person
    s(f"""<div class="kick">The person <span class="tag per">PERSONA</span></div>
<h2>Ramesh rents half an acre of wheat. Fifty metres away, a solar pump sits idle at noon while he pays a diesel seller.</h2>
<p style="margin-top:34px;max-width:1450px">Solar water is sold by the hour today, booked by phone, first come first served. Nobody plans the sun,
nothing is metered, and nobody keeps a budget for the groundwater the whole village shares.</p>
<div class="grid g3" style="margin-top:auto">
<div class="card"><div class="big t">₹{C.get('diesel_water_rs_per_hour'):.0f}</div><div class="lab">an hour for diesel water in Chakhaji, Samastipur: {t('price_diesel').split(' (')[0]} <span class="tag pub">PUBLISHED</span></div></div>
<div class="card"><div class="big">{C.get('bihar_farmers_buying_irrigation') * 100:.1f}%</div><div class="lab">of Bihar's farmers buy irrigation as a service <span class="tag pub">PUBLISHED</span></div></div>
<div class="card"><div class="big w">{C.get('bihar_avg_holding_ha')} ha</div><div class="lab">average land holding in Bihar <span class="tag pub">PUBLISHED</span></div></div></div>""",
      note="Sources: Chakhaji study, India Forum, IWMI")

    # 3. Three wasted resources
    s(f"""<div class="kick">The problem</div><h2>Three things go to waste: idle sunshine, diesel burned next door, and groundwater with no budget.</h2>
<div class="grid g3" style="margin-top:auto">
<div class="card"><div class="big">{C.get('ceew_solar_pump_utilisation') * 100:.0f}%</div><div class="lab">of the energy solar pumps can give is used (CEEW, 1,131 pumps) <span class="tag pub">PUBLISHED</span></div></div>
<div class="card"><div class="big t">{C.get('bihar_diesel_structures_share') * 100:.0f}%</div><div class="lab">of Bihar's groundwater structures run on diesel (IWMI) <span class="tag pub">PUBLISHED</span></div></div>
<div class="card"><div class="big w">{C.get('india_gw_extraction_stage') * 100:.1f}%</div><div class="lab">stage of groundwater extraction across India (CGWB 2025) <span class="tag pub">PUBLISHED</span></div></div></div>""",
      note="Sources: CEEW, IWMI, CGWB 2025")

    # 4. What exists
    s("""<div class="kick">What exists, and what is missing</div><h2>Sharing a solar pump already works. The planning, metering and access layer is missing.</h2>
<table style="margin-top:44px"><tr><th>Existing model (team's field research)</th><th>What it lacks</th></tr>
<tr><td>Hourly solar water sales in Samastipur (Chakhaji)</td><td>Phone-call bookings, first come first served, no metering, no water budget; the farmer pays for clouds</td></tr>
<tr><td>Pay-per-use solar irrigation at ₹3-4 per m³ with a mill</td><td>Fixed rules, no forecast, no farmer voice channel, the mill runs first come</td></tr>
<tr><td>Booking shared solar kits by the hour</td><td>No forecast, no second loads, no water budget, no verification</td></tr>
<tr><td>Women's self-help-group solar enterprises, 5 HP / 5 kWp, about 20 acres</td><td>No digital layer</td></tr>
<tr><td>Village solar with load diversion (one site)</td><td>Single site, rule based</td></tr></table>""")

    # 5. How a day works
    def step(n: int, title: str, body: str, pic: str) -> str:
        return (f'<div style="display:flex;flex-direction:column;gap:16px"><div><span class="pill">{n}</span>'
                f'<span style="font-family:Yatra One;font-size:30px">{title}</span></div>'
                f'{img(pic, style="aspect-ratio:1.25;object-fit:cover")}<p style="font-size:23px">{body}</p></div>')
    s(f"""<div class="kick">How one day works</div><h2>Book with a missed call. Plan the sun. Run and meter on the drive. Leave a receipt.</h2>
<div class="grid g4" style="margin-top:auto;gap:30px">
{step(1, "Missed call", "Free to the farmer. Saathi calls back in Maithili, Hindi or Bhojpuri, sizes the water to the crop and books only on a clear yes.", f"{IMG}/day-phone.png")}
{step(2, "Day plan", "Water first; spare sun goes to the flour mill, the chaff cutter and battery packs. Re-plans when a cloud comes.", f"{IMG}/day-planner.png")}
{step(3, "Altivar Solar", "The drive runs the motor and meters it: speed and power become cubic metres through the pump curve.", f"{IMG}/day-drive.png")}
{step(4, "Receipt", "Every slot leaves a hash-chained receipt: litres, kWh, diesel and CO₂ avoided. Change one and the chain breaks.", f"{IMG}/day-ledger.png")}
</div>""", note="Real screenshots of the running app")

    # 6. Hero mechanism
    s(f"""<div class="kick">The planner, on a real held-out day ({v['demo_day']})</div>
<h2>Forecast the sun. Fill it with water first. Route what is left. Never cross the water budget.</h2>
<div class="row" style="margin-top:auto;align-items:flex-end">
<div style="flex:0 0 1040px">{img("../../reports/figures/demo_day.png", style="height:470px;object-fit:contain;background:#fff;padding:10px")}</div>
<div style="flex:1"><p>At 13:40 the real sun fell below even the low (P10) forecast. The planner re-planned the afternoon,
froze the slot that was running, and Saathi called every farmer it moved, in their language.</p>
<p class="small" style="margin-top:22px">Over a year: {t('replans')}. Forecast: {t('forecast_skill')}.
Water need from FAO-56; optimiser: stochastic MILP (HiGHS).</p></div></div>""", note="REAL sun and forecasts · SIMULATED village")

    # 7. Farmer channel
    s(f"""<div class="row" style="flex:1">
<div style="flex:0 0 470px">{img(f"{SHOTS}/03-farmer-phone-booking-mobile.png", style="height:860px;object-fit:cover;object-position:top")}</div>
<div style="flex:1;display:flex;flex-direction:column"><div class="kick">The farmer's side</div>
<h2>A free missed call. A callback in Maithili. Nothing booked until he says yes.</h2>
<p class="deva" style="font-size:40px;margin-top:30px;color:var(--ink)">“हँ, बुक करू”</p>
<p style="margin-top:14px">Saathi quotes per cubic metre, reads the booking back, and books only on a clear yes, by keypad or voice.
A Saur Mitra can book for a farmer from the operator app, and collect cash offline.</p>
<div class="grid g2" style="margin-top:auto">
<div class="card"><div class="big l" style="font-size:88px">{v.get('ev_wrong', '–')}</div><div class="lab">wrong bookings on {v.get('ev_cases', '–')} held-out conversations</div></div>
<div class="card"><div class="big" style="font-size:88px">{N['nlu_latency']['value']:.0f} ms</div><div class="lab">median reply time, offline, on {N['nlu_latency']['text'].split(' on ')[1].split(' (')[0]}: word rules first, on purpose, so it works on a weak 2G line</div></div></div></div></div>""",
      note="Simulated phone; real agent and tools")

    # 8. Schneider inside
    s(f"""<div class="kick" style="color:var(--se-ink)">Schneider Electric inside</div><h2>Take out the Altivar Solar ATV320 and nothing works.</h2>
<div class="row" style="margin-top:auto">
<div class="grid g2" style="flex:0 0 930px;gap:26px">
<div class="card"><h3>Hands</h3><p style="font-size:22px">Start, stop and speed: control word CMD 8501, frequency reference LFR 8502.</p></div>
<div class="card"><h3>Meter</h3><p style="font-size:22px">Output frequency RFR 3202 and power OPR 3211 give cubic metres through the pump curve. No extra flow meter.</p></div>
<div class="card"><h3>Fault codes</h3><p style="font-size:22px">LFT 7121 feeds the Saur Mitra Copilot, which walks her through the fix from the drive's manual.</p></div>
<div class="card"><h3>Three motors</h3><p style="font-size:22px">Multimotor mode (CHM) and output contactor control: one drive runs the pump, the mill and the cutter.</p></div></div>
<div style="flex:1">{img(f"{SHOTS}/09-altivar-drive-desktop.png", style="height:560px")}</div></div>
<p class="small" style="margin-top:18px">Every register is taken from the Altivar manuals and listed with its source in docs/schneider/register_map.yaml.</p>""",
      note="Drive SIMULATED over the verified register map")

    # 9. One drive, three motors
    s(f"""<div class="kick" style="color:var(--se-ink)">One drive, three motors</div>
<h2 style="font-size:56px">The pump, the flour mill and the chaff cutter share one drive. Batteries charge on the DC side.</h2>
<div class="row" style="margin-top:auto;gap:44px">
<div style="flex:0 0 1060px">{img(f"{IMG}/single-line.png", style="object-fit:contain;background:#fff;height:540px;padding:8px")}</div>
<div style="flex:1"><ol class="steps">
<li>Ramp stop; wait for 0 Hz (RFR)</li><li>Open the present contactor; check it opened</li>
<li>Select the next motor's settings (control word bits 12/13); the drive confirms on CNFS</li>
<li>Check all three contactors read open</li><li>Close the next one; check it closed</li><li>Restart on that motor's ramp</li></ol>
<p class="small">Interlocked: two motors can never be on the drive at once. Battery packs charge from the PV bus through their own DC charger, never from the drive output.</p></div></div>""",
      note="Tested state machine on the SIMULATED drive")

    # 10. Architecture
    s(f"""<div class="kick">Architecture</div>
<div style="flex:1;display:flex;align-items:center;justify-content:center">{img("../../docs/architecture.png", cls="", style="max-height:860px;max-width:100%;border-radius:14px")}</div>""")

    # 11. Proof
    bars = [("A", "Owner waters only own land"), ("B", "Water sold by the hour"), ("C", "Per-m³ operator, water only"),
            ("C+loads", "Same loads, run greedily"), ("D", "SinchaiSlot")]
    ceew = N['ceew_baseline']['value']
    bar_html = (f'<div class="bar pub"><span>Published, 1,131 pumps <span class="tag pub">CEEW</span></span><em><i style="width:{ceew * 100:.1f}%"></i></em><b>{ceew * 100:.0f}%</b></div>')
    bar_html += "".join(
        f'<div class="bar{" us" if k == "D" else ""}"><span>{label}</span><em><i style="width:{pol[k]["solar_share_used"]["p50"] * 100:.1f}%"></i></em>'
        f'<b>{pol[k]["solar_share_used"]["p50"] * 100:.0f}%</b></div>' for k, label in bars)
    s(f"""<div class="kick">Proof · {t('sim_scale')}</div>
<h2>{N['solar_used']['value'] * 100:.0f}% of the sun put to work, against {N['solar_used']['baseline'] * 100:.0f}% when water is sold by the hour.</h2>
<div class="row" style="margin-top:56px;gap:60px;flex:1">
<div style="flex:0 0 1000px;display:flex;flex-direction:column"><p class="small" style="margin-bottom:14px">Share of the energy the panels can give that is put to useful work (median of the simulated years)</p><div class="bars">{bar_html}</div>
<p style="margin-top:auto;font-size:25px">{t('utilisation')}. The gain comes from running the flour mill, chaff cutter and battery packs on spare sun; the planner then decides who gets it.</p></div>
<div class="grid" style="flex:1;gap:24px">
<div class="card"><div class="big" style="font-size:80px">₹{N['price_solar']['value']:.2f}<span style="font-size:36px">/m³</span></div><div class="lab">farmer price for solar water ({t('price_solar').split('(')[1].rstrip(')')}), against diesel water at {t('price_diesel')}: {t('price_cheaper')}</div></div>
<div class="card"><div class="big l" style="font-size:80px">{N['diesel_avoided']['value']:,.0f} L</div><div class="lab">diesel avoided per pump a year ({t('diesel_avoided').split('(')[1].rstrip(')')}); {t('diesel_per_ha')}</div></div></div></div>""",
      note="SIMULATED village on REAL weather · reports/proof.json")

    # 12. Fairness, water, honesty
    s(f"""<div class="kick">Fairness, water, and where it adds little</div><h2>Fairer access, and the groundwater cap held in every run.</h2>
<div class="grid g4" style="margin-top:40px;gap:26px">
<div class="card"><div class="big" style="font-size:80px">{N['fairness']['value']:.2f}</div><div class="lab">Gini of access, lower is fairer; against {vs('fairness')}</div></div>
<div class="card"><div class="big w" style="font-size:80px">{N['cap_held']['value'] * 100:.0f}%</div><div class="lab">of simulated years inside the groundwater cap; against {vs('cap_held')}</div></div>
<div class="card"><div class="big l" style="font-size:80px">{N['tenant_need']['value'] * 100:.0f}%</div><div class="lab">of tenants' water need met by solar; against {vs('tenant_need')}</div></div>
<div class="card"><div class="big w" style="font-size:80px">{N['cap']['value']:,.0f}</div><div class="lab">m³ a year: the cluster's groundwater cap ({t('cap').split('(')[1].rstrip(')')}), an assumed depth to confirm against the CGWB block report</div></div></div>
<div class="honest" style="margin-top:auto"><h3 style="color:var(--terra)">Where it adds little (published with the results)</h3>
<ul style="margin-top:8px;padding-left:28px">
<li style="font-size:23px">Against the same mill, cutter and batteries run greedily, the planner uses {N['planner_vs_greedy']['value'] * 100:+.1f}% solar energy: it does not add sun, it decides who gets it.</li>
<li style="font-size:23px">By season: {v['neg_mon']} against greedy loads in monsoon weeks, {v['neg_dry']} in the rest of the year.</li>
<li style="font-size:23px">The cap holds back {P['negative_results']['budget_tradeoff']['solar_m3_lost_to_budget_p50']:,.0f} m³ of solar water a year; that water goes to diesel sellers on the same aquifer unless they share the budget.</li>
<li style="font-size:23px">Water per acre: {t('water_per_acre')}, so no large water saving is claimed. The solar forecast adds {v.get('gain_fc', '–')} over planning on yesterday's sun.</li></ul></div>""",
      note="SIMULATED · negative results published in reports/proof.json")

    # 13. Business model
    sp = N["split"]["value"]
    s(f"""<div class="kick">Business model</div><h2>The pump earns from water and from its spare sun. The farmer pays less than diesel.</h2>
<div class="row" style="margin-top:auto;gap:56px">
<div style="flex:0 0 980px"><table><tr><th>Revenue line</th><th>Who pays</th><th>Simulated, per pump-year</th></tr>
<tr><td>Water per m³</td><td>Farmers</td><td class="d">₹{N['price_solar']['value']:.2f}/m³</td></tr>
<tr><td>Flour mill, chaff cutter, battery packs</td><td>Mill and battery users</td><td class="d">{v['rev_mill_D']} mill · {v['rev_batt_D']} packs</td></tr>
<tr><td>Platform share</td><td>From pump revenue</td><td class="d">{v['platform_D']}</td></tr>
<tr><td>Verified receipts, Pump Passport</td><td>CSR, lenders, programmes</td><td class="d">to be priced</td></tr></table>
<p class="small" style="margin-top:18px">Split of pump revenue: operator (Saur Mitra) {sp['operator'] * 100:.0f}%, platform {sp['platform'] * 100:.0f}%, owner or FPO {sp['owner'] * 100:.0f}% before upkeep. Total {v['rev_D']} a year.</p></div>
<div class="grid" style="flex:1;gap:22px">
<div class="card"><div class="big" style="font-size:72px">₹{N['owner_income']['value']:,.0f}</div><div class="lab">owner or FPO income a year, with a paid operator</div></div>
<div class="card"><div class="big l" style="font-size:72px">₹{N['operator_income']['value']:,.0f}</div><div class="lab">a month for the Saur Mitra</div></div>
<div class="card"><div class="big w" style="font-size:72px">{N['payback']['value']:.1f} years</div><div class="lab">payback on a ₹{C.get('unit_capex_rs'):,} shared 5 HP / 5 kWp unit</div></div></div></div>""",
      note="Prices are assumptions, swept in the sensitivity analysis")

    # 14. Rollout and retrofit
    from sinchai_devices.edge_kit import CAPABILITIES

    keep = ("Start and stop", "Slow the pump", "Water metering", "Dry-run", "Fault codes", "Flour mill", "Battery packs")
    retro = "".join(f"<tr><td style='color:var(--ink)'>{w}</td><td>{a}</td><td style='color:var(--{'mist' if k.startswith(('No', 'Only')) else 'fog'})'>{k}</td></tr>"
                    for w, a, k in CAPABILITIES if w.startswith(keep))
    s(f"""<div class="kick">Rollout</div><h2>Start on pumps that already exist, with the drive or with the Edge kit.</h2>
<div class="row" style="margin-top:auto;gap:48px">
<div style="flex:0 0 1060px"><table style="font-size:19px"><tr><th>What it does</th><th style="color:var(--se-ink)">Altivar Solar (native)</th><th>Edge kit (any controller)</th></tr>{retro}</table></div>
<div style="flex:1"><ol class="steps">
<li style="font-size:22px">Pilot on ten shared pumps in Samastipur: Altivar Solar drive plus the Edge where a drive can go in, the Edge kit where another controller stays.</li>
<li style="font-size:22px">Run pumps as clusters: a full or faulted pump hands a booking to its neighbour.</li>
<li style="font-size:22px">Offer receipts to the district as diesel-subsidy claims (Anudan Meter).</li>
<li style="font-size:22px">Scale through operators, FPOs and the {C.get('kusum_standalone_pumps'):,}+ standalone PM-KUSUM pumps <span class="tag pub">PUBLISHED</span></li></ol></div></div>""",
      note="The 'Will it pay here?' calculator covers 14 districts")

    # 15. Team and ask
    s("""<div class="kick">Team and ask</div><h2>Help us put SinchaiSlot on ten real pumps in Samastipur.</h2>
<p style="margin-top:34px;max-width:1500px">Ask: Altivar Solar drives for a ten-pump pilot, access to an operator's field data,
and a Schneider mentor for the EcoStruxure integration.</p>
<div class="grid g4" style="margin-top:auto;gap:26px">
<div class="card"><h3>Bhavya Aggarwal</h3><p class="small">Team lead</p></div>
<div class="card"><h3>Prashant Thakur</h3></div>
<div class="card"><h3>Harsh Bhushan Pathak</h3></div>
<div class="card"><h3>Dev Prashant</h3></div></div>
<p class="small" style="margin-top:26px">Live demo: sinchaislot.prashantthakur.dev · Code: github.com/Prashant-thakur77/SinchaiSlot</p>""", cls="sun")

    assert len(slides) <= 15, len(slides)
    html = ("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>SinchaiSlot deck</title>"
            f"<style>{CSS}</style></head><body>{''.join(slides)}</body></html>")
    p = out_dir / "deck.html"
    p.write_text(html)
    if missing:
        print("deck: missing pictures (run the screenshot capture first):", ", ".join(missing))
    return p
