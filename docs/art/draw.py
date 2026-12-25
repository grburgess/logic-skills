# /// script
# dependencies = ["fonttools", "uharfbuzz"]
# ///
"""Draw the README artwork: uv run docs/art/draw.py

Text becomes outlines, because GitHub shows an SVG without loading its fonts.
Colours mean who acts: EMBER the user, BRASS the advisers, STEEL the scripts. Only the user's own decisions
get the strong accent. On the record the same three inks run warm to cool, low to high: bass, mids, highs.
"""
import json, math, urllib.request
from html import escape
from pathlib import Path
import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

HERE = Path(__file__).parent
SONG = json.loads((HERE / "song.json").read_text())
GROUND, PANEL, RULE, HAZE, IVORY = "#0F1217", "#161B22", "#2B323C", "#8E95A1", "#ECE5D8"
EMBER, BRASS, STEEL = "#EE5D40", "#D5A75E", "#87A8BE"
W = 1200

CACHE = Path.home() / "Library/Caches/logic-skills-fonts"
FONTS = {
    "display": ("bigshoulders/BigShoulders%5Bopsz,wght%5D.ttf", dict(opsz=72, wght=800)),
    "head": ("hankengrotesk/HankenGrotesk%5Bwght%5D.ttf", dict(wght=600)),
    "body": ("hankengrotesk/HankenGrotesk%5Bwght%5D.ttf", dict(wght=400)),
    "mono": ("splinesansmono/SplineSansMono%5Bwght%5D.ttf", dict(wght=500)),
}


class Face:
    def __init__(self, source, axes):
        CACHE.mkdir(parents=True, exist_ok=True)
        path = CACHE / source.split("/")[-1]
        if not path.exists():
            urllib.request.urlretrieve(f"https://raw.githubusercontent.com/google/fonts/main/ofl/{source}", path)
        cut = CACHE / ("-".join(f"{k}{v}" for k, v in axes.items()) + "-" + source.split("/")[0] + ".ttf")
        if not cut.exists():
            instantiateVariableFont(TTFont(path), axes).save(cut)
        self.tt = TTFont(cut)
        self.glyphs, self.names = self.tt.getGlyphSet(), self.tt.getGlyphOrder()
        self.upem = self.tt["head"].unitsPerEm
        self.hb = hb.Font(hb.Face(cut.read_bytes()))

    def shape(self, s):
        buf = hb.Buffer(); buf.add_str(s); buf.guess_segment_properties()
        hb.shape(self.hb, buf)
        return list(zip(buf.glyph_infos, buf.glyph_positions))

    def width(self, s, size, track=0):
        glyphs = self.shape(s)
        return sum(p.x_advance for _, p in glyphs) * size / self.upem + track * size * (len(glyphs) - 1)

    def path(self, s, x, y, size, track=0):
        k, pen = size / self.upem, SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.1f}".removesuffix(".0"))
        for info, pos in self.shape(s):
            name = self.names[info.codepoint]
            self.glyphs[name].draw(TransformPen(pen, (k, 0, 0, -k, x + pos.x_offset * k, y - pos.y_offset * k)))
            x += pos.x_advance * k + track * size
        return pen.getCommands()


FACE = {name: Face(*spec) for name, spec in FONTS.items()}


def text(s, x, y, size=20, face="body", anchor="start", fill=IVORY, track=0):
    x -= {"start": 0, "middle": .5, "end": 1}[anchor] * FACE[face].width(s, size, track)
    return f'<path fill="{fill}" d="{FACE[face].path(s, x, y, size, track)}"/>'


def lines(rows, x, y, size=20, face="body", anchor="start", fill=IVORY, lead=1.32):
    return "".join(text(r, x, y + i * size * lead, size, face, anchor, fill) for i, r in enumerate(rows))


def label(s, x, y, fill=HAZE, anchor="start", size=14):
    """Small engraved caps, as on a console: connectors, eyebrows, legends."""
    return text(s.upper(), x, y, size, "mono", anchor, fill, .09)


def disc(x, y, r, fill, extra=""):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" {extra}/>'


def stroke(d, colour=HAZE, width=1.6, extra="", cap="round"):
    return f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linecap="{cap}" stroke-linejoin="round" {extra}/>'


def arrow(x, y, angle, colour=HAZE, size=9):
    a = math.radians(angle)
    ends = [(x - size * math.cos(a + t), y - size * math.sin(a + t)) for t in (.55, -.55)]
    return stroke(f"M{ends[0][0]:.1f} {ends[0][1]:.1f}L{x:.1f} {y:.1f}L{ends[1][0]:.1f} {ends[1][1]:.1f}", colour)


def node(x, y, colour, r=10):
    """A step on a line. The user's own steps carry a halo: they are the only ones that decide anything."""
    halo = f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 9}" fill="none" stroke="{colour}" stroke-width="1.4" opacity=".55"/>' if colour == EMBER else ""
    return halo + disc(x, y, r, colour, f'stroke="{GROUND}" stroke-width="6" paint-order="stroke"')


def legend(x, y):
    out = ""
    for colour, name in ((EMBER, "You"), (BRASS, "The advisers"), (STEEL, "The scripts")):
        out += disc(x + 5, y - 4.5, 5, colour) + label(name, x + 18, y)
        x += 18 + FACE["mono"].width(name.upper(), 14, .09) + 30
    return out


def heading(title, sub=None):
    out = text(title, 52, 92, 58, "display")
    return out + (text(sub, 54, 130, 19, fill=HAZE) if sub else "")


def save(name, height, alt, body, glow=(600, 0, 900)):
    gx, gy, gr = glow
    (HERE / f"{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img" aria-label="{escape(alt)}">'
        f"<title>{escape(alt)}</title>"
        "<style>@media(prefers-reduced-motion:reduce){.moves{display:none}}</style>"
        f'<defs><clipPath id="page"><rect width="{W}" height="{height}" rx="16"/></clipPath>'
        f'<radialGradient id="glow" gradientUnits="userSpaceOnUse" cx="{gx}" cy="{gy}" r="{gr}">'
        f'<stop offset="0" stop-color="#1C222C"/><stop offset="1" stop-color="{GROUND}"/></radialGradient></defs>'
        f'<g clip-path="url(#page)"><rect width="{W}" height="{height}" fill="url(#glow)"/>{body}</g></svg>')


# ---- the record: the song wound from the rim to the centre -------------------------------------------------------

def groove(band, cx, cy, r_out, r_in, turns, reach, lane=0):
    """One ribbon along the spiral, as wide as the band is loud at that moment. Each band keeps its own lane of the groove."""
    env, n = SONG[band], len(SONG[band])
    pitch, outer, inner = (r_out - r_in) / turns, [], []
    for i, v in enumerate(env):
        t = i / (n - 1)
        a, r = -math.pi / 2 + 2 * math.pi * turns * t, r_out - (r_out - r_in) * t - lane * pitch / 3
        w = pitch * (.02 + reach * min(v, 1.15) ** .8)
        outer.append((cx + (r + w) * math.cos(a), cy + (r + w) * math.sin(a)))
        inner.append((cx + (r - w) * math.cos(a), cy + (r - w) * math.sin(a)))
    points = outer + inner[::-1]
    d, (px, py) = f"M{points[0][0]:.1f} {points[0][1]:.1f}l", (round(points[0][0], 1), round(points[0][1], 1))
    for x, y in points[1:]:
        x, y = round(x, 1), round(y, 1)
        d += f"{x - px:.1f} {y - py:.1f} "
        px, py = x, y
    return d + "z"


def cover():
    cx, cy, h = 905, 330, 660
    body = disc(cx, cy, 438, "#12161C", f'stroke="{RULE}" stroke-width="1"')
    for lane, (band, colour) in enumerate((("low", EMBER), ("mid", BRASS), ("high", STEEL))):
        body += f'<path fill="{colour}" d="{groove(band, cx, cy, 415, 92, 16, .1, lane)}"/>'
    # a white-label test pressing: the copy an artist approves before anything is released
    body += disc(cx, cy, 74, IVORY) + f'<circle cx="{cx}" cy="{cy}" r="64" fill="none" stroke="{GROUND}" stroke-width=".8" opacity=".35"/>'
    body += text("TEST PRESSING", cx, cy - 24, 9.5, "mono", "middle", GROUND, .12)
    body += text("SIDE A", cx, cy + 34, 9.5, "mono", "middle", GROUND, .12)
    body += disc(cx, cy, 6, GROUND)
    body += text("logic", 48, 196, 200, "display") + text("skills", 48, 364, 200, "display")
    body += lines(["Mix and master your songs", "in Logic Pro, with three advisers", "and your ears deciding."], 54, 424, 25, "head")
    body += lines(["Drawn from a real master, rim to centre,", "one turn every 16 seconds."], 54, 552, 17, fill=HAZE)
    x = 54
    for colour, name in ((EMBER, "Bass"), (BRASS, "Mids"), (STEEL, "Highs")):
        body += stroke(f"M{x} 613H{x + 22}", colour, 4) + label(name, x + 32, 618)
        x += 32 + FACE["mono"].width(name.upper(), 14, .09) + 30
    save("cover", h, "logic-skills. A record drawn from the real loudness of a song in three inks: "
                     "bass, mids and highs.", body, glow=(cx, cy, 560))


# ---- the loop: one song all the way round ------------------------------------------------------------------------

def loop():
    h, left, right, top, bottom = 780, 200, 1000, 260, 600
    r = (bottom - top) / 2
    track = f"M{left} {top}H{right}A{r} {r} 0 0 1 {right} {bottom}H{left}A{r} {r} 0 0 1 {left} {top}Z"
    body = heading("One song, all the way round") + legend(54, 134)
    body += stroke(track, RULE, 2)
    mix = [(EMBER, "Copy", ["the project"]), (STEEL, "Bounce", ["and measure"]), (BRASS, "Advise", ["on the balance"]),
           (EMBER, "Approve", ["after a listen"]), (STEEL, "Change", ["in Logic"]), (EMBER, "Pick blind", ["old or new"])]
    master = [(STEEL, "Check", ["the mix file"]), (STEEL, "Copy", ["master session"]), (BRASS, "Advise", ["producer only"]),
              (EMBER, "Approve", ["the plan"]), (STEEL, "Process", ["stage by stage"]), (EMBER, "Pick blind", ["on or off"])]
    step = (right - left) / 5
    # the two inner repeats
    a, b = left + 2 * step, left + 5 * step - 8
    body += stroke(f"M{b} {top + 34}C{b - 30} {top + 92} {a + 40} {top + 92} {a + 3} {top + 36}") + arrow(a + 3, top + 36, 238)
    body += label("up to 3 rounds", (a + b) / 2, top + 104, anchor="middle")
    a, b = right - 4 * step, right - 5 * step + 8
    body += stroke(f"M{b} {bottom - 34}C{b + 22} {bottom - 76} {a - 22} {bottom - 76} {a - 4} {bottom - 36}") + arrow(a - 4, bottom - 36, 62)
    body += label("each stage", (a + b) / 2, bottom - 82, anchor="middle")
    signal = disc(0, 0, 11, IVORY, 'opacity=".12"') + disc(0, 0, 4, IVORY)
    body += f'<g class="moves">{signal}<animateMotion dur="16s" repeatCount="indefinite" path="{track}"/></g>'
    for i, (colour, head, rest) in enumerate(mix):
        x = left + i * step
        body += node(x, top, colour) + text(head, x, top - 62, 21, "head", "middle") + lines(rest, x, top - 39, 17, anchor="middle", fill=HAZE)
    for i, (colour, head, rest) in enumerate(master):
        x = right - i * step
        body += node(x, bottom, colour) + text(head, x, bottom + 56, 21, "head", "middle") + lines(rest, x, bottom + 79, 17, anchor="middle", fill=HAZE)
    body += text("mix", 372, 452, 84, "display", "middle", "#444D5A") + text("master", 700, 540, 84, "display", "middle", "#444D5A")
    # the two ends
    body += lines(["Stereo", "WAV"], right + r - 28, 418, 20, "head", "end")
    body += lines(["Your choices go", "in the notebooks", "for the next song"], left - r + 32, 404, 17, fill=HAZE)
    body += arrow(right + r, 436, 90, IVORY, 8) + arrow(left - r, 424, 270, IVORY, 8)
    body += text("A faulty mix goes back to the mix session. It is never repaired on the master.", 600, 742, 18, anchor="middle", fill=HAZE)
    save("loop", h, "The mix runs from copying the project to a blind pick, for up to three rounds. The stereo WAV goes to the "
                    "master, stage by stage. Your choices go in the notebooks for the next song.", body)


# ---- the advisers: three records ---------------------------------------------------------------------------------

def rings(x, y, radii, wobble=0.0):
    out = ""
    for k, r in enumerate(radii):
        points = []
        for i in range(181):
            a = 2 * math.pi * i / 180
            rr = r + wobble * r / 100 * (math.sin(7 * a + k * .9) + .6 * math.sin(17 * a - k * 1.7) + .5 * math.sin(3 * a + k))
            points.append(f"{x + rr * math.cos(a):.1f} {y + rr * math.sin(a):.1f}")
        out += stroke("M" + "L".join(points) + "Z", IVORY, 1.1, 'opacity=".42"')
    return out


def advisers():
    h, y, r = 830, 340, 128
    body = heading("Three advisers, one plan", "None of them can hear. They get the measurements and your words, and each keeps to one job.")
    people = [
        (200, "The producer", ["What the song needs,", "and what can go"], "every mix and master", [118, 40], 0),
        (600, "The engineer", ["Exact moves: faders, pans,", "mutes and named fixes"], "every mix", range(38, 125, 8), 0),
        (1000, "The consultant", ["Feeling, sound design", "and odd experiments"], "only when you ask", range(40, 122, 14), 5),
    ]
    for x, name, job, when, radii, wobble in people:
        body += disc(x, y, r, PANEL, f'stroke="{RULE}" stroke-width="1"') + rings(x, y, radii, wobble)
        body += disc(x, y, 26, BRASS) + disc(x, y, 4, GROUND)
        body += text(name, x, 508, 25, "head", "middle") + lines(job, x, 538, 18, anchor="middle", fill=HAZE)
        body += label(when, x, 596, BRASS, "middle")
    body += stroke(f"M{200 + r + 16} {y}H{600 - r - 18}") + arrow(600 - r - 16, y, 0)
    body += label("notes", 400, y - 14, anchor="middle")
    body += stroke(f"M{1000 - r - 16} {y}H{600 + r + 18}", HAZE, 1.6, 'stroke-dasharray="1 7"') + label("ideas", 800, y - 14, anchor="middle")
    body += stroke("M200 620V640Q200 660 220 660H980Q1000 660 1000 640V620") + stroke("M600 620V692") + arrow(600, 694, 90)
    body += f'<rect x="330" y="706" width="540" height="84" rx="12" fill="{EMBER}"/>'
    body += text("One plan, yours to approve", 600, 743, 25, "head", "middle", GROUND)
    body += text("Where they disagree, you get the choice", 600, 770, 18, anchor="middle", fill="#3B1810")
    save("advisers", h, "The producer says what the song needs, the engineer turns that into exact moves, the consultant adds "
                        "ideas when asked. Their notes become one plan that you approve.", body)


# ---- one change: what stands between a plan and your project -----------------------------------------------------

def change():
    h, y = 640, 300
    body = heading("How one change gets into Logic") + legend(54, 134)
    xs = [120, 360, 600, 840, 1080]
    body += stroke(f"M{xs[0]} {y}H{xs[-1]}", STEEL, 2)
    steps = [("Approved", ["You said yes to", "this exact move"]), ("Right project?", ["Only the working copy", "may be open"]),
             ("Old value read", ["It is saved before", "anything moves"]), ("Changed", ["Then read back:", "did it land?"]),
             ("Logged", ["Before and after,", "so it can be undone"])]
    for i in range(4):
        body += arrow((xs[i] + xs[i + 1]) / 2 + 4, y, 0, STEEL, 8)
    for i, (x, (head, rest)) in enumerate(zip(xs, steps)):
        body += node(x, y, EMBER if i == 0 else STEEL, 12)
        body += text(head, x, y + 62, 22, "head", "middle") + lines(rest, x, y + 88, 18, anchor="middle", fill=HAZE)
        if i in (1, 2, 3):
            body += stroke(f"M{x} {y + 130}V{y + 192}") + arrow(x, y + 194, 90)
            body += label("no", x + 12, y + 168)
    body += stroke(f"M{xs[4]} {y - 34}V{y - 70}Q{xs[4]} {y - 90} {xs[4] - 20} {y - 90}H{xs[2] + 20}Q{xs[2]} {y - 90} {xs[2]} {y - 70}V{y - 36}")
    body += arrow(xs[2], y - 34, 90) + label("undo puts the old value back", 840, y - 104, anchor="middle")
    body += f'<rect x="230" y="506" width="740" height="80" rx="12" fill="#1E1517" stroke="{EMBER}" stroke-width="1.5"/>'
    body += text("It stops and asks you", 600, 541, 24, "head", "middle") + text("Nothing is guessed, and no save prompt is ever answered for you", 600, 567, 18, anchor="middle", fill=HAZE)
    save("change", h, "An approved change is made only if the working copy is the only open project and the old value can be "
                      "read. It is read back and logged so it can be undone. Otherwise it stops and asks you.", body)


# ---- the master chain: the real mix goes in, the real master comes out -------------------------------------------

def wave(values, x, y, width, height, every=1):
    values = values[::every]
    step = width / len(values)
    return "".join(f"M{x + i * step:.1f} {y - v * height:.1f}V{y + v * height:.1f}" for i, v in enumerate(values))


def master():
    h, y = 640, 296
    body = heading("The master, one stage at a time", "Each stage has to win a blind comparison to stay. Skipping one is fine.")
    top = max(SONG["master_peaks"])
    for key, x, colour, name in (("mix_peaks", 40, HAZE, "Mix in"), ("master_peaks", 960, IVORY, "Master out")):
        body += stroke(wave([max(v / top, .012) for v in SONG[key]], x, y, 200, 96, 2), colour, 1.3, cap="butt")
        body += text(name, x + 100, y + 134, 22, "head", "middle")
    names = [("Linear EQ", ["Fix one", "problem note"]), ("Tube EQ", ["Broad tone:", "weight and air"]), ("Compressor", ["Evenness", "or warmth"]),
             ("Limiter 1", ["Sets the", "loudness"]), ("Limiter 2", ["Catches the", "last peaks"])]
    icons = [  # inside a 104 x 120 plate centred on 0,0: what the stage does to the sound
        "M-38 -8H-10C-3 -8 -4 32 2 32S7 -8 14 -8H38", "M-38 -18C-20 -18 -18 8 0 8S20 -22 38 -22", "M-38 38L2 -4L38 -18",
        "M-38 38L4 -22H38", "M-38 -26H38M-34 38L-26 -14L-16 30L-6 -18L4 34L14 -18L24 28L34 -14"]
    x0, gap = 330, 135
    body += stroke(f"M250 {y}H950", RULE, 2)
    for i, ((name, rest), icon) in enumerate(zip(names, icons)):
        x = x0 + i * gap
        body += f'<rect x="{x - 54}" y="{y - 70}" width="108" height="140" rx="10" fill="{PANEL}" stroke="{STEEL}" stroke-width="1.4"/>'
        body += f'<g transform="translate({x} {y})">{stroke(icon, STEEL, 2.6)}</g>'
        body += text(name, x, y + 134, 20, "head", "middle") + lines(rest, x, y + 160, 17, anchor="middle", fill=HAZE)
    body += stroke(f"M{x0 + 2.5 * gap} {y - 112}V{y - 14}", HAZE, 1.6, 'stroke-dasharray="1 7"') + arrow(x0 + 2.5 * gap, y - 10, 90)
    body += label("Saturation, if you want a hint of dirt", x0 + 2.5 * gap, y - 124, anchor="middle")
    body += lines(["Aim: -12 LUFS, with a -14 version offered to compare.", "Left and right are checked against each other after every stage."], 600, 556, 18, anchor="middle", fill=HAZE)
    save("master", h, "The mix passes through a linear EQ, a tube EQ, a compressor and two limiters. Each stage stays only if it "
                      "wins a blind comparison.", body)


# ---- the review page: the plan, laid over the song ---------------------------------------------------------------

def review():
    h, x0, width, y = 700, 54, 1092, 300
    body = heading("Hear the plan before you say yes", "Every mix gets a review page. It opens in your browser and stays on your Mac.")
    per_bar = width / (SONG["seconds"] / 2)  # 120 bpm in 4/4: a bar is 2 seconds
    sections = [("Intro", 1, 5), ("Heavy", 5, 29), ("Quiet", 29, 37), ("Heavier", 37, 61), ("Ending", 61, 77),
                ("Drums back", 77, 93), ("Outro", 93, 126)]
    a, b = x0 + 60 * per_bar, x0 + 76 * per_bar
    body += stroke(f"M{x0} 200H{x0 + width}", RULE, 1)
    for name, start, end in sections:
        x = x0 + (start - 1) * per_bar
        body += stroke(f"M{x:.1f} 178V200", RULE, 1)
        if (end - start) * per_bar > 60:
            body += label(name, x + 8, 192, BRASS if start == 61 else HAZE)
    d = wave([max(v / max(SONG["mix_peaks"]), .012) for v in SONG["mix_peaks"]], x0, y, width, 78)
    body += f'<defs><clipPath id="note"><rect x="{a:.1f}" y="210" width="{b - a:.1f}" height="180"/></clipPath></defs>'
    body += stroke(d, STEEL, 3, 'opacity=".5"')
    body += f'<rect x="{a:.1f}" y="210" width="{b - a:.1f}" height="180" fill="{BRASS}" opacity=".07"/>'
    body += stroke(f"M{a:.1f} 210V390M{b:.1f} 210V390", BRASS, 1.6) + stroke(d, BRASS, 3, 'clip-path="url(#note)"')
    cards = [(54, BRASS, "The advisers' notes", "Play each note", ["Click what an adviser said and", "hear the bars it is about."]),
             (428, STEEL, "The scripts' previews", "Compare the change", ["Switch between now and the", "proposed move, where a", "preview can be made."]),
             (802, EMBER, "Your answers", "Give your answers", ["Answer step by step, copy the", "lot and paste it in the chat.", "The yes itself is said there."])]
    mid = (a + b) / 2
    body += stroke(f"M{mid:.1f} 398V416Q{mid:.1f} 432 {mid - 16:.1f} 432H242Q226 432 226 448V462") + arrow(226, 464, 90)
    for x, colour, eyebrow, head, rest in cards:
        body += f'<rect x="{x}" y="476" width="344" height="170" rx="12" fill="{PANEL}" stroke="{RULE}" stroke-width="1"/>'
        body += stroke(f"M{x + 24} 477H{x + 64}", colour, 3, cap="butt")
        body += label(eyebrow, x + 24, 508, colour) + text(head, x + 24, 543, 24, "head") + lines(rest, x + 24, 574, 18, fill=HAZE)
    body += text("A drawing of the page, over the real waveform of a song.", 600, 680, 16, anchor="middle", fill=HAZE)
    save("review", h, "The review page shows the song as a timeline. You play the bars an adviser's note is about, compare the "
                      "change where a preview exists, and copy your answers into the chat.", body)


for draw in (cover, loop, review, advisers, change, master):
    draw()
for f in sorted(HERE.glob("*.svg")):
    print(f.name, f.stat().st_size // 1024, "KB")
