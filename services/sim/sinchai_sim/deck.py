"""The slide deck for the form: submission/deck/deck.html, 1920x1080, in the app's own palette and fonts.

Every figure comes from reports/numbers.json, proof.json, design.json or constants.yaml. Product pictures are taken from the
running app by `node apps/web/scripts/deck-shots.mjs`; `node apps/web/scripts/deck-pdf.mjs` prints the deck to PDF."""

from __future__ import annotations

import json
import re
import shutil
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
.day .w{background:var(--water)} .day .w2{background:#92c6d2} .day .w3{background:#b7dbe3} .day .m{background:var(--sun)} .day .c{background:#bd8853} .day .n{background:var(--sand);color:var(--mist)}
.hours{display:flex;justify-content:space-between;font-size:21px;color:var(--mist);margin-top:10px}
.box{border:2px solid var(--line);background:var(--card);border-radius:18px;padding:24px 28px;display:flex;flex-direction:column}
.box h3{font-size:34px} .box p{font-size:26px;line-height:1.36}
.box.se{border-color:var(--se)} .arrow{align-self:center;font-size:44px;color:var(--mist)}
.wi{display:grid;grid-template-columns:560px 1fr 130px 210px;gap:35px 24px;align-items:center;font-size:27px;color:var(--fog);margin-top:auto;margin-bottom:auto}
.wi em{display:block;position:relative;height:42px;background:var(--sand);border-radius:6px} .wi i{position:absolute;left:0;top:0;bottom:0;border-radius:6px}
.wi u{position:absolute;top:-6px;bottom:-6px;width:3px;background:var(--ink)} .wi b{text-align:right;font-variant-numeric:tabular-nums}
.pumps{display:grid;grid-template-columns:repeat(7,1fr);gap:26px;height:420px}
.pumps div{display:flex;flex-direction:column} .pumps span{flex:1;display:flex;align-items:flex-end;gap:8px}
.pumps i{flex:1;border-radius:8px 8px 0 0;font-style:normal;font-size:19px;font-weight:600;text-align:center;padding-top:8px;color:var(--bg)}
.pumps b{border-top:2px solid var(--line);padding-top:8px;text-align:center;font-size:21px;color:var(--mist);font-weight:500}
.s>*{position:relative;z-index:1} .s>.foot{position:absolute}
.s.sun .foot{color:var(--ink)}
.art{position:absolute!important;z-index:0!important;pointer-events:none}
.facts{display:flex;flex-direction:column;margin-top:auto;margin-bottom:auto}
.fact{display:grid;grid-template-columns:620px 1fr;gap:48px;align-items:center;padding:30px 0;border-top:2px solid var(--line)}
.fact:first-child{border-top:0} .fact p{font-size:32px;line-height:1.35}
.gan{display:flex;flex-direction:column;gap:20px;margin-top:auto;margin-bottom:auto}
.g{display:grid;grid-template-columns:132px 1fr 640px;gap:28px;align-items:center}
.g>b{font-size:27px;color:var(--ink);line-height:1.15} .g>p{font-size:24px;line-height:1.32;color:var(--fog)} .g>p b{color:var(--ink)}
.track{position:relative;height:92px;background:var(--sand);border-radius:10px}
.track i{position:absolute;top:0;bottom:0;border-radius:10px;border:3px solid var(--bg);font-style:normal;font-size:23px;font-weight:600;color:var(--ink);display:flex;align-items:center;padding-left:14px;white-space:nowrap;overflow:hidden}
.track .k{background:#b7dbe3} .track .r{background:var(--water)} .track .m{background:var(--sun)} .track .c{background:#bd8853}
.track u{position:absolute;top:-16px;border:11px solid transparent;border-top:14px solid var(--ink);border-bottom:0;margin-left:-11px;z-index:2}
.ax{position:relative;height:30px} .ax span{position:absolute;transform:translateX(-50%);font-size:21px;color:var(--mist)}
.shots{display:grid;grid-template-columns:1fr 1fr;gap:30px 48px;margin-top:auto;margin-bottom:auto}
.shots div{display:grid;grid-template-columns:470px 1fr;gap:26px;align-items:center} .shots img{width:470px;height:auto;max-height:372px;object-fit:contain} .shots p{font-size:26px}
.hb{display:grid;grid-template-columns:470px 1fr;gap:24px;align-items:center;font-size:27px;color:var(--fog);margin-top:18px}
.hb em{display:block;height:58px;border-radius:8px;background:var(--line);font-style:normal;font-weight:700;font-size:28px;color:var(--ink);line-height:58px;padding-left:16px;white-space:nowrap}
.pay{font-size:27px} .pay td{padding:20px 16px} .pay td.n{font-size:32px;font-weight:600;color:var(--ink);white-space:nowrap;font-variant-numeric:tabular-nums}
.pay tr.us td{background:#f7dca2;color:var(--ink)}
.tight .cmp{margin-top:20px} .tight .cmp td{padding:9px 20px} .tight .cmp td.v{font-size:34px}
.wire{width:100%;height:auto} .wire text{text-anchor:middle;font-family:Mukta} .wire .t{font-size:32px;font-weight:700;fill:var(--ink)} .wire .b{font-size:25px;fill:var(--fog)}
.wire rect{fill:var(--card);stroke:var(--line);stroke-width:3} .wire .se rect{stroke:var(--se);stroke-width:6} .wire .p rect{fill:#f7dca2} .wire circle{fill:var(--ink)}
.wire path{fill:none;stroke-width:7;stroke-linecap:round} .wire .dc{stroke:var(--sun-deep)} .wire .on{stroke:var(--water)} .wire .off{stroke:#c9bb98} .wire .lock{stroke:var(--mist);stroke-width:4;stroke-dasharray:4 12}
.note{margin-top:22px;font-size:27px;color:var(--ink);max-width:1500px}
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
        done = f'{r["full_service_share"] * 100:.0f}% of fields' if r.get("full_service_share") is not None else "fields as in our case"
        out += (f'<span><b style="color:var(--ink)">{r["group"]}:</b> {r["point"]}</span><em><i style="width:{max(r["owner_cash_rs"], 0) / top * 100:.0f}%;background:{c}"></i>'
                f'<u style="left:{base / top * 100:.1f}%"></u></em><b>{near(r["owner_cash_rs"])}</b><span class="small">{done}</span>')
    return f'<div class="wi">{out}</div>'


def _same(canon: dict) -> str:
    w = canon["same_machines"]["ways"]
    rows = "".join(f'<tr><td>{r["label"]}<small>{r["note"]}</small></td><td class="v">{r["B+loads"]["text"]}</td><td class="v">{r["C+loads"]["text"]}</td>'
                   f'<td class="v us">{r["D"]["text"]}</td></tr>' for r in canon["same_machines"]["rows"])
    return f'<table class="cmp"><tr><th></th><th>{w["B+loads"]}</th><th>{w["C+loads"]}</th><th class="us">{w["D"]}</th></tr>{rows}</table>'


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


FROM, TO = 7.0, 16.5  # the hours drawn on the slide
KIND = {"mill": ("m", "Mill"), "chaff": ("c", "Cutter"), "Ramesh Sahni": ("r", "Ramesh"), "Kiran Kumari": ("k", "Kiran")}


def _hour(hhmm: str) -> float:
    h, m = map(int, hhmm.split(":"))
    return h + m / 60


def _track(slots: list[dict], now: str | None = None) -> str:
    at = lambda v: (v - FROM) / (TO - FROM) * 100  # noqa: E731
    bars = "".join(f'<i class="{KIND[w][0]}" style="left:{at(_hour(a)):.2f}%;width:{at(_hour(b)) - at(_hour(a)):.2f}%">'
                   f'{KIND[w][1] if _hour(b) - _hour(a) >= 1 else ""}</i>' for w, a, b in blocks(slots))
    line = f'<u style="left:{at(_hour(now)):.2f}%"></u>' if now else ""
    return f'<div class="track">{bars}{line}</div>'


def _day(story: dict) -> str:
    """The replayed day, step by step, with every time read from the replay."""
    morning, booked, early, cloud, ran = story["frames"]
    span = lambda f, who: next((a, b) for w, a, b in blocks(f["slots"]) if w == who)  # noqa: E731
    till = lambda f, who: clock(span(f, who)[1])  # noqa: E731
    water = [r for r in story["receipts"] if r["kind"] == "water"][-1]
    cutter = [r for r in story["receipts"] if r["kind"] == "chaff"]
    row = lambda when, f, text, now=None: f'<div class="g"><b>{when}</b>{_track(f["slots"], now)}<p>{text}</p></div>'  # noqa: E731
    ticks = "".join(f'<span style="left:{(h - FROM) / (TO - FROM) * 100:.2f}%">{clock(f"{h}:00")[:-6]} {"am" if h < 12 else "pm"}</span>' for h in (8, 10, 12, 14, 16))
    a, b = span(booked, "Ramesh Sahni")
    return f"""<div class="gan">
{row("Morning", morning, "Kiran's field is booked. The mill and the cutter get the sun that is left.")}
{row("Ramesh calls", booked, f"He gets <b>{clock(a)} to {clock(b)}</b> and one price for the field, ₹{water['amount_rs']:.0f}. The mill gives up its place.")}
{row(clock(early["at"]), early, f"Kiran's field is full early. We call Ramesh: <b>come now, until {till(early, 'Ramesh Sahni')}</b>. The mill is back in the plan.", early["at"])}
{row(clock(cloud["at"]), cloud, f"A cloud is coming. We call again: <b>until {till(cloud, 'Ramesh Sahni')}</b>, same water, same price. The mill gives way.", cloud["at"])}
{row("As it ran", ran, f"Ramesh has his {water['m3']:.0f} m³ at {clock(water['end'][11:16])}. The cutter works on in light too weak for the mill, until {clock(cutter[-1]['end'][11:16])}.")}
<div class="g"><span></span><div class="ax">{ticks}</div><span></span></div></div>"""


def _schneider(design: dict) -> tuple[float, str]:
    """Rupees of Schneider parts on one pump, at the listed prices, and what they are."""
    mine = [b for b in design["bom"] if b.get("make") == "Schneider Electric" and b["kind"] == "listed"]
    kinds = [b["part"].split()[:2] for b in mine]
    names = [" ".join(k).lower() if k[0] in ("Solar", "Auxiliary", "Mechanical", "Emergency", "Ready") else "its box" if k[0] == "Box" else k[0].lower() for k in kinds]
    return sum(b["rs"] * b["qty"] for b in mine), ", ".join(f"{b['qty']} {x if x.endswith('s') else x + 's'}" if b["qty"] > 1 else x for x, b in zip(names, mine, strict=True))


def _wiring() -> str:
    """One line for the power path, large enough to read from the back of the room."""
    box = lambda x, y, w, h, title, below, cls="": (f'<g class="{cls}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16"/><text x="{x + w / 2}" y="{y + h / 2 - 4}" class="t">{title}</text>'  # noqa: E731
                                                    f'<text x="{x + w / 2}" y="{y + h / 2 + 28}" class="b">{below}</text></g>')
    rows = [(20, "K1", "Pump", f"{C.get('pump_rated_kw')} kW, water", "on"), (250, "K2", "Flour mill", f"{C.get('mill_rated_kw')} kW", ""),
            (480, "K3", "Chaff cutter", f"{C.get('chaff_cutter_kw')} kW", "")]
    legs = "".join(f'<path class="{cls or "off"}" d="M560 {y + 60}H620"/><path class="{cls or "off"}" d="{"M620 " + str(y + 60) + "H690" if cls else f"M620 {y + 60}L682 {y + 26}"}"/>'
                   f'<path class="{cls or "off"}" d="M690 {y + 60}H740"/><circle cx="620" cy="{y + 60}" r="7"/><circle cx="690" cy="{y + 60}" r="7"/><text x="655" y="{y + 104}" class="b">{k}</text>'
                   + box(740, y, 250, 120, name, size, "m") for y, k, name, size, cls in rows)
    return f'''<svg class="wire" viewBox="0 0 1000 640" role="img" aria-label="Panels feed one Altivar Solar drive; three contactors connect one motor at a time">
<path class="dc" d="M200 310H270"/><path class="on" d="M510 310H560M560 310V80"/><path class="off" d="M560 310V540"/>{legs}
<path class="lock" d="M655 140V232M655 370V462"/>{box(0, 245, 200, 130, "Panels", "5 kWp", "p")}{box(270, 225, 240, 170, "Altivar Solar", "one drive, 4 kW", "se")}
<text x="390" y="450" class="b">Interlocked by wire:</text><text x="390" y="484" class="b">two are never on together</text></svg>'''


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
    (out_dir / IMG).mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "docs" / "img" / "pump-board.png", out_dir / IMG)

    def img(name: str, style: str = "") -> str:
        if not (out_dir / IMG / name).exists():
            missing.append(name)
        return f'<img class="shot" src="{IMG}/{name}" style="{style}" alt="">'

    def s(body: str, cls: str = "", note: str = "") -> None:
        slides.append(f'<section class="s {cls}">{body}<div class="foot"><span>SinchaiSlot</span><span>{note}</span>'
                      f'<span>{len(slides) + 1}</span></div></section>')

    replay = json.loads((ROOT / "reports" / "story_replay.json").read_text())
    lo, hi = c("bihar_owner_pump_hours_low"), c("bihar_owner_pump_hours_high")
    owner = t("owner_income").split("about ")[1].split(" a year")[0]

    def art(name: str, css: str) -> str:
        if not (out_dir / IMG / name).exists():
            missing.append(name)
        return f'<img class="art" src="{IMG}/{name}" style="{css}" alt="">'

    s(f"""{art("scene.png", "right:0;bottom:0;width:1920px")}
<h1 style="margin-top:20px">SinchaiSlot</h1>
<h2 style="margin-top:30px;font-size:66px">Ride-sharing for solar pumps.</h2>
<p style="margin-top:22px;font-size:35px;max-width:900px;color:var(--ink)">A farmer books water by missed call. Water rides first,<br>and the empty seats go to the flour mill.</p>
<p class="small" style="margin-top:26px;color:var(--fog)">Samastipur, Bihar · on the Schneider Electric Altivar Solar drive<br>Yuva Yodha 2026, Sustainable Agriculture</p>""", cls="cover")

    s(f"""<h2 style="font-size:60px;max-width:1700px">A solar pump given to one farmer runs {lo} to {hi} hours a year. The farmer next door hires a diesel pump.</h2>
<p style="margin-top:22px;max-width:1620px;font-size:30px">Ramesh rents six kattha of wheat, a little over a quarter of an acre. Fifty metres away a subsidised solar pump
stands still at noon, because its owner's land is already watered.</p>
<div class="facts">
<div class="fact"><div class="big t" style="font-size:88px;white-space:nowrap">₹{c('diesel_water_rs_per_hour'):.0f} an hour</div><p>for a hired diesel pump in Chakhaji, Samastipur. By our estimate of its flow, about ₹{n['price_diesel']['value']:.0f} for a cubic metre.</p></div>
<div class="fact"><div class="big">{c('bihar_farmers_buying_irrigation') * 100:.0f}%</div><p>of Bihar's farmers buy their irrigation water from somebody else (national survey, 2019).</p></div>
<div class="fact"><div class="big w" style="white-space:nowrap;font-size:88px">{c('shared_pump_hours_low'):,} to {c('shared_pump_hours_high'):,} h</div><p>is what bigger pumps run when their owners sell to neighbours. They sell by the hour: under cloud you pay the same for less water, and nobody says whether your field will be finished.</p></div></div>""",
      note="Field study of seven solar pumps in Chakhaji; The India Forum. The first figure is for pumps of 2 to 3 kW, the last for 5 to 6 HP. Ramesh is a made-up farmer.")

    s(f"""{art("art-sun.png", "right:-150px;top:-190px;width:560px")}<h2 style="max-width:1300px">Water first. Then the sun that is left does other work.</h2>
<p style="margin-top:20px;max-width:1300px;font-size:29px">One pump on one day, {replay['day'][8:].lstrip('0')} February {replay['day'][:4]}, with that day's real sun. Each row is the plan as it stood then.</p>{_day(replay)}""",
      note="Real sunlight (NASA POWER) played through the running software; village and farmers are made up")

    def step(title: str, body: str, pic: str) -> str:
        return f'<div>{img(pic)}<span><h3>{title}</h3><p>{body}</p></span></div>'
    s(f"""<h2>A missed call is all the farmer needs.</h2><div class="shots">
{step("Call", "Ramesh rings and hangs up. Saathi calls back in his language and books only after a clear yes.", "phone.png")}
{step("Plan", "His field is in the day. The mill moves to the sun he does not need.", "plan.png")}
{step("Run", "The Altivar Solar drive runs the motor and checks the water meter. It goes on without a network.", "drive.png")}
{step("Receipt", "Water, price and diesel saved. Change a number later and the check names the receipt.", "receipt.png")}</div>""",
      note="One booking through the running app; the phone and the drive are simulated")

    def new(today: str, gap: str, ours: str) -> str:
        return f'<tr><td>{today}</td><td>{gap}</td><td class="us">{ours}</td></tr>'
    s(f"""{art("art-parrot.png", "right:-30px;top:-30px;width:380px")}<h2 style="max-width:1380px">What is new: a yes only when the sun can finish the field.</h2>
<table class="new" style="margin-top:auto;margin-bottom:auto"><tr><th>How a pump is shared today</th><th>What is still missing</th><th class="us">SinchaiSlot</th></tr>
{new("Water sold by the hour", "An hour costs the same under cloud", "You pay for water, one price for your field")}
{new("Water sold by the cubic metre, a mill beside the pump", "An operator decides by hand, and a full day means waiting and hoping", "A yes only if the sun can finish the field. If not, a no at once, while diesel can still be hired")}
{new("First come, first served", f"{pct(p['policies']['C+loads']['half_watered_share']['p50'])} of fields get only part of their water", f"{pct(n['half_watered']['value'])} do, with the same pump, mill and cutter")}
{new("A solar drive that can run a second motor", "Somebody has to stand there and choose", "The plan offers the mill only the sun no field is waiting for")}
{new("A meter with an app", "Needs a smartphone and a network", "A missed call is enough, and the paid plan runs without a network")}
</table>""", note=f"Fields: simulated, {n['sim_scale']['value']} years for each way")

    s(f"""<h2 style="font-size:56px">The same pump, run three ways.</h2>{_table(canon)}
<p class="note">Look at the last row first: the owner gains little against selling by the hour. The farmers gain, because more fields are finished and the price is lower.</p>""",
      note=f"Simulated: {t('sim_scale')}. Middle year shown.")

    s(f"""{art("art-fish.png", "right:-60px;bottom:64px;width:500px")}<h2 style="font-size:56px">Is it the planning, or only the mill? We gave everyone the mill.</h2><div class="tight">{_same(canon)}</div>
<div style="margin-top:auto;margin-bottom:auto;max-width:1180px"><h3>So who buys it first</h3><p style="font-size:29px"><b style="color:var(--ink)">Pumps that belong to a group:</b> farmer producer companies, women's groups, state programmes. What the farmers save stays in the group.<br>
<b style="color:var(--ink)">Owners who water only their own land today.</b> For them every hour sold is new. An owner who sells by the hour already is not our first customer.</p></div>""",
      note="Simulated, the same pumps, villages and weather")

    land = n["land_rule"]
    s(f"""<h2>Before we claimed anything, we checked the simulation on seven real pumps.</h2>
<div class="row" style="margin-top:auto;margin-bottom:auto;gap:70px;align-items:center"><div style="flex:0 0 1060px"><div class="pumps">{_bars(p)}</div>
<p class="small" style="margin-top:18px"><b style="color:var(--leaf-ink)">Green</b>: hours sold in 2017-18, from the sellers' logs. <b style="color:var(--sun-ink)">Yellow</b>: our simulation of the same year.</p></div>
<div style="flex:1"><div class="big l" style="font-size:84px">{p['field_check']['predicted']['mean_error_per_pump'] * 100:.0f}%</div><p>average error per pump, one number fitted to the total. A plain rule by land comes as close ({pct(land['value'])}), so this shows we are not far off, and no more.</p>
<div class="big w" style="font-size:84px;margin-top:24px">{p['policies']['A']['pump_h']['p50']:.0f} h</div><p>a year for a pump that waters only its owner's land. Published for Bihar: {lo} to {hi}. Nothing was fitted to this.</p>
<div class="big" style="font-size:84px;margin-top:24px">{pct(sky['at_least_low'])}</div><p>of {sky['days']} real days in 2026 brought at least the water our forecast gives for a dim day.</p></div></div>""",
      note="Logs: published field study, Chakhaji, Samastipur · 2026: archived forecasts against sunlight seen by satellite")

    s(f"""<h2 style="font-size:56px">What if we are wrong? One doubt at a time.</h2>
<p style="margin-top:14px">The owner's cash in a year. The dark line is our case, about {owner}. On the right, how many fields are finished in time.</p>
{_doubts(p)}""", note="Simulated, one change at a time")

    want = ("Highest voltage", "Working voltage", "Pump motor current", "Air inside")
    checks = [next(x for x in design["checks"] if x["name"].startswith(w)) for w in want]
    s(f"""<h2 style="font-size:56px">One Altivar Solar drive runs the pump, the mill and the cutter, one at a time.</h2>
<div class="row" style="flex:1;gap:60px;margin-top:34px;align-items:center"><div style="flex:0 0 1000px">{_wiring()}</div>
<div style="flex:1"><p style="font-size:29px">It <b style="color:var(--ink)">runs</b> each machine with its own settings, <b style="color:var(--ink)">checks</b> the water meter from its own speed, and
<b style="color:var(--ink)">says</b> what is wrong when it stops.</p>
<table style="margin-top:30px;font-size:25px"><tr><th>Checked in the manual</th><th>Ours</th><th>Limit</th></tr>{"".join(f'<tr><td>{x["name"]}</td><td class="d" style="color:var(--se-ink)">{x["value"]}</td><td>{re.sub(r" (?=[VA]$)", chr(160), x["limit"])}</td></tr>' for x in checks)}</table>
<p class="small" style="margin-top:24px">{cap(t('firmware')) + '.' if 'firmware' in n else ''} No physical drive has been run yet: that is what we ask for.</p></div></div>""",
      note="Altivar Process manual PKR47019.03, pages in docs/schneider/design-pack.md")

    per_ha = lambda k: p["policies"][k]["diesel_l_avoided_per_ha"]["p50"]  # noqa: E731
    most, cap_mm = per_ha("D") * 1.02, c("seasonal_budget_mm")
    hbar = lambda label, v, top, text, colour: f'<div class="hb"><span>{label}</span><em style="width:{v / top * 100:.0f}%;background:{colour}">{text}</em></div>'  # noqa: E731
    s(f"""{art("art-lotus.png", "right:-140px;top:-150px;width:520px")}<h2 style="max-width:1300px">Less diesel, and a limit on the water.</h2>
<div style="margin-top:44px"><h3>Diesel not burned, litres per hectare a year</h3>
{hbar("Pump waters its owner's land only", per_ha("A"), most, f"{per_ha('A'):.0f}", "var(--line)")}{hbar("Sold by the hour", per_ha("B"), most, f"{per_ha('B'):.0f}", "#c8d9a9")}{hbar("SinchaiSlot", per_ha("D"), most, f"{per_ha('D'):.0f}", "var(--leaf)")}
<p style="margin-top:20px">Per pump: {t('diesel_net')}.</p></div>
<div style="margin-top:auto;margin-bottom:auto"><h3>Groundwater, millimetres a year</h3>
{hbar("Drawn by the solar pump", n['groundwater']['value'], cap_mm * 1.02, f"{n['groundwater']['value']:.0f}", "var(--water)")}{hbar("The cap in a safe block, for all pumps", cap_mm, cap_mm * 1.02, f"{cap_mm}", "var(--line)")}
<p style="margin-top:20px">Bookings above the cap are refused, and the cap is lower in a stressed block. The district already draws {pct(c('samastipur_gw_stage_2025'))} of what may be drawn, so our water has to replace diesel water and not come on top.</p></div>""",
      note="Simulated. The cap is our calculation from the Central Ground Water Board's district figures; a village needs its own reading")

    pay = "".join(f'<tr class="{"us" if i == 0 else ""}"><td>{r["what"]}</td><td class="n">{inr(round(r["rs"], -3))}</td><td class="n">{inr(round(r["cash_rs"], -3))}</td><td class="n">{r["years"]:.1f} years</td></tr>'
                  for i, r in enumerate(n["payback"]["rows"]))
    s(f"""<div class="row" style="flex:1;gap:80px"><div style="flex:0 0 520px;display:flex;flex-direction:column;justify-content:center"><h2>What it costs, and when it is paid back.</h2>
<div class="big w" style="margin-top:44px">₹{n['price_solar']['value']:.2f}</div><p>for a cubic metre, {pct(n['price_cheaper']['value'])} less than diesel water in our middle case. Beside the strongest diesel pump the price is the same.</p>
<div class="big l" style="margin-top:34px">{owner}</div><p>a year stays with the owner, after upkeep, a helper and our fee of {t('platform_fee').split(',')[0]}.</p></div>
<div style="flex:1;display:flex;flex-direction:column;justify-content:center"><table class="pay"><tr><th>What is bought</th><th>Price</th><th>Cash a year</th><th>Paid back in</th></tr>{pay}</table>
<p class="small" style="margin-top:26px">Kit {near(p['bom']['total_rs'])}, mill and cutter {near(p['bom']['machines_rs'])}, pipe {near(p['bom']['pipe_rs'])}. Prices found on sale, no supplier's quote yet. Every buyer is counted from the first day.</p>
<p style="margin-top:22px">A family that buys water saves {t('family_saves').split(' for a family')[0]}, against {n['family_saves']['baseline_text']}.</p></div></div>""", note="Simulated, middle year · parts list: docs/schneider/design-pack.md")

    per_pump, parts = _schneider(design)
    installed = c("kusum_standalone_pumps")
    s(f"""{art("art-panel.png", "right:-110px;bottom:70px;width:500px")}<h2>What Schneider Electric gains</h2>
<div class="facts" style="max-width:1420px">
<div class="fact"><div class="big se">{inr(per_pump)}</div><p>of Schneider parts on every pump, at dealers' prices before tax: {parts}.</p></div>
<div class="fact"><div class="big se">{lakh(per_pump * installed / 100)}</div><p>of sales through dealers if one in a hundred of India's {installed / 1e5:.0f} lakh standalone solar pumps changes its drive.</p></div>
<div class="fact"><div class="big se">A reason</div><p>to change. Installed pumps run on many makers' controllers and work. A mill and a cutter on the same panels, and a second count of the water from the drive's own speed, are what the old controller cannot give.</p></div></div>
<div class="honest" style="max-width:1160px"><p><b style="color:var(--ink)">Where we would not start:</b> beside a cheap farm power line. There electric water beats ours.</p></div>""",
      note="Pumps installed: published March 2026")

    e = pilot["expected"]
    hours = f"{round(e['pump_h']['low'], -1):.0f} to {round(e['pump_h']['high'], -1):.0f}"
    s(f"""<div class="row" style="flex:1;gap:70px;align-items:center"><div style="flex:1"><h2>First one pump. Then a fair test on ten.</h2>
<h3 style="margin-top:46px">March to May: one pump, one season</h3><p>One owner in Samastipur and one kit. What the season should show is written down already: {hours} pump hours, {pct(e['finished']['low'])} to {pct(e['finished']['high'])} of fields finished. We publish what it does show.</p>
<h3 style="margin-top:34px">Within a year: ten pumps</h3><p>Every pump changes between our plan and selling by the hour each fortnight, at one price and with the same machines. The chance that ten pumps show the difference: {pct(pilot['chance_when_each_pump_changes_sides']['10'])}. That they show the planning alone: {pct(pilot['chance_for_the_planning_alone']['10'])}.</p>
<h3 style="margin-top:34px">Then: a block</h3><p>Farmer companies and women's groups own the pumps, dealers fit the kit, receipts open the door to loans.</p></div>
<figure style="flex:0 0 680px;margin:-50px -20px -20px 0">{img("pump-board.png", "height:auto")}</figure></div>""", note="The board for the pump house, printed from the app · the whole plan: docs/pilot.md")

    s(f"""{art("scene.png", "right:0;bottom:-40px;width:1920px;opacity:.95")}<h2 style="font-size:78px;max-width:1500px">Give us one pump, and we will show you a season of receipts.</h2>
<p style="margin-top:34px;font-size:33px;color:var(--ink);line-height:1.6"><b>One Altivar Solar kit</b> for the first pump in Samastipur.<br><b>One engineer's review</b> of our design pack before anything is ordered.<br><b>One introduction</b> to a group that already shares solar pumps in Bihar.</p>
<p style="margin-top:30px;font-size:27px;color:var(--ink)">Bhavya Aggarwal (team lead) · Prashant Thakur · Harsh Bhushan Pathak · Dev Prashant<br>
Try it: <a href="https://sinchaislot.prashantthakur.dev/judge">sinchaislot.prashantthakur.dev/judge</a> · Film: <a href="https://youtu.be/C9O-axQyVFM">youtu.be/C9O-axQyVFM</a><br>Code: <a href="https://github.com/Prashant-thakur77/SinchaiSlot">github.com/Prashant-thakur77/SinchaiSlot</a></p>""", cls="sun")

    assert len(slides) <= 15, len(slides)
    f = out_dir / "deck.html"
    f.write_text("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>SinchaiSlot deck</title>"
                 f"<style>{CSS}</style></head><body>{''.join(slides)}</body></html>")
    if missing:
        print("deck: pictures to capture (node apps/web/scripts/deck-shots.mjs):", ", ".join(missing))
    return f
