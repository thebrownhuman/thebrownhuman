"""Draw the profile art from build/patches.json and refresh the lists in README.md.

name-*.svg   my name as a rock face: one stratum per language, thickness = share of patches
log-*.svg    the drill log: every patch, filed by the part of the software stack it lands in

Text is drawn as outlines because GitHub shows these files as images, where web
fonts never load.
"""
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
ROOT = HERE.parent
ART = ROOT / "art"

# Bedrock first. Languages outside this list are folded into the topsoil.
STRATA = ["C / C++", "TypeScript", "Rust", "Go", "Other"]
THEMES = {
    "dark": {
        "ink": "#f0f3f6", "soft": "#9aa4af", "line": "#39424d", "cut": "#0d1117",
        "C / C++": "#2196D6", "TypeScript": "#C4951A", "Rust": "#DB4F5E", "Go": "#1FA58C", "Other": "#7d8793",
    },
    "light": {
        "ink": "#15191e", "soft": "#57606a", "line": "#c9d0d8", "cut": "#ffffff",
        "C / C++": "#0A78BF", "TypeScript": "#B98500", "Rust": "#CC3F55", "Go": "#0F8F78", "Other": "#7a838d",
    },
}


class Face:
    """A font that hands out SVG outlines."""

    def __init__(self, filename, kerning=None):
        self.font = TTFont(HERE / "fonts" / filename)
        self.glyphs = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.upm = self.font["head"].unitsPerEm
        self.kerning = kerning or {}

    def layout(self, text):
        x, placed = 0, []
        for i, char in enumerate(text):
            name = self.cmap.get(ord(char)) or self.cmap[ord("?")]
            x += self.kerning.get(text[max(i - 1, 0) : i + 1], 0) * self.upm if i else 0
            placed.append((name, x))
            x += self.glyphs[name].width
        return placed, x

    def width(self, text, size):
        return self.layout(text)[1] * size / self.upm

    def ink(self, text):
        """Bounds of the drawn shapes in font units."""
        boxes = []
        for name, x in self.layout(text)[0]:
            pen = BoundsPen(self.glyphs)
            self.glyphs[name].draw(pen)
            if pen.bounds:
                a, b, c, d = pen.bounds
                boxes.append((a + x, b, c + x, d))
        return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)

    def outline(self, name):
        pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.0f}")
        self.glyphs[name].draw(pen)
        return pen.getCommands()


DISPLAY = Face("Boldonse-Regular.ttf", {"VA": -0.05, "RA": -0.015})
REGULAR = Face("NationalPark-Regular.ttf")
BOLD = Face("NationalPark-Bold.ttf")


class Sheet:
    """Collects SVG, storing each glyph outline once."""

    def __init__(self, theme, label):
        self.color, self.label = THEMES[theme], label
        self.defs, self.body, self.used, self.css = [], [], {}, ""

    def add(self, markup):
        self.body.append(markup)

    def text(self, x, y, text, size, fill="ink", face=REGULAR, anchor="start"):
        width = face.width(text, size)
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        scale, uses = size / face.upm, []
        for name, gx in face.layout(text)[0]:
            key = (id(face), name)
            if key not in self.used:
                path = face.outline(name)
                self.used[key] = f"g{len(self.used)}" if path else None
                if path:
                    self.defs.append(f'<path id="{self.used[key]}" d="{path}"/>')
            if self.used[key]:
                uses.append(f'<use href="#{self.used[key]}" x="{gx:.0f}"/>')
        self.add(
            f'<g fill="{self.color[fill]}" transform="translate({x:.1f} {y:.1f}) scale({scale:.5f} {-scale:.5f})">'
            + "".join(uses) + "</g>"
        )
        return width

    def write(self, path, width, height):
        style = f"<style>{self.css}</style>" if self.css else ""
        path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height:.0f}" width="{width}" '
            f'height="{height:.0f}" role="img" aria-label="{escape(self.label)}">{style}'
            f'<defs>{"".join(self.defs)}</defs>{"".join(self.body)}</svg>\n',
            "utf-8", newline="\n",
        )


def escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def rock(sheet, language, scale=1.0):
    """The survey symbol for each language's rock, drawn as a repeating pattern. Returns its id."""
    slug = "p" + re.sub(r"\W", "", language)
    if any(f'id="{slug}"' in d for d in sheet.defs):
        return slug
    cut = sheet.color["cut"]
    pen = f'fill="none" stroke="{cut}" stroke-width="1.5" stroke-linecap="round"'
    size, marks = {
        # granite: scattered crosses
        "C / C++": ((26, 26), f'<path {pen} d="M4 7h6M7 4v6M17 20h6M20 17v6"/>'),
        # limestone: brick courses
        "TypeScript": ((24, 16), f'<path {pen} d="M0 .8H24M0 8.8H24M6 .8V8.8M18 8.8V16.8"/>'),
        # sandstone: grains
        "Rust": ((11, 11), f'<g fill="{cut}"><circle cx="2.8" cy="2.8" r="1.25"/><circle cx="8.3" cy="8.3" r="1.25"/></g>'),
        # shale: broken laminae
        "Go": ((18, 8), f'<path {pen} d="M1 2h9M10 6h7"/>'),
        "Other": ((6, 6), f'<path {pen} d="M0 6L6 0"/>'),
    }[language]
    sheet.defs.append(
        f'<pattern id="{slug}" width="{size[0]}" height="{size[1]}" patternUnits="userSpaceOnUse" '
        f'patternTransform="scale({scale})"><g opacity=".5">{marks}</g></pattern>'
    )
    return slug


def wave(x0, x1, y, amplitude, seed, step=8):
    """A gently folded contact between two layers."""
    rng = random.Random(seed)
    parts = [(rng.uniform(150, 420) / k, rng.uniform(0, math.tau), 1 / k) for k in (1, 2, 3.3)]
    total = sum(p[2] for p in parts)
    points = []
    x = x0
    while x <= x1:
        lift = sum(w * math.sin(x * math.tau / length + phase) for length, phase, w in parts) / total
        points.append(f"{x:.0f} {y + amplitude * lift:.1f}")
        x += step
    return points


def shares(patches):
    count = Counter(p["language"] if p["language"] in STRATA else "Other" for p in patches)
    return [(name, count[name]) for name in STRATA if count[name]]


def draw_name(patches, theme, narrow):
    parts = shares(patches)
    total = sum(n for _, n in parts)
    spoken = ", ".join(f"{name} {n}" for name, n in parts)
    sheet = Sheet(theme, f"Shivansh Mishra. The letters are filled with one rock layer per language: {spoken} patches.")
    width = 360 if narrow else 846
    face_width = 360 if narrow else 664
    gap = 9 if narrow else 13

    # Both words are set to the same width, so the shorter one stands taller.
    top, clip, words = 2.0, [], []
    for word in ("SHIVANSH", "MISHRA"):
        left, low, right, high = DISPLAY.ink(word)
        scale = face_width / (right - left)
        for name, gx in DISPLAY.layout(word)[0]:
            clip.append(
                f'<path transform="translate({(gx - left) * scale:.2f} {top + high * scale:.2f}) '
                f'scale({scale:.5f} {-scale:.5f})" d="{DISPLAY.outline(name)}"/>'
            )
        words.append((top, top + (high - low) * scale))
        top = words[-1][1] + gap
    bottom = words[-1][1]
    sheet.defs.append(f'<clipPath id="name">{"".join(clip)}</clipPath>')

    # Depth is measured in rock only, skipping the gap between the words.
    (a0, a1), (b0, b1) = words
    rock_height = (a1 - a0) + (b1 - b0)

    def depth(fraction_from_bottom):
        up = fraction_from_bottom * rock_height
        return b1 - up if up <= b1 - b0 else a1 - (up - (b1 - b0))

    sheet.css = (
        "@keyframes settle{from{transform:translateY(-%dpx)}}"
        "@keyframes drift{from{transform:translateX(-14px)}to{transform:translateX(14px)}}"
        ".s{animation:settle 1s cubic-bezier(.2,.75,.25,1) backwards}"
        ".d{animation:drift 24s ease-in-out infinite alternate}"
        "@media(prefers-reduced-motion:reduce){.s,.d{animation:none}}" % (bottom + 30)
    )
    # The bare rock face, visible while the layers are still settling.
    sheet.add(f'<g clip-path="url(#name)"><path fill="{sheet.color["line"]}" d="M0 0H{face_width}V{bottom:.0f}H0Z"/>')
    below, levels = 0, []
    for i, (language, n) in enumerate(parts):
        upper = depth((below + n) / total)
        levels.append((language, n, depth((below + n / 2) / total), upper))
        below += n
    # Painted from the top layer down, so every lower layer overlaps the one above it.
    for i, (language, n, _, upper) in reversed(list(enumerate(levels))):
        thin = n / total * rock_height
        crest = "M" + "L".join(wave(-40, face_width + 40, upper, min(7 if not narrow else 4, thin * 0.3), i + 11))
        if i == len(levels) - 1:
            crest = f"M-40 -20L{face_width + 40} -20"
        shape = f"{crest}L{face_width + 40} {bottom + 20:.0f}L-40 {bottom + 20:.0f}Z"
        pattern = rock(sheet, language, 0.62 if narrow else 1)
        edge = "" if i == len(levels) - 1 else f'<path fill="none" stroke="{sheet.color["cut"]}" stroke-width="{1.6 if narrow else 2.4}" d="{crest}"/>'
        sheet.add(
            f'<g class="s" style="animation-delay:{i * 0.22:.2f}s"><g class="d" style="animation-delay:-{i * 5}s">'
            f'<path fill="{sheet.color[language]}" d="{shape}"/><path fill="url(#{pattern})" d="{shape}"/>{edge}</g></g>'
        )
    sheet.add("</g>")

    if narrow:
        y = bottom + 30
        for i, (language, n, *_ ) in enumerate(levels):
            x = (i % 2) * 184
            swatch(sheet, x, y - 13, 16, language)
            w = sheet.text(x + 24, y, language, 16, face=BOLD)
            sheet.text(x + 24 + w + 7, y, str(n), 16, "soft")
            if i % 2 or i == len(levels) - 1:
                y += 27
        sheet.write(ART / f"name-{theme}-narrow.svg", width, y - 16)
        return

    # Survey labels: each one sits level with its layer, nudged apart where layers are thin.
    rows = sorted(levels, key=lambda r: r[2])
    ys = [r[2] for r in rows]
    needs = [23 if n / total < 0.25 else 44 for _, n, *_ in rows]
    ys[0] = max(ys[0], 12)
    for i in range(1, len(ys)):
        ys[i] = max(ys[i], ys[i - 1] + (needs[i - 1] + needs[i]) / 2)
    over = ys[-1] + needs[-1] / 2 - bottom
    for i in reversed(range(len(ys))):
        limit = bottom - needs[i] / 2 if i == len(ys) - 1 else ys[i + 1] - (needs[i + 1] + needs[i]) / 2
        ys[i] = min(ys[i], limit) if over > 0 else ys[i]
    for (language, n, level, _), y in zip(rows, ys):
        x = face_width + 10
        sheet.add(
            f'<path fill="none" stroke="{sheet.color["soft"]}" stroke-width="1" '
            f'd="M{x} {level:.1f}h10L{x + 32} {y:.1f}h10"/>'
        )
        if n / total >= 0.25:
            size = 24 if language == STRATA[0] else 19
            sheet.text(x + 50, y + 1, language, size, face=BOLD)
            sheet.text(x + 50, y + 20, f"{n} patches", 14.5, "soft")
        else:
            w = sheet.text(x + 50, y + 5, language, 15.5, face=BOLD)
            sheet.text(x + 50 + w + 7, y + 5, str(n), 15.5, "soft")
    sheet.write(ART / f"name-{theme}.svg", width, bottom + 16)


def swatch(sheet, x, y, size, language):
    pattern = rock(sheet, language, 0.62)
    box = f'x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="2"'
    sheet.add(f'<rect {box} fill="{sheet.color[language]}"/><rect {box} fill="url(#{pattern})"/>')


def mark(sheet, x, y, size, patch):
    """One patch. Solid once it is merged, hollow while it is in review."""
    color = sheet.color[patch["language"] if patch["language"] in STRATA else "Other"]
    if patch["merged"]:
        sheet.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="2" fill="{color}"/>')
    else:
        sheet.add(
            f'<rect x="{x + 1:.1f}" y="{y + 1:.1f}" width="{size - 2}" height="{size - 2}" rx="1.4" '
            f'fill="{color}" fill-opacity=".16" stroke="{color}" stroke-width="2"/>'
        )


def short(repo):
    owner, name = repo.split("/")
    clash = {"golang/crypto": "go/crypto", "golang/net": "go/net", "rollup/plugins": "rollup", "bootc-dev/bootc": "bootc"}
    return clash.get(repo, name.removesuffix("-project").removesuffix("-src"))


def draw_log(patches, theme, narrow):
    spec = json.loads((HERE / "layers.json").read_text("utf-8"))
    home = {repo: layer["name"] for layer in spec["layers"] for repo in layer["repos"]}
    layers = defaultdict(lambda: defaultdict(list))
    for patch in patches:
        fallback = spec["default"].get(patch["language"], spec["default"]["*"])
        layers[home.get(patch["repo"], fallback)][patch["repo"]].append(patch)

    merged = sum(p["merged"] for p in patches)
    projects = len({p["repo"] for p in patches})
    sheet = Sheet(theme, f"Drill log of {len(patches)} patches to {projects} projects, {merged} merged, sorted by part of the software stack.")
    width = 360 if narrow else 846
    size, line, box = (15, 27, 12) if narrow else (15, 27, 12)
    indent = 0 if narrow else 226

    # Key
    y = 16
    sample = [p for p in patches if p["language"] == STRATA[0]] or patches
    head = f"{len(patches)} patches, {projects} projects"
    sheet.text(0, y, head, 17, face=BOLD)
    if narrow:
        y += 27
        x = 0
    else:
        x = indent
    for state, words in ((True, f"{merged} merged"), (False, f"{len(patches) - merged} in review")):
        mark(sheet, x, y - 11.5, box, {**sample[0], "merged": state, "language": "Other"})
        x += box + 7
        x += sheet.text(x, y, words, size, "soft") + 22
    y += 16

    order = {name: i for i, name in enumerate(STRATA)}
    for number, layer in enumerate(spec["layers"]):
        repos = layers.get(layer["name"])
        if not repos:
            continue
        # Folded contact between this layer and the one above
        sheet.add(
            f'<path fill="none" stroke="{sheet.color["line"]}" stroke-width="1.5" '
            f'd="M{"L".join(wave(0, width, y, 3.2, number + 40, 6))}"/>'
        )
        y += 28
        count = sum(len(v) for v in repos.values())
        w = sheet.text(0, y, layer["name"], 16, face=BOLD)
        if narrow:
            sheet.text(width, y, str(count), 16, "soft", anchor="end")
            y += line
        x = indent
        ranked = sorted(
            repos.items(),
            key=lambda kv: (order.get(kv[1][0]["language"], 9), -any(p["merged"] for p in kv[1]), -kv[1][0]["stars"], kv[0]),
        )
        hidden = []
        limit = layer.get("collapse")
        if limit and len(ranked) > limit:
            ranked.sort(key=lambda kv: (-any(p["merged"] for p in kv[1]), -kv[1][0]["stars"]))
            ranked, hidden = ranked[:limit], ranked[limit:]
        items = [(short(repo), sorted(ps, key=lambda p: -p["merged"])) for repo, ps in ranked]
        if hidden:
            items.append((f"and {len(hidden)} more", [p for _, ps in hidden for p in ps]))
        for label, ps in items:
            per_mark = box + 3
            long_tail = label.startswith("and ")
            item = len(ps) * per_mark + 4 + REGULAR.width(label, size)
            if x > indent and x + item > width:
                x, y = indent, y + line
            if long_tail:
                x += sheet.text(x, y, label, size, "soft") + 8
                for patch in ps:
                    if x + box > width:
                        x, y = indent, y + line
                    mark(sheet, x, y - 11.3, box, patch)
                    x += per_mark
                continue
            for patch in ps:
                mark(sheet, x, y - 11.3, box, patch)
                x += per_mark
            x += 4
            x += sheet.text(x, y, label, size) + 20
        y += 19
    sheet.write(ART / f"log-{theme}{'-narrow' if narrow else ''}.svg", width, y)


def tidy(patch, notes):
    """A readable line for a patch: my own note if there is one, else the cleaned-up title."""
    key = f'{patch["repo"]}#{patch["number"]}'
    if key in notes:
        return notes[key]
    title = re.sub(r"^\s*(\[[^\]]+\]\s*|[\w./-]+(\([^)]*\))?!?:\s*|Fix GH-\d+:?\s*)+", "", patch["title"])
    title = re.sub(r"\s*\(?#\d+\)?\s*$", "", title).strip() or patch["title"]
    if not re.match(r"\w*[_(]", title):  # leave function names as written
        title = title[0].upper() + title[1:]
    return escape(title).replace("|", "\\|")


def refresh_readme(patches):
    notes = json.loads((HERE / "notes.json").read_text("utf-8"))
    order = {name: i for i, name in enumerate(STRATA)}
    rank = lambda p: (order.get(p["language"], 9), -p["stars"], p["repo"], p["number"])
    row = lambda p: f'- [{p["repo"]}#{p["number"]}]({p["url"]}): {tidy(p, notes)}'

    done = sorted((p for p in patches if p["merged"]), key=rank)
    waiting, seen = [], set()
    for patch in sorted((p for p in patches if not p["merged"] and p["language"] == STRATA[0]), key=rank):
        noted = f'{patch["repo"]}#{patch["number"]}' in notes
        if patch["repo"] not in seen and noted:
            seen.add(patch["repo"])
            waiting.append(patch)
    fill = {"merged": "\n".join(map(row, done)), "review": "\n".join(map(row, waiting[:6]))}

    readme = ROOT / "README.md"
    text = readme.read_text("utf-8")
    for name, lines in fill.items():
        text, hits = re.subn(
            rf"(<!-- {name} -->\n).*?(\n<!-- /{name} -->)", lambda m: m[1] + lines + m[2], text, flags=re.S
        )
        assert hits == 1, f"README.md is missing its {name} markers"
    readme.write_text(text, "utf-8", newline="\n")


def main():
    patches = json.loads((HERE / "patches.json").read_text("utf-8"))
    ART.mkdir(exist_ok=True)
    for theme in THEMES:
        for narrow in (False, True):
            draw_name(patches, theme, narrow)
            draw_log(patches, theme, narrow)
    refresh_readme(patches)
    for file in sorted(ART.glob("*.svg")):
        print(f"{file.name:26} {file.stat().st_size / 1024:6.1f} KB")


if __name__ == "__main__":
    main()
