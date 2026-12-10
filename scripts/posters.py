#!/usr/bin/env python3
"""Print-ready poster of every repeating band in the ten Icelandic manuscripts.

The bands of the Explore page's overview sheet, set as a poster for a frame
with a white card mount: rows of small bands in columns, one colour per
manuscript (rainbow, manuscript 1 at the top, numbered in time order as in
gallery/map/manuscripts.csv), with a title, caption, colour legend and
credit line. Everything is vector (cells as filled runs, text as embedded
outlines), so the PDF prints sharp at any size.

The artwork fills the mount opening and runs a few millimetres under the
card on every side, so a mount that sits slightly off never shows a white
edge. Thin grey corner ticks outside the artwork, under the card, mark the
opening for whoever cuts or places the mount.

    python3 scripts/posters.py digitiser/patterns/min out/ --extra digitiser/patterns/colour \
        --format ikea50x70-a2 --lang en --lang is --png 72

writes out/poster-bands-<format>-<lang>.pdf (and .png) for each format and
language. `make posters` runs it; see the Makefile.
"""
import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import os  # noqa: E402

# The digitiser (public, sjonabok/digitiser) measures the charts; this repo
# only sets them as posters. Its checkout: the digitiser/ submodule, or
# $DIGITISER.
REPO = Path(__file__).resolve().parents[1]
DIGITISER = Path(os.environ.get("DIGITISER", REPO / "digitiser")).resolve()
sys.path.insert(0, str(DIGITISER))
sys.path.insert(0, str(DIGITISER / "gallery" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_gallery as bg  # noqa: E402
from pattern_processing.repeat_unit import RepeatUnit  # noqa: E402

from reportlab.lib.colors import HexColor  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfgen.canvas import Canvas  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402

GALLERY = DIGITISER / "gallery"
MANUSCRIPTS_CSV = GALLERY / "map" / "manuscripts.csv"
RAINBOW = list(bg.SOURCE_COLORS.values())[:10]   # the ten manuscript colours of the overview sheets
INK = HexColor("#1d1d1b")
GREY = HexColor("#6b6b6b")


# ── paper and mount ─────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Format:
    """A sheet of paper and the mount opening (window) centred on it, in mm.
    The artwork is the window plus `under` mm on every side."""
    name: str
    paper: tuple
    window: tuple
    under: float
    note: str
    frame: tuple = (630, 930)   # outer size of the frame (for the mock-up)
    card: tuple = (610, 910)    # outer size of the mount card

    @property
    def art(self):
        return (self.window[0] + 2 * self.under, self.window[1] + 2 * self.under)

    def origin(self, box):
        """Lower-left corner of a box of this size centred on the paper."""
        return ((self.paper[0] - box[0]) / 2, (self.paper[1] - box[1]) / 2)


FORMATS = {
    # A full A2 print for a 42x59.4 cm frame without a mount. The paper fills
    # the visible opening, so the artwork uses the whole sheet and has no
    # mount bleed or crop marks. The mock-up uses a slim black aluminium rim.
    "noora-a2": Format("noora-a2", (420, 594), (420, 594), 0,
                       "Full A2 print for a 42x59.4 cm black frame without a mount",
                       frame=(440, 614), card=(420, 594)),
    # IKEA RÖDALM 61x91 cm comes with a mount for a 50x70 cm picture,
    # opening 49x69 cm. An A1 sheet (59.4x84.1) fits the frame, and the card
    # (6 cm at the sides, 11 cm top and bottom) hides its white margin.
    "rodalm-a1": Format("rodalm-a1", (594, 841), (490, 690), 5,
                        "A1 sheet for RÖDALM 61x91 with its own mount (opening 49x69 cm)"),
    # The same picture on A2. RÖDALM's own mount opening is larger than A2,
    # so this needs a mount cut to an opening of 40x56.3 cm (same proportions).
    "a2": Format("a2", (420, 594), (400, 563), 5,
                 "A2 sheet for a mount cut to 40x56.3 cm in a 61x91 frame"),
    # A 50x70 cm poster print fills RÖDALM's own mount with no paper margin.
    "50x70": Format("50x70", (500, 700), (490, 690), 5,
                    "50x70 cm print for RÖDALM 61x91 with its own mount"),
    # IKEA 50x70 frame (outer 52x72): its mount takes a 40x50 cm picture and
    # shows about 39x49 cm. An A2 sheet (42x59.4) fits the frame, and the
    # card (5 cm at the sides, 10 cm top and bottom) hides its white margin.
    "ikea50x70-a2": Format("ikea50x70-a2", (420, 594), (390, 490), 5,
                           "A2 sheet for an IKEA 50x70 frame with its own mount (opening about 39x49 cm)",
                           frame=(520, 720), card=(500, 700)),
}


# ── manuscripts ─────────────────────────────────────────────────────────────
class Manuscripts:
    """The ten manuscripts in time order (map_no), with their colour."""

    def __init__(self, path=MANUSCRIPTS_CSV):
        with open(path, newline="", encoding="utf-8") as f:
            self.rows = list(csv.DictReader(f))
        by_label = {v: k for k, v in bg.SOURCE_LABELS.items()}
        for r in self.rows:
            r["source"] = by_label.get(r["id"]) or ("natmus453" if "453" in r["id"] else None)
            r["no"] = int(r["map_no"])
            r["color"] = RAINBOW[r["no"] - 1]
        self.rows.sort(key=lambda r: r["no"])
        self.by_source = {r["source"]: r for r in self.rows}

    def rank(self, source):
        return self.by_source[source]["no"]

    def color(self, source):
        return self.by_source[source]["color"]

    @staticmethod
    def when(r):
        return "undated" if r["when_label"].startswith("no date") else r["when_label"]


# ── bands ───────────────────────────────────────────────────────────────────
class Band:
    """One band laid flat and repeated to `length` cells, as digits: 0 empty,
    k > 0 the kind of mark (1 only, for one-mark charts)."""

    def __init__(self, pattern, length):
        self.p = pattern
        self.source = pattern.source
        self.strip = self.values(pattern, length)

    @staticmethod
    def values(p, length):
        """Same cut and repeat as Pattern.band_strip, but on the mark digits,
        so charts with several kinds of mark keep them."""
        vals = p.colours
        if p.unit_row:
            unit = vals.T if p.unit_row["axis"] == "y" else vals
            return RepeatUnit.tile(unit, 0, length)
        ys, xs = np.nonzero(p.matrix)
        t = vals[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        if not p.repeats():                  # a one-off band: laid flat, as drawn, cut to length
            return (t.T if p.kind == "vertical band" else t)[:, :length]
        r = p.repeat
        h = t.T if r.axis == "y" else t
        unit = np.roll(h, -r.phase, axis=1)[:, :r.period]
        return RepeatUnit.tile(unit, 0, length)

    @property
    def rows(self):
        return self.strip.shape[0]


class Shape:
    """A motif or alphabet sheet at its own size, as digits (trimmed), with
    the one-cell clear ring the overview sheets use so outlines interlock."""

    RING = 1

    def __init__(self, pattern):
        self.p, self.id, self.source = pattern, pattern.id, pattern.source
        ys, xs = np.nonzero(pattern.matrix)
        self.values = pattern.colours[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        self.mask = bg.clear_ring(self.values > 0, self.RING)
        self.top, self.bottom = bg.MotifSheet.profiles(self.mask)

    @property
    def w(self):
        return self.mask.shape[1]

    @property
    def h(self):
        return self.mask.shape[0]


class Corpus:
    """The charts of the ten Icelandic manuscripts, read from the folders the
    gallery reads and measured by the digitiser: the bands that repeat (the
    band sheet), everything else (the motif sheet) and the alphabet sheets."""

    def __init__(self, txt_dir, extra, alphabets, length, manuscripts):
        gallery = bg.Gallery(txt_dir, "/dev/null", extra=extra, alphabets=alphabets)
        own = {}
        for p in gallery.patterns:
            if p.source in manuscripts.by_source:
                own[p.id] = p        # a later folder (patterns/colour) wins
        self.length = length
        self.sheets = {"bands": [], "motifs": [], "alphabets": []}
        for p in own.values():
            p.measure()
            if p.alphabet:
                self.sheets["alphabets"].append(Shape(p))
            elif p.kind in ("border", "edging", "vertical band") and p.repeats():   # a border repeats; one-offs are motifs
                self.sheets["bands"].append(Band(p, length))
            else:
                self.sheets["motifs"].append(Shape(p))


class ColumnPacker:
    """Share each manuscript's bands out over the columns so that after every
    manuscript the columns are about equally tall: colour changes then run
    nearly straight across. Greedy (tallest first onto the lowest column),
    then single moves and swaps that make the column tops more even."""

    def __init__(self, columns, gap):
        self.columns, self.gap = columns, gap

    def pack(self, groups):
        """groups: list of band lists, in order. Returns per column a list of
        (band, y) with y in cells from the top."""
        tops = [0] * self.columns
        cols = [[] for _ in range(self.columns)]
        for group in groups:
            start = list(tops)
            assign = {}
            for b in sorted(group, key=lambda b: -b.rows):
                c = min(range(self.columns), key=lambda c: tops[c])
                assign[id(b)] = c
                tops[c] += b.rows + self.gap
            tops = self.improve(group, assign, start)
            for b in sorted(group, key=lambda b: -b.rows):
                cols[assign[id(b)]].append(b)
        out = []
        for col in cols:
            y, placed = 0, []
            for b in col:
                placed.append((b, y))
                y += b.rows + self.gap
            out.append(placed)
        return out

    def improve(self, group, assign, start):
        h = {id(b): b.rows + self.gap for b in group}

        def tops_of():
            t = list(start)
            for b in group:
                t[assign[id(b)]] += h[id(b)]
            return t

        def spread(t):
            return max(t) - min(t), float(np.var(t))

        best = spread(tops_of())
        improved = True
        while improved:
            improved = False
            for b in group:                       # move one band
                old = assign[id(b)]
                for c in range(self.columns):
                    if c == old:
                        continue
                    assign[id(b)] = c
                    s = spread(tops_of())
                    if s < best:
                        best, old, improved = s, c, True
                    else:
                        assign[id(b)] = old
            for i, a in enumerate(group):         # swap two bands
                for b in group[i + 1:]:
                    ca, cb = assign[id(a)], assign[id(b)]
                    if ca == cb or h[id(a)] == h[id(b)]:
                        continue
                    assign[id(a)], assign[id(b)] = cb, ca
                    s = spread(tops_of())
                    if s < best:
                        best, improved = s, True
                    else:
                        assign[id(a)], assign[id(b)] = ca, cb
        return tops_of()


# ── what fills the space between header and footer ──────────────────────────
class Block:
    """Charts placed on a grid of cells; fit() scales the grid into a box of
    box_w x room mm and returns where each chart goes."""

    def __init__(self, items):
        self.items = items

    def count(self, source):
        return sum(it.source == source for it in self.items)


class BandBlock(Block):
    """Bands in columns; the number of columns that gives the largest cells."""

    # Bands whose repeat is so wide that two repeats would shrink every cell:
    # they show about one and a half (Helga, 2026-12-06: thjms1997-123_440_p1,
    # period 74, next widest 56)
    ONE_REPEAT = {"thjms1997-123_440_p1"}

    def __init__(self, bands, length, manuscripts, band_gap=3, column_gap=7, layout_path=None, columns=None):
        super().__init__(bands)
        self.length, self.ms, self.band_gap, self.column_gap = length, manuscripts, band_gap, column_gap
        self.want = columns          # fixed number of columns (default: the one with the largest cells)
        # the bands run as long as the cell size allows, but always show at least
        # two full repeats of the widest band
        # (except the few in ONE_REPEAT, too wide to set the length for all)
        self.min_length = 2 * max(self.period(b) for b in bands if b.p.id not in self.ONE_REPEAT)
        self.layout = self.read(layout_path) if layout_path else None

    def period(self, b):
        """Cells in one repeat of band b."""
        p = b.p
        return int(p.unit_row["period"]) if p.unit_row else p.repeat.period

    def sized(self, columns, cells_h, box_w, room):
        """The largest cell for `columns` columns `cells_h` cells tall: as tall
        as the opening allows, unless the bands would then be too short to
        show two full repeats of the widest one. Returns (cell, length)."""
        g = self.column_gap
        cell = min(room / cells_h, box_w / (columns * self.min_length + (columns - 1) * g))
        return cell, int((box_w / cell - (columns - 1) * g) / columns)

    def redraw(self, length):
        """Show each band over `length` cells."""
        if length != self.length:
            self.length = length
            for b in self.items:
                b.strip = Band.values(b.p, length)

    def read(self, path):
        """Column per band from a Gurobi run (poster_layout.py --sheet bands),
        if it lists exactly these bands."""
        path = Path(path)
        if not path.exists():
            return None
        with open(path, newline="") as f:
            col = {r["id"]: int(r["column"]) for r in csv.DictReader(f)}
        if set(col) != {b.p.id for b in self.items}:
            print(f"{path}: out of date; using the quick column packing")
            return None
        print(f"{path}: Gurobi columns")
        return col

    def from_layout(self):
        """Stack each column as the layout says: manuscripts in order, the
        tallest band first within a manuscript."""
        K = max(self.layout.values()) + 1
        cols = [[] for _ in range(K)]
        for b in sorted(self.items, key=lambda b: (self.ms.rank(b.source), -b.rows)):
            cols[self.layout[b.p.id]].append(b)
        out = []
        for col in cols:
            y, placed = 0, []
            for b in col:
                placed.append((b, y))
                y += b.rows + self.band_gap
            out.append(placed)
        return K, out

    def items_csv(self):
        """Rows for pack_overview.BandPacker: height with the gap, time-order rank."""
        return [{"id": b.p.id, "source": b.source, "rank": self.ms.rank(b.source), "h": b.rows + self.band_gap}
                for b in self.items]

    def fit(self, box_w, room):
        """Columns and band length that give the largest cells: the column
        heights come from the Gurobi layout (layouts/bands.csv) if there is
        one, else from the greedy ColumnPacker for each number of columns."""
        groups = [[b for b in self.items if b.source == r["source"]] for r in self.ms.rows]
        if self.layout:
            K, packed = self.from_layout()
            options = [(K, packed)]
        else:
            options = [(K, ColumnPacker(K, self.band_gap).pack(groups))
                       for K in ([self.want] if self.want else range(3, 14))]
        best = None
        for K, packed in options:
            cells_h = max(placed[-1][1] + placed[-1][0].rows for placed in packed if placed)
            cell, length = self.sized(K, cells_h, box_w, room)
            if best is None or cell > best[0]:
                best = (cell, K, length, cells_h, packed)
        cell, K, length, cells_h, packed = best
        self.redraw(length)
        self.columns = K
        cells_w = K * length + (K - 1) * self.column_gap
        print(f"bands: {K} columns, {length} cells long (two repeats need {self.min_length}), cell {cell:.3f}, "
              f"height used {cells_h * cell / room:.0%}, width used {cells_w * cell / box_w:.0%}")
        return (cell, cells_w, cells_h,
                [(b.source, b.strip, ci * (length + self.column_gap), y)
                 for ci, placed in enumerate(packed) for b, y in placed])


class ShapeBlock(Block):
    """Motifs or alphabet sheets at their own size, at the positions of a
    layout file (id,x,y of the ringed mask's corner, made by
    poster_layout.py), or a quick skyline packing when the file is missing
    or lists other charts."""

    def __init__(self, shapes, layout_path, aspect=0.92):
        super().__init__(shapes)
        self.pos = self.read(layout_path)
        if self.pos is None:
            print(f"{layout_path}: missing or out of date; quick packing (run make layouts)")
            self.pos = quick_layout(shapes, width_for(shapes, aspect))

    def read(self, path):
        path = Path(path)
        if not path.exists():
            return None
        with open(path, newline="") as f:
            pos = {r["id"]: (int(r["x"]), int(r["y"])) for r in csv.DictReader(f)}
        return pos if set(pos) == {s.id for s in self.items} else None

    def fit(self, box_w, room):
        cells_w = max(self.pos[s.id][0] + s.w for s in self.items)
        cells_h = max(self.pos[s.id][1] + s.h for s in self.items)
        cell = min(box_w / cells_w, room / cells_h)
        r = Shape.RING
        return (cell, cells_w, cells_h,
                [(s.source, s.values, self.pos[s.id][0] + r, self.pos[s.id][1] + r) for s in self.items])


def rainbow_order(items):
    return sorted(range(len(items)), key=lambda i: (int(items[i]["rank"]), -int(items[i]["h"])))


def quick_layout(shapes, width):
    """Skyline packing in rainbow order (manuscript 1 first), white spread."""
    from pack_overview import MotifSearch
    items = shape_items(shapes, Manuscripts())
    search = MotifSearch(items, width, rainbow=1.0)
    order = rainbow_order(items)
    pos, height = search.place(order)
    pos = search.spread(pos, height, order)
    return {it["id"]: p for it, p in zip(items, pos)}


def width_for(shapes, aspect, slack=1.0):
    """Sheet width (cells) at which a quick rainbow packing is `aspect`
    (height / width) times `slack` tall: the search later makes it shorter."""
    from pack_overview import MotifSearch
    items = shape_items(shapes, Manuscripts())
    order = rainbow_order(items)
    widest = max(s.w for s in shapes)
    lo, hi = widest, max(widest * 4, int((sum(s.w * s.h for s in shapes)) ** 0.5 * 3))
    while hi - lo > 4:
        mid = (lo + hi) // 2
        height = MotifSearch(items, mid, rainbow=1.0).place(order)[1]
        if height / mid > aspect * slack:
            lo = mid
        else:
            hi = mid
    return hi


def shape_items(shapes, ms):
    """Rows for pack_overview.MotifSearch: the ringed masks, ranked by the
    manuscripts' time order (so --rainbow keeps manuscript 1 at the top)."""
    return [{"id": s.id, "source": s.source, "rank": ms.rank(s.source), "w": s.w, "h": s.h,
             "top": " ".join(map(str, s.top)), "bottom": " ".join(map(str, s.bottom))} for s in shapes]


# ── type ────────────────────────────────────────────────────────────────────
class Fonts:
    """Jost (the sites' typeface) from the site's variable WOFF2, cut into
    static TTF weights that reportlab can embed; Helvetica if it is missing."""

    WEIGHTS = {"light": 300, "regular": 400, "medium": 500, "semibold": 600}

    def __init__(self, woff2=None, cache=None):
        self.names = {k: "Helvetica" for k in self.WEIGHTS}
        self.names["medium"] = self.names["semibold"] = "Helvetica-Bold"
        if not woff2 or not Path(woff2).exists():
            print("Jost not found: using Helvetica")
            return
        try:
            from fontTools.ttLib import TTFont as FTFont
            from fontTools.varLib.instancer import instantiateVariableFont
        except ImportError:
            print("fonttools (and brotli) not installed: using Helvetica")
            return
        cache = Path(cache or Path(woff2).parent)
        cache.mkdir(parents=True, exist_ok=True)
        for key, wght in self.WEIGHTS.items():
            ttf = cache / f"Jost-{wght}.ttf"
            if not ttf.exists():
                f = FTFont(woff2)
                inst = instantiateVariableFont(f, {"wght": wght})
                inst.flavor = None
                inst.save(ttf)
            pdfmetrics.registerFont(TTFont(f"Jost-{wght}", str(ttf)))
            self.names[key] = f"Jost-{wght}"

    def __getitem__(self, key):
        return self.names[key]


# ── words ───────────────────────────────────────────────────────────────────
class Words:
    """The poster's text in English or Icelandic."""

    TEXT = {
        "en": dict(
            tldr="A sjónabók is a hand-drawn book of embroidery patterns. Here are {m} manuscripts, dated from 1600s to 1800s.",
            noun={"bands": "bands", "motifs": "motifs", "alphabets": "alphabets"},
            count="{n} {items}",
            item="{when}, {n} {noun}",
            undated="undated",
            unknown="place unknown",
            now_in="now in {place}",
            caption={
                "bands": ("Every band in the ten Icelandic manuscripts of Íslensk sjónabók: borders, edgings and "
                          "upright bands laid flat, each repeated to {length} stitches. "),
                "motifs": ("Every motif and rosette in the ten Icelandic manuscripts of Íslensk sjónabók, each at "
                           "its own size and packed tightly. "),
                "alphabets": ("Every alphabet sheet in the ten Icelandic manuscripts of Íslensk sjónabók, whole "
                              "and packed tightly. "),
            },
            order="One colour per manuscript, numbered in time order from the top. ",
            cyclic=("In patterns with several kinds of stitch the main stitch keeps its colour and the others borrow "
                    "the colours of the manuscripts next to it."),
            shades="Patterns with several kinds of stitch are shown in shades of their colour.",
            credit=("Originals: Þjóðminjasafn Íslands, Reykjavík, and Nationalmuseet, Copenhagen (public domain), published in "
                    "Íslensk sjónabók (Heimilisiðnaðarfélag Íslands, Listaháskóli Íslands, Þjóðminjasafn Íslands, "
                    "2009). Digitised by HiDef Textiles. Arrangement CC BY 4.0 Helga Ingimundardóttir. HiDef "
                    "Textiles, University of Iceland. www.sjonabok.github.io"),
            places={},
        ),
        "is": dict(
            tldr="Sjónabók er handteiknuð bók með útsaumsmynstrum. Hér eru {m} handrit, frá 17. til 19. öld.",
            noun={"bands": "bekkirnir", "motifs": "mynstrin", "alphabets": "stafrófin"},
            items={"bands": "bekkir", "motifs": "mynstur", "alphabets": "stafróf"},
            count="{n} {items}",
            item="{when}, {n} {noun}",
            undated="óársett",
            unknown="staður óþekktur",
            now_in="nú í {place}",
            caption={
                "bands": ("Allir bekkir úr tíu íslenskum handritum Íslenskrar sjónabókar, lagðir flatir, hver "
                          "endurtekinn í {length} spor. "),
                "motifs": ("Öll mynstur og rósir úr tíu íslenskum handritum Íslenskrar sjónabókar, hvert í sinni "
                           "stærð og þétt raðað. "),
                "alphabets": ("Allar stafrófssíður úr tíu íslenskum handritum Íslenskrar sjónabókar, heilar og "
                              "þétt raðaðar. "),
            },
            order="Einn litur fyrir hvert handrit, númeruð í tímaröð ofan frá. ",
            cyclic=("Í mynstrum með fleiri en eina gerð spora heldur aðalsporið lit handritsins en hin fá liti "
                    "handritanna næst því."),
            shades="Mynstur með fleiri en eina gerð spora eru sýnd í ljósari tónum síns litar.",
            credit=("Frumrit: Þjóðminjasafn Íslands og Nationalmuseet, Kaupmannahöfn (almenningseign), birt í "
                    "Íslenskri sjónabók (Heimilisiðnaðarfélag Íslands, Listaháskóli Íslands, Þjóðminjasafn Íslands, "
                    "2009). Skráð stafrænt af HiDef textíll. Uppsetning CC BY 4.0 Helga Ingimundardóttir. "
                    "HiDef textíll, Háskóli Íslands. www.sjonabok.github.io"),
            places={"Copenhagen": "Kaupmannahöfn"},
        ),
    }

    def __init__(self, lang):
        self.lang, self.t = lang, self.TEXT[lang]

    def __getitem__(self, key):
        return self.t[key]

    def items(self, sheet):
        """The plural for a count in the legend ("68 bands", "68 bekkir")."""
        return self.t.get("items", self.t["noun"])[sheet]

    def when(self, r):
        """The manuscript's date in this language."""
        label = r["when_label"]
        if label.startswith("no date"):
            return self.t["undated"]
        if self.lang == "is":
            import re
            label = re.sub(r"(\d+)(st|nd|rd|th) century", r"\1. öld", label)
            label = label.replace("c. ", "um ")
        return label

    def place(self, r):
        place = r["where"]
        if not place:
            return self.t["unknown"]
        place = self.t["places"].get(place, place)
        if r["place_type"].startswith("held here"):
            place = self.t["now_in"].format(place=place)
        return place


# ── the poster ──────────────────────────────────────────────────────────────
class Poster:
    """All sizes are designed for the 49x69 cm opening and scale with the
    window width, so every format is the same picture."""

    DESIGN_WIDTH = 490.0

    def __init__(self, block, sheet, manuscripts, fonts, multi="cyclic", lang="en", length=116):
        self.block, self.sheet, self.ms, self.fonts, self.multi = block, sheet, manuscripts, fonts, multi
        self.words, self.length = Words(lang), length

    # layout in window mm, origin at the window's lower-left corner
    TITLE = 30      # title size (em, mm) at the design width
    MARGIN = 15     # margin on all four sides (mm at the design width; was 30)
    GAP = 4         # least space above and below the patterns (was 9)
    CAP = 0.70      # Jost cap height, share of the em

    def layout(self, fmt):
        """One margin on all four sides of the mount opening: the title's
        cap line, the pattern block's sides and the credit's last line all
        sit the same distance from the card. The block is scaled to fit the
        box between header and footer (bands: the number of columns that
        gives the largest cells); the height left over is shared between the
        space above and below it."""
        L = self.frame(fmt)
        W, H, k, m, header, room, gap_min = (L[x] for x in ("W", "H", "k", "m", "header", "room", "gap_min"))
        footer_top = L["footer_top"]
        box_w = W - 2 * m
        cell, cells_w, cells_h, placed = self.block.fit(box_w, room)
        gap = gap_min + (room - cells_h * cell) / 2
        rule = H - m - header
        L.update(cell=cell, placed=placed, cells_w=cells_w, cells_h=cells_h,
                 x0=m + (box_w - cells_w * cell) / 2, title_base=H - m - self.CAP * self.TITLE * k, rule=rule,
                 y_top=rule - gap, footer_rule=m + footer_top)
        return L

    def frame(self, fmt):
        """Margins, header and footer for a format, and the box left for the
        patterns: box_w x room mm (see box())."""
        W, H = fmt.window
        k = W / self.DESIGN_WIDTH
        m = self.MARGIN * k
        L = dict(k=k, W=W, H=H, m=m, left=m, right=W - m)
        header = self.CAP * self.TITLE * k + 23 * k               # cap line to the rule
        footer_top = self.footer_height(L)                        # rule above the legend to the last baseline
        gap_min = self.GAP * k
        room = H - 2 * m - header - footer_top - 2 * gap_min
        L.update(header=header, footer_top=footer_top, gap_min=gap_min, room=room, box_w=W - 2 * m)
        return L

    def box(self, fmt):
        """Width and height (mm) of the space for the patterns."""
        L = self.frame(fmt)
        return L["box_w"], L["room"]

    def footer_height(self, L):
        """Height of the footer from its rule to the last line, measured by
        drawing it once on a throwaway canvas."""
        import io
        probe = Canvas(io.BytesIO())
        probe.scale(mm, mm)
        return 1000.0 - self.draw_footer(probe, {**L, "footer_rule": 1000.0})

    def draw(self, fmt, path):
        L = self.layout(fmt)
        c = Canvas(str(path), pagesize=(fmt.paper[0] * mm, fmt.paper[1] * mm))
        c.setTitle(f"Sjónabók: {self.sheet} from ten Icelandic pattern manuscripts")
        c.setAuthor("Helga Ingimundardóttir, Háskóli Íslands (HiDef Textiles)")
        c.setSubject("CC BY 4.0. Originals public domain.")
        c.setCreator("sjonabok/posters scripts/posters.py")
        c.scale(mm, mm)
        ax, ay = fmt.origin(fmt.art)
        wx, wy = fmt.origin(fmt.window)
        self.mount_marks(c, fmt, (wx, wy))
        c.setFillColor(HexColor("#ffffff"))
        c.rect(ax, ay, *fmt.art, stroke=0, fill=1)
        c.saveState()
        c.translate(wx, wy)
        self.draw_cells(c, L)
        self.draw_header(c, L)
        self.draw_footer(c, L)
        c.restoreState()
        c.showPage()
        c.save()
        print(f"{path}: {fmt.note}; cell {L['cell']:.3f} mm, "
              f"margin {L['m']:.1f} mm, {len(self.block.items)} {self.sheet}")
        return L

    def mount_marks(self, c, fmt, w0):
        """Corner ticks on the lines of the mount opening, outside the
        artwork, so the card hides them."""
        (wx, wy), (W, H) = w0, fmt.window
        gap = fmt.under + 1.5
        length = min(8.0, min(fmt.origin(fmt.window)) - gap - 1)
        if length <= 1:
            return
        c.setStrokeColor(HexColor("#b0b0b0"))
        c.setLineWidth(0.15)
        for x, sx in ((wx, -1), (wx + W, 1)):
            for y, sy in ((wy, -1), (wy + H, 1)):
                c.line(x + sx * gap, y, x + sx * (gap + length), y)
                c.line(x, y + sy * gap, x, y + sy * (gap + length))

    def draw_cells(self, c, L):
        """Each row of a chart as runs of equal digits, one filled rectangle
        per run; runs overlap the next row by a hair so screens show no seams."""
        cell = L["cell"]
        for source, values, cx, cy in L["placed"]:
            base = HexColor(self.ms.color(source))
            colours = (self.cyclic(values, self.ms.rank(source)) if self.multi == "cyclic"
                       else self.shades(values, base))
            x0 = L["x0"] + cx * cell
            rows = values.shape[0]
            for r, row in enumerate(values):
                y_mm = L["y_top"] - (cy + r + 1) * cell
                x = 0
                while x < len(row):
                    v = row[x]
                    x1 = x
                    while x1 < len(row) and row[x1] == v:
                        x1 += 1
                    if v:
                        c.setFillColor(colours[v])
                        below = r + 1 < rows and values[r + 1, x:x1].all()
                        c.rect(x0 + x * cell, y_mm - (0.04 * cell if below else 0),
                               (x1 - x) * cell, cell * (1.04 if below else 1), stroke=0, fill=1)
                    x = x1

    @staticmethod
    def cyclic_steps(counts):
        """Steps round the colour cycle for marks sorted most used first:
        0 (the manuscript's own colour), +1, -1, then +2 or -2 for the
        fourth, and so on outwards, each sign chosen so that the cells in
        + colours and in - colours stay about equal."""
        steps, plus, minus = [], 0, 0
        for i, n in enumerate(counts):
            if i == 0:
                step = 0
            elif i == 1:
                step = 1
            elif i == 2:
                step = -1
            else:
                size = 2 + (i - 3) // 2
                taken = set(steps)
                options = [st for st in (size, -size) if st not in taken] or [size + 1]
                step = min(options, key=lambda st: abs((plus + n * (st > 0)) - (minus + n * (st < 0))))
            plus += n * (step > 0)
            minus += n * (step < 0)
            steps.append(step)
        return steps

    def cyclic(self, strip, no):
        """Charts with several kinds of mark: the most used mark in the
        manuscript's own colour, the others in the colours of the
        manuscripts round it in the cycle (wrapping from 10 to 1)."""
        marks = [v for v in np.unique(strip) if v]
        order = sorted(marks, key=lambda v: (-np.sum(strip == v), v))
        steps = self.cyclic_steps([int(np.sum(strip == v)) for v in order])
        n = len(self.ms.rows)
        return {v: HexColor(RAINBOW[(no - 1 + st) % n]) for v, st in zip(order, steps)}

    @staticmethod
    def shades(strip, base):
        """One-mark charts: the manuscript colour. Charts with several kinds of
        mark (every cell stitched in another colour): the rarest mark in the
        full colour, more common marks in lighter shades of it."""
        marks = [v for v in np.unique(strip) if v]
        if len(marks) == 1:
            return {marks[0]: base}
        counts = sorted(marks, key=lambda v: (np.sum(strip == v), v))
        out = {}
        for i, v in enumerate(counts):
            t = 0.62 * i / (len(counts) - 1)          # 0 (full) .. 0.62 (pale)
            out[v] = HexColor("#%02x%02x%02x" % tuple(
                round(ch * 255 + (255 - ch * 255) * t) for ch in (base.red, base.green, base.blue)))
        return out

    def used(self):
        """The manuscripts with at least one chart on this poster (no alphabets in 1960-60 or 6950)."""
        return [r for r in self.ms.rows if self.block.count(r["source"])]

    def draw_header(self, c, L):
        k, x, right, base = L["k"], L["left"], L["right"], L["title_base"]
        self.text(c, x, base, "Sjónabók", self.fonts["medium"], self.TITLE * k)
        used = self.used()
        total = sum(self.block.count(r["source"]) for r in used)
        count = self.words["count"].format(n=total, items=self.words.items(self.sheet))
        self.text(c, right, base, count, self.fonts["light"], 8.6 * k, align="right", color=GREY)
        tldr, size = self.words["tldr"].format(m=len(used)), 8.6 * k          # one line: shrink to fit if needed
        size = min(size, size * (right - x) / pdfmetrics.stringWidth(tldr, self.fonts["light"], size))
        self.text(c, x, base - 15 * k, tldr, self.fonts["light"], size)
        c.setStrokeColor(INK)
        c.setLineWidth(0.35 * k)
        c.line(x, L["rule"], right, L["rule"])

    def draw_footer(self, c, L):
        """Draws from the rule (L["footer_rule"]) down; returns the last baseline."""
        k, x0, right = L["k"], L["left"], L["right"]
        width = right - x0
        y = L["footer_rule"] - 6 * k
        c.setStrokeColor(INK)
        c.setLineWidth(0.35 * k)
        c.line(x0, L["footer_rule"], right, L["footer_rule"])
        # legend: one row, one column per manuscript on the sheet; the text
        # shrinks (all entries alike) when the widest line does not fit
        used = self.used()
        col_w = width / max(1, len(used))
        sw = 9 * k
        lines = []
        for r in used:
            nb = self.block.count(r["source"])
            lines.append((r["id"], self.words["item"].format(when=self.words.when(r), n=nb,
                                                             noun=self.words.items(self.sheet)),
                          self.words.place(r)))
        room = col_w - sw - 3 * k - 2 * k
        widest = max([pdfmetrics.stringWidth(a, self.fonts["medium"], 5.0 * k) for a, _, _ in lines]
                     + [pdfmetrics.stringWidth(t, self.fonts["light"], 4.0 * k) for _, b, cc in lines for t in (b, cc)]
                     + [1e-6])
        f = min(1.0, room / widest)
        for i, (r, (name, item, place)) in enumerate(zip(used, lines)):   # number and colour stay those of all ten
            gx = x0 + i * col_w
            gy = y - 9 * k
            c.setFillColor(HexColor(r["color"]))
            c.rect(gx, gy - sw + 4 * k, sw, sw, stroke=0, fill=1)
            self.text(c, gx + sw / 2, gy - sw / 2 + 2.4 * k, str(r["no"]), self.fonts["semibold"],
                      4.4 * k, align="center", color=HexColor("#ffffff"))
            tx = gx + sw + 3 * k
            self.text(c, tx, gy, name, self.fonts["medium"], 5.0 * k * f)
            self.text(c, tx, gy - 6.0 * k * f, item, self.fonts["light"], 4.0 * k * f, color=GREY)
            self.text(c, tx, gy - 11.2 * k * f, place, self.fonts["light"], 4.0 * k * f, color=GREY)
        # caption and credit
        cy = y - 9 * k - 11.2 * k * f - 22.8 * k              # as far below the legend as before
        caption = self.words["caption"][self.sheet].format(length=getattr(self.block, "length", self.length)) + self.words["order"] + self.words[self.multi]
        cy = self.paragraph(c, x0, cy, width, caption, self.fonts["regular"], 4.4 * k, 6.4 * k)
        credit = self.words["credit"]
        return self.paragraph(c, x0, cy - 3 * k, width, credit, self.fonts["light"], 3.5 * k, 5.0 * k,
                              color=GREY) + 5.0 * k

    # text helpers; sizes in mm of em (1 pt = 0.3528 mm)
    @staticmethod
    def text(c, x, y, s, font, size_mm, align="left", color=INK):
        c.setFillColor(color)
        c.setFont(font, size_mm)
        {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}[align](x, y, s)

    def paragraph(self, c, x, y, width, s, font, size_mm, leading, color=INK):
        words, line = s.split(" "), ""
        lines = []
        for w in words:
            trial = (line + " " + w).strip() if w else line + " "
            if pdfmetrics.stringWidth(trial, font, size_mm) > width and line:
                lines.append(line)
                line = w
            else:
                line = trial
        lines.append(line)
        for ln in lines:
            self.text(c, x, y, ln, font, size_mm, color=color)
            y -= leading
        return y


SHEETS = ("bands", "motifs", "alphabets")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("txt_dir", help="one-mark charts (patterns/min)")
    ap.add_argument("out_dir", help="folder for poster-<sheet>-<format>-<lang>.pdf")
    ap.add_argument("--extra", action="append", default=[], help="more chart folders (patterns/colour)")
    ap.add_argument("--alphabets", help="whole alphabet sheets (patterns/alphabets)")
    ap.add_argument("--sheet", action="append", choices=SHEETS, help="which posters (repeatable; default all)")
    ap.add_argument("--layouts", default=str(REPO / "layouts"), help="folder with motifs.csv and alphabets.csv")
    ap.add_argument("--format", action="append", choices=sorted(FORMATS), help="paper and mount (repeatable)")
    ap.add_argument("--length", type=int, default=bg.BAND_LENGTH, help="cells of each band shown")
    ap.add_argument("--multi", choices=["cyclic", "shades"], default="cyclic",
                    help="colours for charts with several kinds of mark")
    ap.add_argument("--lang", action="append", choices=sorted(Words.TEXT),
                    help="language of the text (repeatable; default en and is)")
    ap.add_argument("--png", type=float, metavar="DPI", help="also draw a PNG preview of each PDF at DPI (pypdfium2)")
    ap.add_argument("--band-columns", type=int, help="columns of bands (default: the number that gives the largest cells)")
    ap.add_argument("--suffix", default="", help="added to the file names")
    ap.add_argument("--font", help="Jost variable WOFF2 (the site's styles/jost/jost-latin-wght-normal.woff2)")
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ms = Manuscripts()
    sheets = args.sheet or list(SHEETS)
    corpus = Corpus(args.txt_dir, args.extra, args.alphabets if "alphabets" in sheets else None, args.length, ms)
    fonts = Fonts(args.font, REPO / "build" / "poster-fonts")
    for sheet in sheets:
        items = corpus.sheets[sheet]
        if not items:
            print(f"no {sheet}: skipped")
            continue
        if sheet == "bands":
            block = BandBlock(items, args.length, ms, layout_path=Path(args.layouts) / "bands.csv",
                              columns=args.band_columns)
        else:
            w, h = Poster(Block(items), sheet, ms, fonts).box(FORMATS[(args.format or ["ikea50x70-a2"])[0]])
            block = ShapeBlock(items, Path(args.layouts) / f"{sheet}.csv", aspect=h / w)
        for lang in args.lang or ["en", "is"]:
            poster = Poster(block, sheet, ms, fonts, multi=args.multi, lang=lang, length=args.length)
            for name in args.format or ["ikea50x70-a2"]:
                pdf = out / f"poster-{sheet}-{name}-{lang}{args.suffix}.pdf"
                poster.draw(FORMATS[name], pdf)
                if args.png:
                    to_png(pdf, pdf.with_suffix(".png"), args.png)


def to_png(pdf, png, dpi):
    """PNG preview of a one-page PDF, with pypdfium2 (a pip wheel), so the
    site build needs no poppler."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf))
    doc[0].render(scale=dpi / 72).to_pil().convert("RGB").save(png, optimize=True)
    doc.close()


if __name__ == "__main__":
    main()
