"""docs/architecture.svg: who pays whom, what runs on the server, and what stands at the pump in step one and in step two.

`make publish` writes it; the picture for the README and the slides is made with
`node apps/web/scripts/svg-png.mjs docs/architecture.svg docs/architecture.png`."""

from __future__ import annotations

from html import escape

from sinchai_schemas import constants as C

W, H = 1600, 900
INK, FOG, MIST, LINE, CARD, SAND, BG = "#2b2a1b", "#443d2b", "#6a6149", "#d9caa8", "#fffcf4", "#f3e9d2", "#fbf5e7"
SUN, SUN_INK, WATER, WATER_INK, LEAF, LEAF_INK = "#eba63a", "#8f5200", "#68aebf", "#1d6478", "#7fa65a", "#3d6a2c"
SE, SE_INK, TERRA, CHAFF = "#3dcd58", "#17702c", "#cf6a43", "#b98350"
L = 44  # left edge


class Sheet:
    def __init__(self, label: str) -> None:
        heads = "".join(f'<marker id="a{i}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
                        f'<path d="M0 0L10 5L0 10z" fill="{c}"/></marker>' for i, c in (("m", MIST), ("w", WATER_INK), ("s", SUN_INK), ("l", LEAF_INK), ("t", TERRA)))
        self.out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{escape(label)}">',
                    f"<defs>{heads}</defs>", f'<rect width="{W}" height="{H}" fill="{BG}"/><rect width="10" height="{H}" fill="{SUN}"/>']

    def text(self, x: float, y: float, words: str, size: int = 20, fill: str = FOG, weight: int = 400, head: bool = False, anchor: str = "start") -> None:
        family = "'Yatra One',serif" if head else "Mukta,system-ui,sans-serif"
        self.out.append(f'<text x="{x:g}" y="{y:g}" font-family="{family}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(words)}</text>')

    def box(self, x: float, y: float, w: float, h: float, fill: str = CARD, stroke: str = LINE, wide: float = 1.5, r: int = 14) -> None:
        self.out.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{wide}"/>')

    def card(self, x: float, y: float, w: float, h: float, title: str, lines: list[str], colour: str, fill: str = CARD) -> None:
        self.box(x, y, w, h, fill)
        self.out.append(f'<rect x="{x:g}" y="{y + 14:g}" width="6" height="{h - 28:g}" rx="3" fill="{colour}"/>')
        self.text(x + 20, y + 32, title, 24, INK, head=True)
        for i, words in enumerate(lines):
            self.text(x + 20, y + 60 + i * 25, words, 19)

    def line(self, points: list[tuple[float, float]], colour: str = MIST, wide: float = 3, end: str = "", start: str = "") -> None:
        marks = (f' marker-end="url(#a{end})"' if end else "") + (f' marker-start="url(#a{start})"' if start else "")
        self.out.append(f'<polyline points="{" ".join(f"{a:g},{b:g}" for a, b in points)}" fill="none" stroke="{colour}" stroke-width="{wide}" stroke-linejoin="round"{marks}/>')


def people(s: Sheet) -> None:
    """Farmer, operator, owner and us, with the money between them."""
    y, w, h, gap = 92, 262, 88, 156
    share = C.get("saur_mitra_revenue_share")
    who = [("Farmer", ["missed call, no smartphone", "one price for the field"], WATER), ("Saur Mitra", ["opens the valve, takes cash", f"if hired: {share * 100:.0f}% of the sales"], SUN),
           ("Owner or group", ["pays the upkeep", "keeps what is left"], LEAF), ("SinchaiSlot", ["phone line, plan, receipts", "a call when a cloud comes"], WATER_INK)]
    pays = [f"₹{C.get('sinchaislot_tariff_rs_per_m3'):.2f} a m³", "the rest", f"₹{C.get('platform_fee_rs_per_month')} a month"]
    for i, (name, lines, colour) in enumerate(who):
        x = L + i * (w + gap)
        s.box(x, y, w, h)
        s.out.append(f'<rect x="{x}" y="{y + 12}" width="6" height="{h - 24}" rx="3" fill="{colour}"/>')
        s.text(x + 20, y + 29, name, 24, INK, head=True)
        for k, words in enumerate(lines):
            s.text(x + 20, y + 53 + k * 23, words, 18)
        if i < len(pays):
            s.line([(x + w + 8, y + 56), (x + w + gap - 8, y + 56)], LEAF_INK, 4, end="l")
            s.text(x + w + gap / 2, y + 42, pays[i], 20, LEAF_INK, 600, anchor="middle")
            if i == 0:
                s.text(x + w + gap / 2, y + 82, "money", 17, MIST, anchor="middle")


def server(s: Sheet) -> None:
    y, gap = 208, 16
    s.box(L - 18, y, W - 2 * L + 36, 196, SAND, LINE, 1.5, 20)
    s.text(L, y + 30, "On a server", 21, INK, 600)
    s.text(W - L, y + 30, "A language model may choose words. It cannot start a motor or take money.", 19, MIST, anchor="end")
    w = (W - 2 * L - 3 * gap) / 4
    cards = [("Saathi answers", ["Works out the water the crop needs", "(FAO-56), offers a time and a price,", "books only on a clear yes."], WATER),
             ("Surya Planner", ["Sun forecast from three weather", "models. Says yes only when the sun", "can finish the field in time."], SUN),
             ("Jal Prahari", ["Groundwater limit for the season,", "from the block's own figures.", "Nothing can be booked above it."], WATER_INK),
             ("Rasid", ["One receipt for every run, chained,", "so that a changed receipt shows.", "Accounts and audit."], LEAF)]
    for i, (title, lines, colour) in enumerate(cards):
        s.card(L + i * (w + gap), y + 44, w, 136, title, lines, colour)
    s.line([(300, y + 202), (300, y + 246)], SUN_INK, 4, end="s")
    s.text(318, y + 231, "Signed day plan and codes", 20, SUN_INK, 600)
    s.text(W / 2 + 118, y + 231, "MQTT over 4G. If it drops, paid water still runs, the receipt comes later.", 19, MIST, anchor="middle")
    s.line([(1290, y + 246), (1290, y + 202)], WATER_INK, 4, end="w")
    s.text(1308, y + 231, "Readings and receipts", 20, WATER_INK, 600)


def step_one(s: Sheet, x: float, y: float, w: float, h: float) -> None:
    """Our box beside whatever controller hangs on the wall."""
    s.box(x, y, w, h, CARD, SUN, 3, 20)
    s.text(x + 22, y + 36, "Step one: the old controller stays", 25, INK, head=True)
    s.text(x + w - 22, y + 36, "the first pumps, from 2027", 18, MIST, anchor="end")
    s.card(x + 22, y + 56, 290, 140, "Our box (ESP32)", ["keeps the plan and the codes", "counts the water", "stops for a dry well"], SUN, BG)
    s.box(x + 446, y + 56, 262, 92, BG, INK, 2)
    s.text(x + 577, y + 96, "Controller on the wall", 21, INK, 600, anchor="middle")
    s.text(x + 577, y + 124, "any maker", 18, MIST, anchor="middle")
    s.line([(x + 316, y + 102), (x + 440, y + 102)], TERRA, 4, end="t")
    s.text(x + 379, y + 90, "may run", 19, TERRA, 600, anchor="middle")
    s.text(x + 379, y + 126, "relay in its", 17, MIST, anchor="middle")
    s.text(x + 379, y + 146, "stop input", 17, MIST, anchor="middle")
    s.box(x + 22, y + 236, 170, 62, BG)
    s.text(x + 107, y + 262, "Panels, 5 kWp", 20, INK, 600, anchor="middle")
    s.text(x + 107, y + 285, "isolator, padlock", 17, MIST, anchor="middle")
    s.box(x + 236, y + 236, 164, 62, BG)
    s.text(x + 318, y + 262, "Energy meter", 19, INK, 600, anchor="middle")
    s.text(x + 318, y + 285, "does it run?", 17, MIST, anchor="middle")
    s.line([(x + 192, y + 267), (x + 230, y + 267)], SUN_INK, 4, end="s")
    s.line([(x + 400, y + 267), (x + 500, y + 267), (x + 500, y + 154)], SUN_INK, 4, end="s")
    s.line([(x + 270, y + 232), (x + 270, y + 202)], MIST, 3, end="m")
    s.out.append(f'<circle cx="{x + 668}" cy="{y + 250}" r="11" fill="{WATER}"/>')
    s.line([(x + 668, y + 148), (x + 668, y + 234)], INK, 4)
    s.text(x + 648, y + 256, "Pump", 21, INK, 600, anchor="end")
    s.text(x + 708, y + 290, "water meter on the pipe", 18, FOG, anchor="end")


def step_two(s: Sheet, x: float, y: float, w: float, h: float) -> None:
    """The Altivar Solar in place of the old controller, with three motors behind it."""
    s.box(x, y, w, h, CARD, SE, 4, 20)
    s.text(x + 22, y + 36, "Step two: one Altivar Solar, three motors", 25, INK, head=True)
    s.text(x + w - 22, y + 36, "on a bench in 2027", 18, MIST, anchor="end")
    s.card(x + 22, y + 56, 222, 140, "The same box", ["starts, stops and", "picks the motor, one", "at a time"], SUN, BG)
    s.box(x + 366, y + 56, 218, 164, BG, SE, 4)
    s.text(x + 384, y + 82, "Schneider Electric", 17, SE_INK, 600)
    s.text(x + 384, y + 112, "Altivar Solar", 25, INK, head=True)
    for i, words in enumerate(("best point of the panels", "its speed checks the meter", "stops if the box is silent")):
        s.text(x + 384, y + 142 + i * 25, words, 17)
    s.line([(x + 250, y + 118), (x + 360, y + 118)], MIST, 3, end="m", start="m")
    s.text(x + 305, y + 106, "Modbus", 18, FOG, 600, anchor="middle")
    s.line([(x + 584, y + 134), (x + 604, y + 134)], SE, 5)
    s.line([(x + 604, y + 84), (x + 604, y + 200)], SE, 5)
    for i, (k, name, colour) in enumerate((("K1", "Pump", WATER), ("K2", "Mill", SUN), ("K3", "Cutter", CHAFF))):
        at = y + 84 + i * 58
        s.line([(x + 604, at), (x + 620, at)], SE, 5)
        s.box(x + 620, at - 18, 42, 36, CARD, INK, 2, 8)
        s.text(x + 641, at + 6, k, 17, INK, 600, anchor="middle")
        s.text(x + 670, at + 6, name, 20, INK, 600)
        s.out.append(f'<rect x="{x + 670}" y="{at + 12}" width="46" height="4" rx="2" fill="{colour}"/>')
    s.box(x + 22, y + 236, 170, 62, BG)
    s.text(x + 107, y + 274, "Panels, 5 kWp", 20, INK, 600, anchor="middle")
    s.box(x + 232, y + 236, 200, 62, BG)
    s.text(x + 332, y + 274, "Isolator, fuses, surge", 18, INK, 600, anchor="middle")
    s.line([(x + 192, y + 267), (x + 226, y + 267)], SUN_INK, 4, end="s")
    s.line([(x + 432, y + 267), (x + 475, y + 267), (x + 475, y + 226)], SUN_INK, 4, end="s")
    s.text(x + w - 22, y + 262, "K1 to K3 locked by wire:", 18, FOG, 600, anchor="end")
    s.text(x + w - 22, y + 286, "never two are closed", 18, FOG, 600, anchor="end")


def render() -> str:
    s = Sheet("How SinchaiSlot fits together: who pays whom, the software on a server, and at the pump first a box beside the old controller, later an Altivar Solar drive with three motors")
    s.text(L, 58, "The software plans. The box at the pump decides.", 40, INK, head=True)
    s.text(W - L, 58, "Everything below the server works without a network.", 21, SUN_INK, 600, anchor="end")
    people(s)
    server(s)
    y, w, h = 460, 746, 348
    step_one(s, L - 18, y, w, h)
    step_two(s, W - L + 18 - w, y, w, h)
    s.text(L + 4, y + h - 16, "The red button opens the stop wire. The pump stays off until a reset.", 18, TERRA, 600)
    s.text(W - L + 40 - w, y + h - 16, "The red button cuts the drive's STO input. Mill and cutter start only after a horn.", 18, TERRA, 600)
    s.text(L, 846, "Running today:", 19, LEAF_INK, 600)
    s.text(L + 136, 846, "everything on the server, on real sun data, and the box's own firmware in an ESP32 emulator, for both steps.", 19)
    s.text(L, 874, "Simulated:", 19, TERRA, 600)
    s.text(L + 136, 874, "the drive, the motors, the phone line and the farmers. Nothing has been fitted in a village yet.", 19)
    s.out.append("</svg>")
    return "\n".join(s.out) + "\n"
