# /// script
# dependencies = ["fonttools", "uharfbuzz"]
# ///
"""Draw the README artwork: uv run docs/art/draw.py

Text becomes outlines, because GitHub shows an SVG without loading its fonts.
Colours mean who acts: PINK the user, YELLOW the advisers, TEAL the scripts.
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
SONG = json.loads((HERE / "too-familiar.json").read_text())
PAPER, INK, PINK, TEAL, YELLOW = "#ECEAF5", "#1D1440", "#FF4A93", "#12A8A0", "#FFB917"
W = 1200

CACHE = Path.home() / "Library/Caches/logic-skills-fonts"
FONTS = {
    "display": ("anybody/Anybody%5Bwdth,wght%5D.ttf", dict(wdth=150, wght=900)),
    "head": ("instrumentsans/InstrumentSans%5Bwdth,wght%5D.ttf", dict(wdth=100, wght=700)),
    "body": ("instrumentsans/InstrumentSans%5Bwdth,wght%5D.ttf", dict(wdth=100, wght=500)),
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

    def width(self, s, size):
        return sum(p.x_advance for _, p in self.shape(s)) * size / self.upem

    def path(self, s, x, y, size):
        k, pen = size / self.upem, SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.1f}".removesuffix(".0"))
        for info, pos in self.shape(s):
            name = self.names[info.codepoint]
            self.glyphs[name].draw(TransformPen(pen, (k, 0, 0, -k, x + pos.x_offset * k, y - pos.y_offset * k)))
            x += pos.x_advance * k
        return pen.getCommands()


FACE = {name: Face(*spec) for name, spec in FONTS.items()}


def text(s, x, y, size=20, face="body", anchor="start", fill=INK):
    x -= {"start": 0, "middle": .5, "end": 1}[anchor] * FACE[face].width(s, size)
    return f'<path fill="{fill}" d="{FACE[face].path(s, x, y, size)}"/>'


def lines(rows, x, y, size=20, face="body", anchor="start", fill=INK, lead=1.28):
    return "".join(text(r, x, y + i * size * lead, size, face, anchor, fill) for i, r in enumerate(rows))


def disc(x, y, r, fill):
    return f'<circle class="ink" cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}"/>'


def stroke(d, colour=INK, width=3, extra=""):
    return f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" {extra}/>'


def arrow(x, y, angle, colour=INK, size=11):
    a = math.radians(angle)
    ends = [(x - size * math.cos(a + t), y - size * math.sin(a + t)) for t in (.6, -.6)]
    return stroke(f"M{ends[0][0]:.1f} {ends[0][1]:.1f}L{x:.1f} {y:.1f}L{ends[1][0]:.1f} {ends[1][1]:.1f}", colour)


def legend(x, y):
    out = ""
    for colour, label in ((PINK, "You"), (YELLOW, "The advisers"), (TEAL, "The scripts")):
        out += disc(x + 9, y - 7, 9, colour) + text(label, x + 27, y, 19)
        x += 27 + FACE["body"].width(label, 19) + 34
    return out


def save(name, height, label, body):
    (HERE / f"{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img" aria-label="{escape(label)}">'
        f"<title>{escape(label)}</title>"
        "<style>.ink{mix-blend-mode:multiply}@media(prefers-reduced-motion:reduce){.moves{display:none}}</style>"
        f'<defs><clipPath id="page"><rect width="{W}" height="{height}" rx="18"/></clipPath></defs>'
        f'<g clip-path="url(#page)" style="isolation:isolate"><rect width="{W}" height="{height}" fill="{PAPER}"/>{body}</g></svg>')


# ---- the record: the song wound from the rim to the centre -------------------------------------------------------

def groove(band, cx, cy, r_out, r_in, turns, reach):
    """One ribbon along the spiral, as wide as the band is loud at that moment."""
    env, n = SONG[band], len(SONG[band])
    pitch, outer, inner = (r_out - r_in) / turns, [], []
    for i, v in enumerate(env):
        t = i / (n - 1)
        a, r = -math.pi / 2 + 2 * math.pi * turns * t, r_out - (r_out - r_in) * t
        w = pitch * (.05 + reach * min(v, 1.15) ** .8)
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
    cx, cy, h = 900, 330, 660
    body = ""
    for band, colour, dx, dy in (("high", YELLOW, 5, -3), ("mid", TEAL, -4, -2), ("low", PINK, 0, 4)):
        body += f'<path class="ink" fill="{colour}" d="{groove(band, cx + dx, cy + dy, 415, 92, 16, .5)}"/>'
    body += disc(cx, cy, 70, PINK) + disc(cx + 4, cy - 3, 70, YELLOW)
    body += f'<circle cx="{cx}" cy="{cy}" r="8" fill="{PAPER}"/>'
    letters = text("logic", 52, 172, 150, "display") + text("skills", 52, 300, 150, "display")
    body += letters.replace("<path", f'<path stroke="{PAPER}" stroke-width="16" stroke-linejoin="round"').replace(INK, PAPER) + letters
    body += lines(["Mix and master your songs", "in Logic Pro, with three advisers", "and your ears deciding."], 56, 372, 27, "head")
    body += lines(["The record is “Too Familiar”, rim to centre,", "one turn every 16 seconds."], 56, 548, 18)
    x = 56
    for colour, label in ((PINK, "Bass"), (TEAL, "Mids"), (YELLOW, "Highs")):
        body += disc(x + 8, 604, 8, colour) + text(label, x + 24, 610, 18)
        x += 24 + FACE["body"].width(label, 18) + 26
    save("cover", h, "logic-skills. A record drawn from the real loudness of the song Too Familiar in three inks: "
                     "bass, mids and highs.", body)


# ---- the loop: one song all the way round ------------------------------------------------------------------------

def loop():
    h, left, right, top, bottom = 780, 200, 1000, 250, 590
    r = (bottom - top) / 2
    track = f"M{left} {top}H{right}A{r} {r} 0 0 1 {right} {bottom}H{left}A{r} {r} 0 0 1 {left} {top}Z"
    body = text("One song, all the way round", 52, 82, 38, "display") + legend(54, 124)
    body += f'<path class="ink" d="{track}" fill="none" stroke="{INK}" stroke-width="26"/>'
    body += stroke(track, PAPER, 2, 'stroke-dasharray="1 13"')
    mix = [(PINK, "Copy", ["the project"]), (TEAL, "Bounce", ["and measure"]), (YELLOW, "Advise", ["on the balance"]),
           (PINK, "Approve", ["after a listen"]), (TEAL, "Change", ["in Logic"]), (PINK, "Pick blind", ["old or new"])]
    master = [(TEAL, "Check", ["the mix file"]), (TEAL, "Copy", ["master session"]), (YELLOW, "Advise", ["Rubin only"]),
              (PINK, "Approve", ["the plan"]), (TEAL, "Process", ["stage by stage"]), (PINK, "Pick blind", ["on or off"])]
    step = (right - left) / 5
    for i, (colour, head, rest) in enumerate(mix):
        x = left + i * step
        body += disc(x, top, 31, PAPER).replace(' class="ink"', "") + disc(x, top, 31, colour)
        body += text(head, x, top - 72, 22, "head", "middle") + lines(rest, x, top - 47, 18, anchor="middle")
    for i, (colour, head, rest) in enumerate(master):
        x = right - i * step
        body += disc(x, bottom, 31, PAPER).replace(' class="ink"', "") + disc(x, bottom, 31, colour)
        body += text(head, x, bottom + 64, 22, "head", "middle") + lines(rest, x, bottom + 89, 18, anchor="middle")
    # the two inner repeats
    a, b = left + 2 * step, left + 5 * step - 8
    body += stroke(f"M{b} {top + 42}C{b - 30} {top + 98} {a + 40} {top + 98} {a + 3} {top + 44}", INK, 2.5) + arrow(a + 3, top + 44, 238)
    body += text("up to 3 rounds", (a + b) / 2, top + 110, 18, anchor="middle")
    a, b = right - 4 * step, right - 5 * step + 8
    body += stroke(f"M{b} {bottom - 42}C{b + 22} {bottom - 82} {a - 22} {bottom - 82} {a - 4} {bottom - 44}", INK, 2.5) + arrow(a - 4, bottom - 44, 62)
    body += text("each stage", (a + b) / 2, bottom - 86, 18, anchor="middle")
    body += text("mix", 370, 432, 62, "display", "middle") + text("master", 700, 520, 62, "display", "middle")
    # the two ends
    body += lines(["Stereo", "WAV"], right + r - 30, 415, 20, "head", "end")
    body += lines(["Your choices go", "in the notebooks", "for the next song"], left - r + 34, 400, 18, "body")
    body += arrow(right + r, 432, 90, PAPER, 15) + arrow(left - r, 412, 270, PAPER, 15)
    body += f'<circle class="moves" r="8" fill="{YELLOW}"><animateMotion dur="16s" repeatCount="indefinite" path="{track}"/></circle>'
    body += text("A faulty mix goes back to the mix session. It is never repaired on the master.", 600, 736, 19, anchor="middle")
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
        out += stroke("M" + "L".join(points) + "Z", INK, 2)
    return out


def advisers():
    h, y, r = 830, 330, 128
    body = text("Three advisers, one plan", 52, 82, 38, "display")
    body += text("None of them can hear. They get the measurements and your words, and each keeps to one job.", 54, 124, 19)
    people = [
        (200, "Rick Rubin", ["What the song needs,", "and what can go"], "every mix and master", [118, 40], 0),
        (600, "Brendan O’Brien", ["Exact moves: faders, pans,", "mutes and named fixes"], "every mix", range(38, 125, 8), 0),
        (1000, "Trent Reznor", ["Feeling, sound design", "and odd experiments"], "only when you ask", range(40, 122, 14), 5),
    ]
    for x, name, job, when, radii, wobble in people:
        body += disc(x, y, r, YELLOW) + rings(x, y, radii, wobble)
        body += disc(x, y, 26, PINK) + f'<circle cx="{x}" cy="{y}" r="5" fill="{PAPER}"/>'
        body += text(name, x, 502, 25, "head", "middle") + lines(job, x, 531, 19, anchor="middle") + text(when, x, 588, 18, "head", "middle")
    body += stroke(f"M{200 + r + 14} {y}H{600 - r - 16}") + arrow(600 - r - 14, y, 0)
    body += text("his notes", 400, y - 16, 18, anchor="middle")
    body += stroke(f"M{1000 - r - 14} {y}H{600 + r + 16}", INK, 3, 'stroke-dasharray="2 10"') + text("ideas", 800, y - 16, 18, anchor="middle")
    body += stroke("M200 612V640Q200 660 220 660H980Q1000 660 1000 640V612") + stroke("M600 612V690") + arrow(600, 692, 90)
    body += f'<rect class="ink" x="330" y="702" width="540" height="84" rx="42" fill="{PINK}"/>'
    body += text("One plan, yours to approve", 600, 739, 25, "head", "middle")
    body += text("Where they disagree, you get the choice", 600, 766, 19, anchor="middle")
    save("advisers", h, "Rick Rubin says what the song needs, Brendan O'Brien turns that into exact moves, Trent Reznor adds "
                        "ideas when asked. Their notes become one plan that you approve.", body)


# ---- one change: what stands between a plan and your project -----------------------------------------------------

def change():
    h, y = 640, 300
    body = text("How one change gets into Logic", 52, 82, 38, "display") + legend(54, 124)
    xs = [120, 360, 600, 840, 1080]
    body += f'<path class="ink" d="M{xs[0]} {y}H{xs[-1]}" stroke="{TEAL}" stroke-width="26" stroke-linecap="round"/>'
    steps = [("Approved", ["You said yes to", "this exact move"]), ("Right project?", ["Only the working copy", "may be open"]),
             ("Old value read", ["It is saved before", "anything moves"]), ("Changed", ["Then read back:", "did it land?"]),
             ("Logged", ["Before and after,", "so it can be undone"])]
    for i, (x, (head, rest)) in enumerate(zip(xs, steps)):
        body += disc(x, y, 40, PAPER).replace(' class="ink"', "") + disc(x, y, 40, PINK if i == 0 else TEAL)
        body += text(head, x, y + 78, 23, "head", "middle") + lines(rest, x, y + 105, 19, anchor="middle")
        if i in (1, 2, 3):
            body += stroke(f"M{x} {y + 146}V{y + 194}", INK, 3) + arrow(x, y + 196, 90)
            body += text("no", x + 14, y + 176, 19, "head")
    for i in range(4):
        body += arrow((xs[i] + xs[i + 1]) / 2 + 6, y, 0, PAPER, 13)
    body += stroke(f"M{xs[4]} {y - 54}V{y - 78}Q{xs[4]} {y - 98} {xs[4] - 20} {y - 98}H{xs[2] + 20}Q{xs[2]} {y - 98} {xs[2]} {y - 78}V{y - 56}", INK, 3)
    body += arrow(xs[2], y - 54, 90) + text("undo puts the old value back", 840, y - 112, 19, "head", "middle")
    body += f'<rect class="ink" x="230" y="506" width="740" height="76" rx="38" fill="{PINK}"/>'
    body += text("It stops and asks you", 600, 540, 25, "head", "middle") + text("Nothing is guessed, and no save prompt is ever answered for you", 600, 565, 19, anchor="middle")
    save("change", h, "An approved change is made only if the working copy is the only open project and the old value can be "
                      "read. It is read back and logged so it can be undone. Otherwise it stops and asks you.", body)


# ---- the master chain: the real mix goes in, the real master comes out -------------------------------------------

def wave(values, x, y, width, height, colour):
    step = width / len(values)
    return "".join(f"M{x + i * step:.1f} {y - v * height:.1f}V{y + v * height:.1f}" for i, v in enumerate(values)), colour


def master():
    h, y = 640, 290
    body = text("The master, one stage at a time", 52, 82, 38, "display")
    body += text("Each stage has to win a blind comparison to stay. Skipping one is fine.", 54, 124, 19)
    top = max(SONG["master_peaks"])
    for key, x, colour, label in (("mix_peaks", 40, PINK, "Mix in"), ("master_peaks", 960, PINK, "Master out")):
        d, _ = wave([max(v / top, .012) for v in SONG[key]], x, y, 200, 96, colour)
        body += f'<path class="ink" d="{d}" stroke="{colour}" stroke-width="1.6"/>'
        body += text(label, x + 100, y + 134, 23, "head", "middle") + text("“Too Familiar”", x + 100, y + 160, 19, anchor="middle")
    names = [("Linear EQ", ["Fix one", "problem note"]), ("Pultec", ["Broad tone:", "weight and air"]), ("Compressor", ["Evenness", "or warmth"]),
             ("Limiter 1", ["Sets the", "loudness"]), ("Limiter 2", ["Catches the", "last peaks"])]
    icons = [  # inside a 104 x 120 plate centred on 0,0: what the stage does to the sound
        "M-38 -8H-10C-3 -8 -4 32 2 32S7 -8 14 -8H38", "M-38 -18C-20 -18 -18 8 0 8S20 -22 38 -22", "M-38 38L2 -4L38 -18",
        "M-38 38L4 -22H38", "M-38 -26H38M-34 38L-26 -14L-16 30L-6 -18L4 34L14 -18L24 28L34 -14"]
    x0, gap = 330, 135
    body += stroke(f"M250 {y}H950", INK, 5)
    for i, ((name, rest), icon) in enumerate(zip(names, icons)):
        x = x0 + i * gap
        body += f'<rect x="{x - 54}" y="{y - 70}" width="108" height="140" rx="14" fill="{PAPER}"/>'
        body += f'<rect class="ink" x="{x - 54}" y="{y - 70}" width="108" height="140" rx="14" fill="{TEAL}"/>'
        body += f'<g transform="translate({x} {y})">{stroke(icon, INK, 5)}</g>'
        body += text(name, x, y + 134, 21, "head", "middle") + lines(rest, x, y + 160, 18, anchor="middle")
    body += stroke(f"M{x0 + 2.5 * gap} {y - 112}V{y - 14}", INK, 3, 'stroke-dasharray="2 9"') + arrow(x0 + 2.5 * gap, y - 10, 90)
    body += text("Decapitator, if you want a hint of dirt", x0 + 2.5 * gap, y - 124, 19, anchor="middle")
    body += lines(["Aim: -12 LUFS, with a -14 version offered to compare.", "Left and right are checked against each other after every stage."], 600, 552, 19, anchor="middle")
    save("master", h, "The mix passes through a linear EQ, a Pultec, a compressor and two limiters. Each stage stays only if it "
                      "wins a blind comparison.", body)


# ---- the review page: the plan, laid over the song ---------------------------------------------------------------

def review():
    h, x0, width, y = 700, 54, 1092, 300
    body = text("Hear the plan before you say yes", 52, 82, 38, "display")
    body += text("Every mix gets a review page. It opens in your browser and stays on your Mac.", 54, 124, 19)
    per_bar = width / (SONG["seconds"] / 2)  # 120 bpm in 4/4: a bar is 2 seconds
    sections = [("Intro", 1, 5), ("Heavy", 5, 29), ("Quiet", 29, 37), ("Heavier", 37, 61), ("Ending", 61, 77),
                ("LinnDrum", 77, 93), ("Terabytes", 93, 126)]
    for name, a, b in sections:
        x, w = x0 + (a - 1) * per_bar, (b - a) * per_bar - 4
        body += f'<rect x="{x:.1f}" y="170" width="{w:.1f}" height="30" rx="6" fill="{INK}"/>'
        if w > 60:
            body += text(name, x + w / 2, 191, 16, "head", "middle", PAPER)
    d, _ = wave([max(v / max(SONG["mix_peaks"]), .012) for v in SONG["mix_peaks"]], x0, y, width, 78, INK)
    body += stroke(d, TEAL, 4)
    a, b = x0 + 60 * per_bar, x0 + 76 * per_bar
    body += f'<rect class="ink" x="{a:.1f}" y="210" width="{b - a:.1f}" height="180" rx="8" fill="{YELLOW}"/>'
    cards = [(54, YELLOW, "Play each note", ["Click what an adviser said and", "hear the bars it is about."]),
             (428, TEAL, "Compare the change", ["Switch between now and the", "proposed move, where a", "preview can be made."]),
             (802, PINK, "Give your answers", ["Answer step by step, copy the", "lot and paste it in the chat.", "The yes itself is said there."])]
    mid = (a + b) / 2
    body += stroke(f"M{mid:.1f} 398V416Q{mid:.1f} 432 {mid - 16:.1f} 432H242Q226 432 226 448V462") + arrow(226, 464, 90)
    for x, colour, head, rest in cards:
        body += f'<rect class="ink" x="{x}" y="476" width="344" height="164" rx="16" fill="{colour}"/>'
        body += text(head, x + 24, 518, 25, "head") + lines(rest, x + 24, 552, 20)
    body += text("A drawing of the page, over the real waveform of “Too Familiar”.", 600, 674, 17, anchor="middle")
    save("review", h, "The review page shows the song as a timeline. You play the bars an adviser's note is about, compare the "
                      "change where a preview exists, and copy your answers into the chat.", body)


for draw in (cover, loop, review, advisers, change, master):
    draw()
for f in sorted(HERE.glob("*.svg")):
    print(f.name, f.stat().st_size // 1024, "KB")
