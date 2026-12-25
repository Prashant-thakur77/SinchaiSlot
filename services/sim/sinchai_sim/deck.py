"""The slide deck for the form: submission/deck/deck.html, 1920x1080, in the app's own palette and fonts.

Every figure comes from reports/numbers.json, proof.json, design.json or constants.yaml. Product pictures are taken from the
running app by `node apps/web/scripts/deck-shots.mjs`; `node apps/web/scripts/deck-pdf.mjs` prints the deck to PDF."""

from __future__ import annotations

import json
from pathlib import Path

from sinchai_schemas import constants as C
from sinchai_schemas.money import inr

from .numbers import near, pct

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
h2{font-family:'Yatra One';font-weight:400;font-size:64px;line-height:1.08;max-width:1700px;color:var(--ink)}
h3{font-family:'Yatra One';font-weight:400;font-size:36px;line-height:1.1;color:var(--ink);margin-bottom:8px}
.kick{font-size:24px;font-weight:600;letter-spacing:.02em;color:var(--sun-ink);margin-bottom:22px}
.s.sun .kick{color:var(--ink);opacity:.75}
p,li{font-size:36px;line-height:1.36;color:var(--fog)} p b,li b{color:var(--ink)}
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
.foot{position:absolute;bottom:34px;left:110px;right:110px;display:flex;justify-content:space-between;gap:40px;font-size:21px;color:var(--mist)}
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
.day .w{background:var(--water)} .day .w2{background:#92c6d2} .day .w3{background:#b7dbe3} .day .m{background:var(--sun)} .day .c{background:#bd8853} .day .n{background:var(--sand);color:var(--mist)}
.hours{display:flex;justify-content:space-between;font-size:21px;color:var(--mist);margin-top:10px}
.box{border:2px solid var(--line);background:var(--card);border-radius:18px;padding:24px 28px;display:flex;flex-direction:column}
.box h3{font-size:34px} .box p{font-size:26px;line-height:1.36}
.box.se{border-color:var(--se)} .arrow{align-self:center;font-size:44px;color:var(--mist)}
.wi{display:grid;grid-template-columns:760px 1fr 170px 300px;gap:36px 28px;align-items:center;font-size:36px;color:var(--fog);margin-top:auto;margin-bottom:auto}
.wi em{display:block;position:relative;height:42px;background:var(--sand);border-radius:6px} .wi i{position:absolute;left:0;top:0;bottom:0;border-radius:6px}
.wi u{position:absolute;top:-6px;bottom:-6px;width:3px;background:var(--ink)} .wi b{text-align:right;font-variant-numeric:tabular-nums}
.pumps{display:grid;grid-template-columns:repeat(7,1fr);gap:26px;height:420px}
.pumps div{display:flex;flex-direction:column} .pumps span{flex:1;display:flex;align-items:flex-end;gap:8px}
.pumps i{flex:1;border-radius:8px 8px 0 0;font-style:normal;font-size:19px;font-weight:600;text-align:center;padding-top:8px;color:var(--bg)}
.pumps b{border-top:2px solid var(--line);padding-top:8px;text-align:center;font-size:21px;color:var(--mist);font-weight:500}
.s.full .foot{display:none} .s>*{position:relative;z-index:1} .s>.foot{position:absolute}
.s.sun .foot{color:var(--ink)}
.art{position:absolute!important;z-index:0!important;pointer-events:none}
.facts{display:flex;flex-direction:column;margin-top:auto;margin-bottom:auto}
.fact{display:grid;grid-template-columns:620px 1fr;gap:48px;align-items:center;padding:30px 0;border-top:2px solid var(--line)}
.fact:first-child{border-top:0} .fact p{font-size:36px;line-height:1.32}
.gan{display:flex;flex-direction:column;gap:42px;margin-top:auto;margin-bottom:auto}
.g{display:grid;grid-template-columns:1fr 720px;gap:44px;align-items:center}
.g>p{font-size:36px;line-height:1.28;color:var(--fog)} .g>p b{color:var(--ink)}
.track{position:relative;height:120px;background:var(--sand);border-radius:10px}
.track i{position:absolute;top:0;bottom:0;border-radius:10px;border:3px solid var(--bg);font-style:normal;font-size:30px;font-weight:600;color:var(--ink);display:flex;align-items:center;padding-left:16px;white-space:nowrap;overflow:hidden}
.track .k{background:#b7dbe3} .track .r{background:var(--water)} .track .m{background:var(--sun)} .track .c{background:#bd8853}
.track u{position:absolute;top:-16px;border:11px solid transparent;border-top:14px solid var(--ink);border-bottom:0;margin-left:-11px;z-index:2}
.ax{position:relative;height:30px} .ax span{position:absolute;white-space:nowrap;transform:translateX(-50%);font-size:26px;color:var(--mist)}
.shots{display:grid;grid-template-columns:1fr 1fr;gap:30px 48px;margin-top:auto;margin-bottom:auto}
.shots div{display:grid;grid-template-columns:470px 1fr;gap:26px;align-items:center} .shots img{width:470px;height:auto;max-height:372px;object-fit:contain} .shots p{font-size:26px}
.hb{display:grid;grid-template-columns:600px 1fr;gap:24px;align-items:center;font-size:36px;color:var(--fog);margin-top:16px} .wide{max-width:1560px} .low .hb{margin-top:12px} .low .hb em{height:50px;line-height:50px}
.hb em{display:block;height:58px;border-radius:8px;background:var(--line);font-style:normal;font-weight:700;font-size:34px;color:var(--ink);line-height:58px;padding-left:16px;white-space:nowrap}
.pay{font-size:27px} .pay td{padding:20px 16px} .pay td.n{font-size:32px;font-weight:600;color:var(--ink);white-space:nowrap;font-variant-numeric:tabular-nums}
.pay tr.us td{background:#f7dca2;color:var(--ink)}
.tight .cmp{margin-top:20px} .tight .cmp td{padding:9px 20px} .tight .cmp td.v{font-size:34px}
.wire{width:100%;height:auto} .wire text{text-anchor:middle;font-family:Mukta} .wire .t{font-size:32px;font-weight:700;fill:var(--ink)} .wire .b{font-size:25px;fill:var(--fog)}
.wire rect{fill:var(--card);stroke:var(--line);stroke-width:3} .wire .se rect{stroke:var(--se);stroke-width:6} .wire .p rect{fill:#f7dca2} .wire circle{fill:var(--ink)}
.wire path{fill:none;stroke-width:7;stroke-linecap:round} .wire .dc{stroke:var(--sun-deep)} .wire .on{stroke:var(--water)} .wire .off{stroke:#c9bb98} .wire .lock{stroke:var(--mist);stroke-width:4;stroke-dasharray:4 12}
.point{margin-top:auto;margin-bottom:auto;font-size:38px;color:var(--ink);max-width:1640px}
.three{margin-top:60px;font-size:38px} .three th{font-size:32px;color:var(--fog);padding:18px 24px} .three td{padding:24px;vertical-align:middle;color:var(--ink);font-weight:600} .three td.v{font-size:64px;font-weight:700;color:var(--mist);white-space:nowrap;font-variant-numeric:tabular-nums}
.four td{padding:15px 24px} .tight td{padding:9px 24px} .three.tight td.v{font-size:54px} .tight td small{display:block;font-size:28px;font-weight:500;color:var(--fog)} .tight td.v small{display:inline} .choices td{padding:7px 24px;font-size:36px;line-height:1.15} .three.choices td.v{font-size:46px} .choices td small{display:block;font-size:27px;font-weight:500;color:var(--fog)} .choices th{padding:8px 24px} .three td.v small{font-size:28px;font-weight:500;margin-left:12px} .three .us{background:#f7dca2;color:var(--ink)!important}
.say{display:grid;grid-template-columns:1fr 1.25fr;gap:44px;margin-top:50px} .bub{border-radius:34px;padding:42px 48px 46px} .bub p{color:var(--ink);font-size:46px;line-height:1.3} .bub h3{font-size:60px}
.bub.yes{background:#dbe7c6;border-bottom-left-radius:4px} .bub.no{background:#f3d5c6;border-bottom-right-radius:4px}
.big-steps li{font-size:38px;padding-left:76px;margin-bottom:26px} .big-steps li::before{width:52px;height:52px;font-size:28px}
p.honest{font-size:34px}
.flow{display:grid;grid-template-columns:1fr 34px 1fr 34px 1fr 34px 1fr 34px 1fr;gap:12px;margin-top:54px;align-items:stretch}
.stage{background:var(--card);border:3px solid var(--line);border-radius:22px;padding:30px 26px;min-height:300px} .stage h3{font-size:38px;margin-bottom:14px} .stage p{font-size:32px;line-height:1.3}
.stage.pump{background:#f7dca2;border-color:var(--sun)} .to{align-self:center;border:17px solid transparent;border-left:24px solid var(--mist);border-right:0;justify-self:center}
.two{display:grid;grid-template-columns:1fr 1fr;gap:40px;margin-top:40px} .two div{border-left:10px solid var(--sun);padding:6px 0 6px 28px} .two .se{border-color:var(--se)} .two h3{font-size:42px}
.rules{list-style:none;counter-reset:r;margin-top:40px} .rules li{counter-increment:r;font-size:44px;color:var(--ink);font-weight:600;padding-left:84px;position:relative;margin-bottom:14px} .rules li::before{content:counter(r);position:absolute;left:0;top:2px;width:56px;height:56px;border-radius:50%;background:var(--ink);color:var(--bg);font-size:30px;display:flex;align-items:center;justify-content:center}
.answer{font-family:'Yatra One';font-size:48px;line-height:1.2;color:var(--ink);margin-top:auto;margin-bottom:10px}
.ladder td{padding:16px 24px} .three.ladder td.v{font-size:54px} .three.tight+.point{margin-top:44px} .ladder td small{display:block;font-size:28px;font-weight:500;color:var(--fog)}
.s.sky{background:#cfe3e4} .s.sky::before{background:var(--water-ink)} .s.sky .foot{color:var(--ink)}
.qr{position:absolute!important;right:90px;top:70px;width:400px;text-align:center} .qr img{width:300px;height:300px;border-radius:18px;background:#fff} .qr p{font-size:32px;line-height:1.25;color:var(--ink);margin-top:12px}
.card .three td{padding:14px 12px;font-size:33px} .card .three td.v{font-size:36px;color:var(--ink)} .card .three td:first-child{white-space:nowrap} .card .three td,.card .three th{border-color:#dcb765}
"""


def _bars(p: dict) -> str:
    pumps = p["field_check"]["pumps"]
    top = max(max(x["logged_h"], x["simulated_h"]) for x in pumps)
    h = lambda v: f"height:{v / top * 100:.0f}%"  # noqa: E731
    return "".join(f'<div><span><i style="{h(x["logged_h"])};background:var(--leaf-ink)">{x["logged_h"]:.0f}</i>'
                   f'<i style="{h(x["simulated_h"])};background:var(--sun);color:var(--ink)">{x["simulated_h"]:.0f}</i></span><b>Pump {x["pump"]}</b></div>'
                   for x in pumps)


def _dearer(bom: dict) -> str:
    """The drive's price is one shop's offer. What the kit costs at the price printed beside it."""
    more = sum(x["qty"] * (x["printed_rs"] - x["rs"]) for x in bom["parts"] if x.get("printed_rs")) * (1 + bom["gst"])
    return f", {near(bom['total_rs'] + more)} if the drive costs its printed price" if more else ""


def _doubts(p: dict, most: int = 9) -> str:
    base = p["headline"]["owner_cash_D"]
    rows = sorted(p["what_if"], key=lambda r: r["owner_cash_rs"])
    worst, best = rows[: most - 2], rows[-2:]
    top = max(r["owner_cash_rs"] for r in rows) * 1.02
    near = lambda v: inr(round(v / 1000) * 1000)  # noqa: E731
    short = {"every watering asked for at our pump": ("More demand", "every watering at our pump"),
             "6 battery packs a day, charger and packs not counted": ("Charging batteries", "6 a day, kit not counted")}
    out = ""
    for r in [*worst, *best]:
        group, point = short.get(r["point"], (r["group"], r["point"]))
        c = "var(--terra)" if r["owner_cash_rs"] < base else "var(--leaf)"
        done = f'{r["full_service_share"] * 100:.0f}% finished' if r.get("full_service_share") is not None else "as in our case"
        out += (f'<span><b style="color:var(--ink)">{group}:</b> {point}</span><em><i style="width:{max(r["owner_cash_rs"], 0) / top * 100:.0f}%;background:{c}"></i>'
                f'<u style="left:{base / top * 100:.1f}%"></u></em><b>{near(r["owner_cash_rs"])}</b><span style="font-size:30px;color:var(--mist)">{done}</span>')
    return f'<div class="wi">{out}</div>'


def clock(hhmm: str, pm: bool = True) -> str:
    h, m = map(int, hhmm.split(":"))
    return f"{(h - 1) % 12 + 1}:{m:02d}" + ((" am" if h < 12 else " pm") if pm else "")


def blocks(slots: list[dict]) -> list[tuple[str, str, str]]:
    """Half hours joined to blocks: (who, from, to), without the empty ones."""
    out: list[list[str]] = []
    for s in slots:
        who = s["farmer"] or s["action"]
        h, m = map(int, s["start"].split(":"))
        end = f"{h + (m == 30):02d}:{(m + 30) % 60:02d}"
        if out and out[-1][0] == who and out[-1][2] == s["start"]:
            out[-1][2] = end
        else:
            out.append([who, s["start"], end])
    return [(w, a, b) for w, a, b in out if w != "idle"]


def _cloud(story: dict) -> tuple[str, str, str, str]:
    """The cloud scene in words, every time read from the replay: until when, on which day, what came before, when it was full."""
    who = "Ramesh Sahni"
    cloud = next(f for f in story["frames"] if f["why"].startswith("cloud"))
    until = clock(next(b for w, _, b in blocks(cloud["slots"]) if w == who))
    free = next((x for x in story["callbacks"] if x["change"]["cause"] == "free" and x["name"] == who), None)
    forward = f"A neighbour's field had been full early, so Ramesh was called forward to {clock(free['change']['new_slots'][0], False)}." if free else ""
    mine = [r for r in story["receipts"] if r["kind"] == "water"][-1]
    day = f"{int(story['day'][8:])} February {story['day'][:4]}"
    assert story["day"][5:7] == "02"
    return until, day, forward, clock(mine["end"][11:16])


def _station(n: dict) -> str:
    """What is left of the lead when the weather is as damp as a station near the village measured it."""
    x = n.get("station")
    return f'<p style="margin-top:34px">In the damper air a station at Pusa measured, {x["ours"]} of fields are still finished, {x["queue"]} with a plain queue.</p>' if x else ""


def _schneider(design: dict) -> tuple[float, str]:
    """Rupees of Schneider parts on one pump, at the listed prices, and the main ones in words."""
    mine = [b for b in design["bom"] if b.get("make") == "Schneider Electric" and b["kind"] == "listed"]
    drive = next(b for b in mine if b["part"].startswith("Solar drive"))
    rest = [word for start, word in (("Contactor", "contactors"), ("Relay", "relays"), ("Emergency stop", "emergency stops"), ("Isolator", "isolators"))
            if any(b["part"].startswith(start) for b in mine)]
    more = " The safety relay comes on top." if any(b["part"].startswith("Safety relay") and b["kind"] == "allowance" for b in design["bom"]) else ""
    return sum(b["rs"] * b["qty"] for b in mine), f"the solar drive for {near(drive['rs'])}, {', '.join(rest[:-1])} and {rest[-1]}.{more}"


def _wiring() -> str:
    """One line for the power path, large enough to read from the back of the room."""
    box = lambda x, y, w, h, title, below, cls="": (f'<g class="{cls}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16"/><text x="{x + w / 2}" y="{y + h / 2 - 4}" class="t">{title}</text>'  # noqa: E731
                                                    f'<text x="{x + w / 2}" y="{y + h / 2 + 28}" class="b">{below}</text></g>')
    rows = [(20, "K1", "Pump", f"{C.get('pump_rated_kw')} kW, water", "on"), (250, "K2", "Flour mill", f"{C.get('mill_rated_kw')} kW", ""),
            (480, "K3", "Chaff cutter", f"{C.get('chaff_cutter_kw')} kW", "")]
    legs = "".join(f'<path class="{cls or "off"}" d="M560 {y + 60}H620"/><path class="{cls or "off"}" d="{"M620 " + str(y + 60) + "H690" if cls else f"M620 {y + 60}L682 {y + 26}"}"/>'
                   f'<path class="{cls or "off"}" d="M690 {y + 60}H740"/><circle cx="620" cy="{y + 60}" r="7"/><circle cx="690" cy="{y + 60}" r="7"/><text x="655" y="{y + 104}" class="b">{k} {"on" if cls else "off"}</text>'
                   + box(740, y, 250, 120, name, size, "m") for y, k, name, size, cls in rows)
    return f'''<svg class="wire" viewBox="0 0 1000 640" role="img" aria-label="Panels feed one Altivar Solar drive; three contactors connect one motor at a time">
<path class="dc" d="M200 310H270"/><path class="on" d="M510 310H560M560 310V80"/><path class="off" d="M560 310V540"/>{legs}
<path class="lock" d="M655 140V232M655 370V462"/>{box(0, 245, 200, 130, "Panels", "5 kWp", "p")}{box(270, 225, 240, 170, "Altivar Solar", "one drive, 4 kW", "se")}
<text x="390" y="450" class="b">K1 to K3, wired so that</text><text x="390" y="484" class="b">two are never on together</text></svg>'''


def build_deck(canon: dict, p: dict, out_dir: Path) -> Path:
    n = canon["numbers"]
    t = lambda k: n[k]["text"]  # noqa: E731
    cap = lambda s: s[:1].upper() + s[1:]  # noqa: E731
    design = json.loads((ROOT / "reports" / "design.json").read_text())
    c = C.get
    slides: list[str] = []
    missing: list[str] = []
    (out_dir / IMG).mkdir(parents=True, exist_ok=True)
    def s(body: str, cls: str = "", note: str = "") -> None:
        slides.append(f'<section class="s {cls}">{body}<div class="foot"><span>SinchaiSlot</span><span>{note}</span>'
                      f'<span>{len(slides) + 1}</span></div></section>')

    replay = json.loads((ROOT / "reports" / "story_replay.json").read_text())
    pol = p["policies"]
    m = lambda k, key: pol[k][key]["p50"]  # noqa: E731
    keeps = lambda k: near(m(k, "owner_cash_rs"))  # noqa: E731
    back = {r["key"]: r for r in n["payback"]["rows"]}

    def pic(name: str, css: str = "", alt: str = "", cls: str = "") -> str:
        if not (out_dir / IMG / name).exists():
            missing.append(name)
        return f'<img class="{cls}" src="{IMG}/{name}" style="{css}" alt="{alt}">'

    art = lambda name, css: pic(name, css, cls="art")  # noqa: E731

    # 1
    s(f"""{art("scene.png", "right:0;bottom:0;width:1920px")}
<h1 style="margin-top:20px">SinchaiSlot</h1>
<h2 style="margin-top:30px;font-size:66px">Ride-sharing for solar pumps.</h2>
<p style="margin-top:22px;font-size:42px;max-width:1010px;color:var(--ink)">It says yes only when the sun can finish your field. If it cannot, it says no at once, while another pump still can.</p>
<p class="small" style="margin-top:26px;color:var(--fog);font-size:26px">Samastipur, Bihar · on the Schneider Electric Altivar Solar drive<br>Yuva Yodha 2026, Sustainable Agriculture</p>""", cls="cover")

    # 2
    idle, later = c("group_pump_hours_employee"), c("group_pump_hours_contract")
    beside = n["group_pump"]["beside"]
    top = beside[-1]
    pump = lambda label, v, colour: (f'<div class="hb" style="margin-top:12px"><span>{label}</span><em style="background:none;padding:0;height:58px;line-height:58px;display:flex;align-items:center;gap:18px;font-size:40px">'  # noqa: E731
                                     f'<b style="display:block;height:58px;border-radius:8px;width:{v / top * 78:.1f}%;background:{colour}"></b>{v}</em></div>')
    s(f"""<h2 style="font-size:60px;max-width:1700px">One village, one year, six solar pumps of the same size. The one that belongs to a farmers' group stood still.</h2>
<div style="margin-top:40px;max-width:1690px"><h3>Hours in 2016-17, Chakhaji, Samastipur</h3>{pump("The group's pump, run by an employee", idle, "var(--terra)")}{"".join(pump("Run by an owner who earns from it" if i == 0 else "", v, "var(--leaf)") for i, v in enumerate(reversed(beside)))}</div>
<p class="point" style="max-width:1690px">The next year one farmer ran it on contract: {later} hours. The sun was always there. <b>What was missing was somebody who earns when a field is watered</b> and, we think, somebody who knows whose field comes next.</p>""",
      note="Field paper on the Chakhaji pilot, p. 7 and Table 6; all pumps sold more in the second year")

    # 3
    late = lambda k: 100 - round(m(k, "full_service_share") * 100)  # noqa: E731
    s(f"""{art("art-parrot.png", "right:-40px;top:-60px;width:330px")}<h2 style="max-width:1480px">What is new: a yes only when the sun can finish the field.</h2>
<div class="say"><div class="bub yes"><h3>Yes</h3><p>“Your 6 kattha of wheat can get all their water today. ₹284. Shall I book it?”</p></div>
<div class="bub no"><h3>No, and at once</h3><p>“The solar pump cannot fill your 9 kattha by Monday, so I am telling you now. Another pump needs 6 hours for it, about ₹720. Shall I ask its owner?”</p></div></div>
<p class="point" style="font-size:42px">When water is sold by the hour, {late('B')} of 100 waterings are not finished in time. With us it is {late('D')},
and in {round(m('D', 'no_solar_share') * 100)} of them <b>the farmer hears no while another pump can still help</b>.</p>""",
      note=f"What Saathi says on the phone, shortened; the other pump at ₹{c('diesel_water_rs_per_hour'):.0f} an hour, the village's price of 2016 to 2018. Waterings: simulated")

    # 4
    until, day, forward, full = _cloud(replay)
    s(f"""<h2 style="font-size:60px;max-width:1700px">A cloud comes. Ramesh's phone rings: the same water, the same price, now until {until}.</h2>
{pic("cloud.png", "display:block;width:1330px;margin:26px auto 0", "The sun shuts its eyes behind a cloud, and the farmer's phone rings with the new time")}
<p style="margin-top:22px;text-align:center">{forward} At {full} the field was full.</p>""",
      note=f"The running app, on the real sunlight of {day}; village and farmers are made up")

    # 5
    s(f"""<div class="row" style="flex:1;gap:80px;align-items:center"><div style="flex:0 0 860px;display:flex;gap:36px">{pic("phone-yes.png", "width:412px;height:auto;border-radius:50px", "The farmer's phone with a yes")}{pic("phone-no.png", "width:412px;height:auto;border-radius:50px", "The farmer's phone with a no")}</div>
<div style="flex:1"><h2 style="font-size:60px">A missed call is all the farmer needs.</h2><ul class="steps big-steps" style="margin-top:40px"><li>Ring and hang up. It costs nothing.</li><li>Saathi calls back in Hindi, Maithili, Bhojpuri or English.</li>
<li>One price for the whole field. Press 1, pay, get a code.</li><li>If a cloud moves the time, Saathi calls again.</li><li>A receipt for every run.</li></ul></div></div>""",
      note="From the running app; the phone line is simulated")

    # 6
    part = lambda name, words, cls="": f'<div class="stage {cls}"><h3>{name}</h3><p>{words}</p></div>'  # noqa: E731
    arrow = '<span class="to"></span>'
    s(f"""<h2>The software plans. The box at the pump decides.</h2>
<div class="flow">{arrow.join((part("Missed call", "Any phone. No app, no internet."), part("Saathi", "Calls back with a time and a price, or a no."), part("Day plan", "Sun, crop and groundwater limit. New at every cloud."),
                             part("The box", "At the pump. Runs what is paid, stops a dry pump, needs no network.", "pump"), part("Receipt", "What was pumped, paid and saved.")))}</div>
<div class="two"><div><h3>Step one, from 2027</h3><p>The box beside the controller that hangs there already.</p></div><div class="se"><h3>Step two</h3><p>Altivar Solar in its place: pump, mill and cutter on one drive.</p></div></div>
<p class="point" style="font-size:34px;margin-bottom:0"><b style="color:var(--leaf-ink)">Running today:</b> all the software, on real sun data, and the box's own firmware in an emulator. <b style="color:var(--terra)">Simulated:</b> the drive, the motors, the phone line, the farmers.</p>""",
      note="The full diagram on one page: docs/architecture.svg")

    # 7
    s(f"""<h2 style="font-size:58px">One Altivar Solar drive runs the pump, the mill and the cutter, one at a time.</h2>
<div class="row" style="flex:1;gap:70px;margin-top:30px;align-items:center"><div style="flex:0 0 1000px">{_wiring()}</div>
<div style="flex:1"><p><b>Runs</b> each machine with its own settings.</p><p style="margin-top:26px"><b>Counts</b> the water a second time, from its own speed, beside the meter.</p>
<p style="margin-top:26px"><b>Says</b> what is wrong when it stops.</p>
<p class="honest" style="margin-top:44px">{cap(t('firmware')).replace(' on the real firmware', '')}. No physical drive has been run yet: that is what we ask for.</p></div></div>""",
      note="Voltages, currents and fuses checked against the ATV320 solar manual PKR47019.03, page by page: docs/schneider/design-pack.md")

    # 8
    three = [("Fields finished in time, from the sun", *(pct(m(k, "full_service_share")) if k != "A" else "0%" for k in "ABD")),
             ("A farmer pays for 1 m³", f"₹{n['price_diesel']['value']:.2f}<small>diesel</small>", *(f"₹{m(k, 'farmer_rs_per_m3_solar'):.2f}" for k in "BD")),
             ("The owner keeps, from water alone", keeps("A"), keeps("B"), keeps("D-water-only")),
             (f"With a mill and a cutter<small>for {near(p['bom']['total_rs'] + p['bom']['machines_rs'])} of equipment</small>", "–", keeps("B+loads"), keeps("D"))]
    w = canon["ways"]
    s(f"""<h2 style="font-size:60px">The same pump for a year: {round(m('D', 'full_service_share') * 100)} of 100 fields finished in time. By the hour it is {round(m('B', 'full_service_share') * 100)}.</h2><table class="three four tight" style="margin-top:34px"><tr><th></th><th>{w["A"]}</th><th>{w["B"]}</th><th class="us">{w["D"]}</th></tr>{"".join(f'<tr><td>{a}</td><td class="v">{x}</td><td class="v">{y}</td><td class="v us">{z}</td></tr>' for a, x, y, z in three)}</table>
<p class="point" style="margin-bottom:0"><b>Where the pump stood still,</b> the {p["setup"]["households"]} families around it save about {near(m('D', 'farmers_save_rs'))} a year, and {n['diesel_avoided']['text'].split(' L a year')[0]} litres of diesel stay unburned: {m('D', 'co2_kg_avoided') / 1000:.1f} tonnes of CO₂.</p>
<p class="point"><b>Over a pump that already sells by the hour</b> it saves only {n["diesel_net"]["value"]:.0f} litres. We are for pumps that stand still.</p>""",
      note=f"Simulated, the middle of {n['sim_scale']['value']} years for each way, villages built from seven real pumps, real weather of {' and '.join(map(str, p['setup']['years']))}")

    # 9
    half = lambda k: round(m(k, "half_watered_share") * 100)  # noqa: E731
    fin = lambda k: pct(m(k, "full_service_share"))  # noqa: E731
    pair = lambda label, v, colour: (f'<div class="hb" style="grid-template-columns:640px 1fr;margin-top:18px"><span>{label}</span><em style="background:none;padding:0;height:78px;line-height:78px;display:flex;align-items:center;gap:20px;font-size:52px">'  # noqa: E731
                                     f'<b style="display:block;height:78px;border-radius:8px;width:{v / half("C+loads") * 80:.1f}%;background:{colour}"></b>{v}</em></div>')
    s(f"""<h2 style="max-width:1690px">Three rules do it, and a notebook can keep them.</h2>
<ol class="rules"><li>Finish the field that has started.</li><li>Then water the one that dries out first.</li><li>Say no at once when the sun is short.</li></ol>
<div style="margin-top:44px;max-width:1500px"><h3>Of 100 waterings, left half done</h3>{pair("Whoever asks first", half("C+loads"), "var(--terra)")}{pair("The three rules", half("D"), "var(--leaf)")}</div>
<p style="margin-top:22px">Finished in time: {fin("C+loads")} for whoever asks first, {fin("N")} with the rules in a notebook, {fin("D")} with SinchaiSlot.</p>
<p class="answer">SinchaiSlot is the person who keeps the notebook: {round(m('D', 'requests'), -1):.0f} calls and {round(m('D', 'replans'), -1):.0f} new plans a year, for {inr(c('platform_fee_rs_per_month'))} a month.</p>""",
      note="Simulated; the same pump, mill and cutter for everyone. Below about " + f"{n['size']['value']:.0f} ha in reach a plain queue does as well")

    # 10
    slow = {r["buyers"]: r for r in p["money"]["slow_start"]}
    two, choice = back["step_two"], {r["key"]: r for r in n["group_choices"]["rows"]}

    def way(key: str, name: str, small: str = "") -> str:
        r, us = choice[key], " us" if key.startswith("step_one") else ""
        cells = (near(r["kit_rs"]) if r["kit_rs"] else "nothing", pct(r["finished"]) if r["finished"] else "not known", near(r["group_cash_rs"]))
        return f'<tr><td>{name}{f"<small>{small}</small>" if small else ""}</td>' + "".join(f'<td class="v{us}">{x}</td>' for x in cells) + "</tr>"

    s(f"""<h2 style="font-size:60px">Start with a notebook. Buy the box if nobody keeps it.</h2>
<table class="three four ladder" style="margin-top:26px"><tr><th>What a group can do with its pump</th><th>It buys</th><th>Fields finished</th><th>It keeps a year</th></tr>
{way("contract", "Hand it out on contract", "as agreed in 2017-18")}{way("hourly", "Sell by the hour")}{way("notebook_at_hourly_price", "Our three rules, in a notebook")}{way("step_one_at_hourly_price", "Step one: the rules, the phone, our box")}</table>
<p class="point" style="margin-bottom:0"><b>The box costs a group about our fee.</b> Where the owner runs the pump at our ₹{n['price_solar']['value']:.2f} a m³, it is paid back in {slow['every buyer']['owner_years']:.1f} years, and in {slow['half of the buyers']['owner_years']:.1f} if half of the buyers come. With a hired operator and half of the buyers it does not pay: keep the notebook.</p>
<p class="point"><b>Step two,</b> Altivar Solar with mill and cutter, {near(two['rs'])}: later, for a worn-out controller or much grain.</p>""",
      note=f"Simulated, water only, all at {choice['hourly']['price'].split('/')[0]} a m³, operator paid a quarter of the sales, pipe laid, no supplier's quote yet. Contract: field paper, p. 7")

    # 11
    land = n["land_rule"]
    s(f"""<h2>Before we claimed anything, we checked the simulation on seven real pumps.</h2>
<div class="row" style="margin-top:auto;margin-bottom:auto;gap:70px;align-items:center"><div style="flex:0 0 1040px"><div class="pumps">{_bars(p)}</div>
<p style="margin-top:22px;font-size:30px"><b style="color:var(--leaf-ink)">Green</b>: hours sold in 2017-18, from the sellers' logs. <b style="color:var(--sun-ink)">Yellow</b>: our simulation.</p></div>
<div style="flex:1"><p style="font-size:40px;color:var(--ink)">For each pump we miss the real hours by</p><div class="big l" style="font-size:150px;margin:6px 0 14px">{p['field_check']['predicted']['mean_error_per_pump'] * 100:.0f}%</div><p>on average, with one number fitted to the total. Counting hectares comes closer for a year ({pct(land['value'])}), but cannot say who gets water on which day.</p>{_station(n)}</div></div>""",
      note="Logs: published field study, Chakhaji, Samastipur")

    # 12
    s(f"""<h2>What if we are wrong? One doubt at a time.</h2><p style="margin:12px 0 26px">What the owner keeps in a year, and how many fields are finished. The dark line is our case, {keeps('D')}.</p>
{_doubts(p, 7)}""", note="Simulated, one change at a time. All of them: docs/results.md")

    # 13
    cap_mm = c("seasonal_budget_mm")
    hbar = lambda label, v, top, text, colour: f'<div class="hb" style="margin-top:20px"><span>{label}</span><em style="width:{v / top * 100:.0f}%;background:{colour};height:72px;line-height:72px;font-size:42px">{text}</em></div>'  # noqa: E731
    s(f"""{art("art-lotus.png", "right:-140px;top:-190px;width:480px")}<h2 style="max-width:1400px">Cheaper water can empty a well. So every pump has a limit.</h2>
<div class="wide" style="margin-top:44px"><h3>Groundwater, millimetres a year</h3>
{hbar("From our pump", n['groundwater']['value'], n['whole_village']['value'], f"{n['groundwater']['value']:.0f}", "var(--water)")}{hbar("What the ground can give", cap_mm, n['whole_village']['value'], cap_mm, "var(--leaf)")}{hbar("What is drawn already", c('seasonal_draw_mm'), n['whole_village']['value'], c('seasonal_draw_mm'), "var(--line)")}{hbar("All these fields need", 1, 1, f"{round(n['whole_village']['value'], -1):.0f}", "var(--terra)")}</div>
<p class="point" style="font-size:40px"><b>So our water has to replace diesel water, not add to it.</b> In the first season every pump is held to what its fields drew the year before. In a critical block we do not start.</p>""",
      note="Simulated. What the ground can give is our calculation from the Central Ground Water Board's district figures")

    # 14
    per_pump, parts = _schneider(design)
    fact = lambda big, words: f'<div class="fact" style="grid-template-columns:430px 1fr;padding:26px 0"><div class="big se" style="font-size:80px">{big}</div><p>{words}</p></div>'  # noqa: E731
    s(f"""<h2>What Schneider Electric gains</h2>
<div class="facts" style="max-width:1690px">
{fact(near(per_pump), f"<b>of Schneider parts on every pump that takes step two:</b> {parts}")}
{fact("New pumps", f"<b>can have a controller for several machines</b> for {inr(c('uspc_extra_cost_rs_5hp'))} more, under the PM-KUSUM rules. We want to work out a small Altivar Solar kit for them with you.")}
{fact("2027", "<b>A bench test, written down.</b> One Altivar Solar runs a pump, a mill and a cutter in turn. The design is ready, and each limit in it names its page in your manual.")}
{fact("2028", "<b>Twelve pumps, hour by hour.</b> Step one holds few of your parts. Its log shows on which pumps a second motor pays, and those are your first customers for step two.")}</div>""",
      note=f"Kit without mill and cutter {near(p['bom']['total_rs'])}{_dearer(p['bom'])} · PM-KUSUM guidelines of January 2024, 5.2.4")

    # 15
    s(f"""{art("scene.png", "right:0;bottom:-170px;width:1920px")}<h2 style="font-size:74px;max-width:1360px">Give us one pump, and we will show you a season of receipts.</h2>
<div class="qr">{pic("qr.svg", alt="QR code to the live demo")}<p>Scan it and book a field:<br>the cloud rings your phone.</p></div>
<div style="margin-top:26px;max-width:1100px"><h3>We ask for</h3><p style="color:var(--ink)">One introduction to a group that shares a solar pump in Bihar. One Altivar Solar kit for our bench, and an engineer who looks at the test.</p>
<h3 style="margin-top:22px">You get</h3><p style="color:var(--ink)"><b>March to May 2027:</b> one pump, one season. We were wrong if fewer than 95% of the promises are kept, or fewer than {c('pilot_came_back_share') * 100:.0f}% of the buyers return.<br><b>From October 2027:</b> twelve pumps, each against itself, for ₹{12 * n['first_kit']['value'] / 1e5:.1f} lakh.</p></div>
<p style="margin-top:22px;font-size:28px;color:var(--ink);max-width:1130px">Bhavya Aggarwal (team lead) · Prashant Thakur<br>Harsh Bhushan Pathak · Dev Prashant<br>
<a href="https://sinchaislot.prashantthakur.dev/judge">sinchaislot.prashantthakur.dev/judge</a> · <a href="https://youtu.be/C9O-axQyVFM">youtu.be/C9O-axQyVFM</a><br><a href="https://github.com/Prashant-thakur77/SinchaiSlot">github.com/Prashant-thakur77/SinchaiSlot</a></p>""", cls="sky")

    assert len(slides) <= 15, len(slides)
    f = out_dir / "deck.html"
    f.write_text("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>SinchaiSlot deck</title>"
                 f"<style>{CSS}</style></head><body>{''.join(slides)}</body></html>")
    if missing:
        print("deck: pictures to capture (node apps/web/scripts/deck-shots.mjs):", ", ".join(missing))
    return f
