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
IN = W - 2 * L  # the width between the edges


class Sheet:
    def __init__(self, label: str) -> None:
        heads = "".join(f'<marker id="a{i}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
                        f'<path d="M0 0L10 5L0 10z" fill="{c}"/></marker>' for i, c in (("m", MIST), ("w", WATER_INK), ("s", SUN_INK), ("l", LEAF_INK), ("t", TERRA)))
        self.out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{escape(label)}">',
                    f"<defs>{heads}</defs>", f'<rect width="{W}" height="{H}" fill="{BG}"/><rect width="10" height="{H}" fill="{SUN}"/>']

    def text(self, x: float, y: float, words: str, size: int = 22, fill: str = FOG, weight: int = 400, head: bool = False, anchor: str = "start") -> None:
        family = "'Yatra One',serif" if head else "Mukta,system-ui,sans-serif"
        self.out.append(f'<text x="{x:g}" y="{y:g}" font-family="{family}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(words)}</text>')

    def box(self, x: float, y: float, w: float, h: float, fill: str = CARD, stroke: str = LINE, wide: float = 1.5, r: int = 14) -> None:
        self.out.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{wide}"/>')

    def card(self, x: float, y: float, w: float, h: float, title: str, lines: list[str], colour: str, fill: str = CARD) -> None:
        self.box(x, y, w, h, fill)
        self.out.append(f'<rect x="{x:g}" y="{y + 14:g}" width="6" height="{h - 28:g}" rx="3" fill="{colour}"/>')
        self.text(x + 22, y + 37, title, 27, INK, head=True)
        for i, words in enumerate(lines):
            self.text(x + 22, y + 68 + i * 27, words)

    def named(self, x: float, y: float, w: float, name: str, colour: str = LINE, wide: float = 2, r: int = 12, size: int = 22) -> None:
        """A small box with one name in the middle."""
        self.box(x, y, w, 58, CARD, colour, wide, r)
        self.text(x + w / 2, y + 37, name, size, INK, 600, anchor="middle")

    def line(self, points: list[tuple[float, float]], colour: str = MIST, wide: float = 3, end: str = "", start: str = "") -> None:
        marks = (f' marker-end="url(#a{end})"' if end else "") + (f' marker-start="url(#a{start})"' if start else "")
        self.out.append(f'<polyline points="{" ".join(f"{a:g},{b:g}" for a, b in points)}" fill="none" stroke="{colour}" stroke-width="{wide}" stroke-linejoin="round"{marks}/>')


def people(s: Sheet) -> None:
    """Farmer, operator, owner and us, with the money between them."""
    y, w, gap = 92, 246, 180
    who = [("Farmer", "rings and hangs up", WATER), ("Saur Mitra", "runs the pump", SUN), ("Owner or group", "keeps what is left", LEAF), ("SinchaiSlot", "answers and plans", WATER_INK)]
    pays = [f"₹{C.get('sinchaislot_tariff_rs_per_m3'):.2f} a m³", "the rest", f"₹{C.get('platform_fee_rs_per_month')} a month"]
    for i, (name, words, colour) in enumerate(who):
        x = L + i * (w + gap)
        s.card(x, y, w, 82, name, [words], colour)
        if i < len(pays):
            s.line([(x + w + 8, y + 52), (x + w + gap - 8, y + 52)], LEAF_INK, 4, end="l")
            s.text(x + w + gap / 2, y + 38, pays[i], 22, LEAF_INK, 600, anchor="middle")


def server(s: Sheet) -> None:
    y, gap = 198, 16
    w = (IN - 3 * gap) / 4
    s.box(L - 18, y, IN + 36, 176, SAND, r=20)
    s.text(L, y + 34, "On a server", 24, INK, 600)
    s.text(W - L, y + 34, "A language model may choose words. It cannot start a motor or take money.", 21, anchor="end")
    parts = [("Saathi", ["calls back with a time and a", "price, or says no at once"], WATER), ("Day plan", ["from sun and crop,", "new at every cloud"], SUN),
             ("Groundwater limit", ["nothing can be booked", "above it"], WATER_INK), ("Receipts", ["one for every run;", "a changed one shows"], LEAF)]
    for i, (name, lines, colour) in enumerate(parts):
        s.card(L + i * (w + gap), y + 50, w, 112, name, lines, colour)
    y = 378
    s.line([(300, y + 4), (300, y + 52)], SUN_INK, 4, end="s")
    s.text(320, y + 36, "signed plan and codes", 22, SUN_INK, 600)
    s.text(W / 2, y + 36, "No network? Paid water still runs.", 24, INK, 600, anchor="middle")
    s.line([(1290, y + 52), (1290, y + 4)], WATER_INK, 4, end="w")
    s.text(1310, y + 36, "readings and receipts", 22, WATER_INK, 600)


def step_one(s: Sheet, x: float, y: float, w: float, h: float) -> None:
    """Our box beside the controller that hangs there already."""
    s.box(x, y, w, h, CARD, SUN, 3, 20)
    s.text(x + 22, y + 40, "Step one: the old controller stays", 29, INK, head=True)
    s.text(x + w - 22, y + 40, "from 2027", 22, MIST, anchor="end")
    s.card(x + 22, y + 66, 264, 130, "Our box", ["keeps plan and codes,", "stops a dry pump"], SUN, BG)
    wall = x + 598
    s.box(wall - 124, y + 66, 248, 104, BG, INK, 2.5)
    s.text(wall, y + 110, "Controller", 26, INK, 600, anchor="middle")
    s.text(wall, y + 142, "on the wall, any maker", 21, MIST, anchor="middle")
    s.line([(x + 294, y + 118), (wall - 132, y + 118)], TERRA, 4, end="t")
    s.text((x + 286 + wall - 124) / 2, y + 104, "may run", 22, TERRA, 600, anchor="middle")
    s.line([(wall, y + 170), (wall, y + 226)], INK, 4)
    s.named(wall - 76, y + 226, 152, "Pump", WATER, 3, 29, 24)
    s.line([(wall - 76, y + 255), (x + 478, y + 255)], WATER, 5)
    s.named(x + 306, y + 226, 172, "Water meter")
    s.line([(x + 306, y + 255), (x + 224, y + 255), (x + 224, y + 204)], end="m")
    s.named(x + 22, y + 226, 150, "Power meter")
    s.line([(x + 97, y + 226), (x + 97, y + 204)], end="m")
    s.text(x + 22, y + h - 30, "The red button opens the stop wire.", 22, TERRA, 600)


def step_two(s: Sheet, x: float, y: float, w: float, h: float) -> None:
    """The Altivar Solar drive with three motors."""
    s.box(x, y, w, h, CARD, SE, 4, 20)
    s.text(x + 22, y + 40, "Step two: one drive, three machines", 29, INK, head=True)
    s.text(x + w - 22, y + 40, "bench test 2027", 22, MIST, anchor="end")
    s.card(x + 22, y + 66, 196, 104, "Our box", ["picks the motor"], SUN, BG)
    s.named(x + 22, y + 240, 196, "Water meter")
    s.line([(x + 120, y + 240), (x + 120, y + 178)], end="m")
    drive = x + 429
    s.box(drive - 111, y + 66, 222, 132, BG, SE, 5)
    s.text(drive, y + 100, "Schneider Electric", 20, SE_INK, 600, anchor="middle")
    s.text(drive, y + 136, "Altivar Solar", 29, INK, head=True, anchor="middle")
    s.text(drive, y + 168, "counts water too", 21, anchor="middle")
    s.line([(x + 226, y + 118), (drive - 119, y + 118)], end="m", start="m")
    s.text(x + 268, y + 104, "Modbus", 20, FOG, 600, anchor="middle")
    s.named(drive - 111, y + 240, 222, "Panels, 5 kWp", SUN, 2.5)
    s.line([(drive, y + 240), (drive, y + 206)], SUN_INK, 4, end="s")
    rail = x + 572
    s.line([(drive + 111, y + 132), (rail, y + 132)], SE, 5)
    s.line([(rail, y + 94), (rail, y + 254)], SE, 5)
    for i, (name, colour) in enumerate((("Pump", WATER), ("Mill", SUN), ("Cutter", CHAFF))):
        s.line([(rail, y + 94 + i * 80), (rail + 32, y + 94 + i * 80)], SE, 5)
        s.named(rail + 32, y + 65 + i * 80, 150, name, colour, 3, 29, 24)
    s.text(x + w - 22, y + 318, "never two at once", 22, SE_INK, 600, anchor="end")
    s.text(x + 22, y + h - 30, "The red button cuts the drive's own safe stop.", 22, TERRA, 600)


def render() -> str:
    s = Sheet("How SinchaiSlot fits together: who pays whom, the software on a server, and at the pump first a box beside the old controller, later an Altivar Solar drive with three motors")
    s.text(L, 62, "The software plans. The box at the pump decides.", 42, INK, head=True)
    people(s)
    server(s)
    y, h = 440, 372
    step_one(s, L - 18, y, 744, h)
    step_two(s, W - L + 18 - 776, y, 776, h)
    s.text(L, 846, "Running today:", 22, LEAF_INK, 600)
    s.text(L + 152, 846, "all the software, on real sun data, and the box's own firmware in an emulator.")
    s.text(L, 878, "Simulated:", 22, TERRA, 600)
    s.text(L + 152, 878, "the drive, the motors, the phone line and the farmers. Nothing stands in a village yet.")
    s.out.append("</svg>")
    return "\n".join(s.out) + "\n"
