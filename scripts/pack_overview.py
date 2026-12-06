"""Optimise the overview sheets with Gurobi.

Reads the item files written by build_gallery.py and writes layout files
that build_gallery.py then uses instead of its simple packing:

    python scripts/pack_overview.py bands  digitiser/gallery/patterns/overview-band-items.csv  digitiser/gallery/layout/bands.csv
    python scripts/pack_overview.py motifs digitiser/gallery/patterns/overview-motif-items.csv digitiser/gallery/layout/motifs.csv

(`make layout`). The layout files live in the digitiser, which reads them;
commit them there through a pull request.

Only this script needs gurobipy (and a licence); the site build does not.

Bands: every band is repeated to the column width and stacked in one of
K columns, so only heights matter. Assign each band to a column so that,
after each source (in order), the column heights are as equal as possible:
colour changes then run straight across and the columns end level.

Motifs (default, no Gurobi needed): skyline packing improved by a seeded
local search over the order (MotifSearch), minimising the height; the
result is then spread so the white is even through the sheet. Long runs
write the best layout every --checkpoint seconds. With --mip:
rectangles (chart + gap) on a strip as wide as the band sheet,
no overlap, no rotation; minimise the height. Colours may mix (--group > 0
adds a weight on each source's vertical span and keeps sources in order).
Non-overlap is added lazily: start with pairs near each other in the
starting layout, solve, add the pairs that clash, repeat.
"""

import argparse
import csv
import itertools
import math

import random
import time

try:                       # only the Gurobi models need it
    import gurobipy as gp
    from gurobipy import GRB
except ImportError:
    gp = GRB = None


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def write(path, fields, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields)
        w.writerows(rows)


class BandPacker:
    """Share each source's bands over the columns (see module docstring)."""

    TALL = 10      # weight of the tallest column against the colour spreads

    def __init__(self, items, columns, start=None):
        self.items, self.K = items, columns
        self.h = [int(r["h"]) for r in items]
        self.rank = [int(r["rank"]) for r in items]
        self.start = start      # id -> column of an earlier run with as many columns (warm start)

    def solve(self, time_limit):
        n, K = len(self.items), self.K
        ranks = sorted(set(self.rank))
        m = gp.Model("bands")
        m.Params.TimeLimit = time_limit
        a = m.addVars(n, K, vtype=GRB.BINARY, name="a")
        if self.start:
            for i, it in enumerate(self.items):
                c = self.start.get(it["id"])
                for k in range(K):
                    a[i, k].Start = 1 if c == k else 0
        for i in range(n):
            m.addConstr(a.sum(i, "*") == 1)
        # C[s, c]: height of column c after the sources up to s
        C = m.addVars(ranks, K, lb=0, name="C")
        hi = m.addVars(ranks, lb=0, name="hi")
        lo = m.addVars(ranks, lb=0, name="lo")
        for k, s in enumerate(ranks):
            for c in range(K):
                m.addConstr(C[s, c] == (C[ranks[k - 1], c] if k else 0)
                            + gp.quicksum(self.h[i] * a[i, c] for i in range(n) if self.rank[i] == s))
                m.addConstr(hi[s] >= C[s, c])
                m.addConstr(lo[s] <= C[s, c])
        # first the tallest column, as short as can be (it sets the cell size
        # on a poster); then straight colour changes: a small spread after
        # every source, the last spread counting double (level bottom)
        m.setObjective(self.TALL * hi[ranks[-1]]
                       + gp.quicksum(hi[s] - lo[s] for s in ranks) + (hi[ranks[-1]] - lo[ranks[-1]]),
                       GRB.MINIMIZE)
        # column symmetry: the first source fills columns in order of height
        first = [i for i in range(n) if self.rank[i] == ranks[0]]
        for c in range(K - 1):
            m.addConstr(gp.quicksum(self.h[i] * a[i, c] for i in first)
                        >= gp.quicksum(self.h[i] * a[i, c + 1] for i in first))
        m.optimize()
        return [next(c for c in range(K) if a[i, c].X > 0.5) for i in range(n)]

    def height(self, col):
        """Height of the tallest column (gaps included) of an assignment."""
        tops = [0] * self.K
        for h, c in zip(self.h, col):
            tops[c] += h
        return max(tops)

    def run(self, out, time_limit):
        col = self.solve(time_limit)
        write(out, ["id", "column"], [(it["id"], c) for it, c in zip(self.items, col)])
        return self.height(col)


class MotifPacker:
    """Strip packing with source order (see module docstring)."""

    def __init__(self, items, width, group=0.0, near=40):
        self.items, self.width, self.group, self.near = items, width, group, near
        self.w = [int(r["w"]) for r in items]
        self.h = [int(r["h"]) for r in items]
        self.rank = [int(r["rank"]) for r in items]
        self.x0 = [int(r["x"]) for r in items]
        self.y0 = [int(r["y"]) for r in items]

    def overlap(self, i, j, x, y, margin=0):
        return (x[i] < x[j] + self.w[j] + margin and x[j] < x[i] + self.w[i] + margin
                and y[i] < y[j] + self.h[j] + margin and y[j] < y[i] + self.h[i] + margin)

    def solve(self, time_limit, rounds):
        n = len(self.items)
        Hmax = max(y + h for y, h in zip(self.y0, self.h))   # the start is feasible
        m = gp.Model("motifs")
        x = m.addVars(n, lb=0, vtype=GRB.INTEGER, name="x")
        y = m.addVars(n, lb=0, vtype=GRB.INTEGER, name="y")
        H = m.addVar(lb=0, name="H")
        for i in range(n):
            x[i].UB = self.width + 3 - self.w[i]            # w includes the gap on the right
            y[i].UB = Hmax - self.h[i]
            m.addConstr(H >= y[i] + self.h[i])
        ranks = sorted(set(self.rank))
        top = m.addVars(ranks, lb=0, name="top")
        bot = m.addVars(ranks, lb=0, name="bot")
        for i in range(n):
            m.addConstr(top[self.rank[i]] <= y[i])
            m.addConstr(bot[self.rank[i]] >= y[i] + self.h[i])
        if self.group > 0:                  # optional: keep sources in order, compact
            for s, t in zip(ranks, ranks[1:]):
                m.addConstr(top[s] <= top[t])
                m.addConstr(bot[s] <= bot[t])
        m.setObjective(H + self.group * gp.quicksum(bot[s] - top[s] for s in ranks), GRB.MINIMIZE)

        added = set()
        pairs = {}

        def side(i, j, xs, ys):
            """(p, q) of the side that separates i and j in a layout."""
            if xs[i] + self.w[i] <= xs[j]:
                return 0, 0
            if xs[j] + self.w[j] <= xs[i]:
                return 1, 0
            if ys[i] + self.h[i] <= ys[j]:
                return 0, 1
            return 1, 1

        Mx, My = self.width + 3, Hmax

        def separate(i, j):
            # two binaries pick one of four sides: (0,0) i left of j, (1,0) j left
            # of i, (0,1) i above j, (1,1) j above i
            p, q = m.addVar(vtype=GRB.BINARY), m.addVar(vtype=GRB.BINARY)
            pairs[i, j] = (p, q)
            m.addConstr(x[i] + self.w[i] <= x[j] + Mx * (p + q))
            m.addConstr(x[j] + self.w[j] <= x[i] + Mx * (1 - p + q))
            m.addConstr(y[i] + self.h[i] <= y[j] + My * (1 + p - q))
            m.addConstr(y[j] + self.h[j] <= y[i] + My * (2 - p - q))
            added.add((i, j))

        # from the start: pairs close together in the starting layout; the
        # rest only when they clash
        for i, j in itertools.combinations(range(n), 2):
            if self.near < 0 or self.overlap(i, j, self.x0, self.y0, self.near):
                separate(i, j)
        best = (self.x0, self.y0)
        clashes = [(i, j) for i, j in itertools.combinations(range(n), 2) if self.overlap(i, j, *best)]
        if clashes:
            raise SystemExit(f"the starting layout has {len(clashes)} overlaps; rebuild the items file")
        if self.near < 0:
            rounds = 1                      # every pair is in the model: one solve
        for k in range(rounds):
            # a complete start: positions, sides of every pair, height and spans
            bx, by = best
            for i in range(n):
                x[i].Start, y[i].Start = bx[i], by[i]
            for (i, j), (p, q) in pairs.items():
                p.Start, q.Start = side(i, j, bx, by)
            H.Start = max(b + h for b, h in zip(by, self.h))
            for s_ in ranks:
                top[s_].Start = min(b for b, r in zip(by, self.rank) if r == s_)
                bot[s_].Start = max(b + h for b, h, r in zip(by, self.h, self.rank) if r == s_)
            m.Params.TimeLimit = time_limit / rounds
            m.optimize()
            if m.SolCount == 0:
                break
            xs = [round(x[i].X) for i in range(n)]
            ys = [round(y[i].X) for i in range(n)]
            bad = [(i, j) for i, j in itertools.combinations(range(n), 2)
                   if (i, j) not in added and self.overlap(i, j, xs, ys, self.near)]
            clash = sum(self.overlap(i, j, xs, ys) for i, j in bad)
            print(f"round {k + 1}: height {max(a + b for a, b in zip(ys, self.h))}, {clash} overlaps")
            if not clash:
                return xs, ys
            for i, j in bad:
                separate(i, j)
        print("no overlap-free solution better than the start; keeping the start")
        return best

    def run(self, out, time_limit, rounds):
        xs, ys = self.solve(time_limit, rounds)
        write(out, ["id", "x", "y"], [(it["id"], a, b) for it, a, b in zip(self.items, xs, ys)])


class MotifSearch:
    """Motif sheet without Gurobi: bottom-left skyline packing of an order
    of the charts, improved by a seeded local search that swaps nearby
    charts in the order and keeps any swap that is no taller. On this sheet
    it beats the MIP, whose bound stays far from any packing."""

    def __init__(self, items, width, gap=3, seed=1, rainbow=0.0):
        self.items, self.W = items, width + gap         # w and h include the gap
        self.w = [int(r["w"]) for r in items]
        self.h = [int(r["h"]) for r in items]
        self.rank = [int(r["rank"]) for r in items]
        self.rng = random.Random(seed)
        self.rainbow = rainbow
        if "top" in items[0]:
            # shaped charts (stitches + clear ring): first and last row per
            # column; the outlines may interlock, the w and h carry no gap
            self.W, self.extra = width, 0
            self.top = [[int(v) for v in r["top"].split()] for r in items]
            self.bottom = [[int(v) for v in r["bottom"].split()] for r in items]
        else:
            self.extra = gap
            self.top = [[0] * w for w in self.w]
            self.bottom = [[h - 1] * w for w, h in zip(self.w, self.h)]
        # where each source belongs, as a share of the height: the middle of
        # its share of the total area, sources in order from the top
        area = [a * b for a, b in zip(self.w, self.h)]
        total, cum, self.target, self.band = sum(area), 0, {}, {}
        for r in sorted(set(self.rank)):
            share = sum(a for a, k in zip(area, self.rank) if k == r) / total
            self.target[r] = cum + share / 2
            self.band[r] = (cum, cum + share)
            cum += share
        # every chart counts in the pull, small ones too (sqrt of area, not area)
        self.weight = [math.sqrt(a) for a in area]

    STRAY = 20      # score per cell a chart sits outside its manuscript's band

    def score(self, pos, height):
        """Height, plus (with --rainbow) two colour terms. The pull: the mean
        distance of each chart's middle from its manuscript's place in the
        rainbow, weighted by the square root of its area so small charts
        count too. The fence: each manuscript owns a horizontal band of the
        sheet (its share of the area, in time order from the top); a chart
        whose middle leaves that band, by more than half its own height,
        costs STRAY per cell, so a red motif among the blues is never
        worth the height it saves."""
        if not self.rainbow:
            return height
        pull = stray = 0.0
        for i in range(len(pos)):
            mid = pos[i][1] + self.h[i] / 2
            r = self.rank[i]
            pull += self.weight[i] * abs(mid - self.target[r] * height)
            lo, hi = self.band[r]
            slack = self.h[i] / 2
            stray += max(0.0, lo * height - slack - mid, mid - hi * height - slack)
        return height + self.rainbow * (pull / sum(self.weight) + self.STRAY * stray)

    def place(self, order):
        """Positions and height of a column-skyline packing of order: each
        chart drops to where its outline first touches what is above."""
        sky = [0] * self.W
        pos, height = [None] * len(order), 0
        for i in order:
            w, top, bot = self.w[i], self.top[i], self.bottom[i]
            cols = [c for c in range(w) if top[c] >= 0]
            best = None
            for x in range(self.W - w + 1):
                y = max(sky[x + c] - top[c] for c in cols)
                if best is None or y < best[0]:
                    best = (y, x)
                    if y == 0:
                        break
            y, x = best
            for c in cols:
                sky[x + c] = y + bot[c] + 1
            pos[i], height = (x, y), max(height, y + self.h[i])
        return pos, height

    def spread(self, pos, height, order):
        """Even out the empty space: every chart also gets its lowest
        position (the same packing dropped to the bottom edge, keeping x),
        and goes halfway between the two. The drop goes in reverse order,
        so charts that share columns keep their order in both and the
        halfway layout cannot overlap; the
        white left at the ragged bottom is spread through the sheet."""
        floor = [height] * self.W
        down = [None] * len(pos)
        for i in reversed(order):
            x, top, bot = pos[i][0], self.top[i], self.bottom[i]
            cols = [c for c in range(self.w[i]) if top[c] >= 0]
            y = min(floor[x + c] - bot[c] - 1 for c in cols)
            for c in cols:
                floor[x + c] = y + top[c]
            down[i] = y
        return [(x, (y + d) // 2) for (x, y), d in zip(pos, down)]

    def rows(self, i):
        """For each row of chart i, its first and last column with stitches
        (None for an empty row); outlines are taken column by column, as in
        place, so a row runs between the outermost columns that cross it."""
        out = []
        for r in range(self.h[i]):
            cols = [c for c in range(self.w[i]) if 0 <= self.top[i][c] <= r <= self.bottom[i][c]]
            out.append((cols[0], cols[-1]) if cols else None)
        return out

    def centre(self, pos):
        """Even out the space across each row too: every chart also gets its
        rightmost position (pushed against the right edge, keeping y, the
        rightmost chart first), and goes halfway between the two, so the
        rows sit centred instead of packed to the left. Halfway between two
        overlap-free layouts with the same left-to-right order cannot overlap."""
        rows = {i: self.rows(i) for i in range(len(pos))}
        wall = {}
        right = [None] * len(pos)
        for i in sorted(range(len(pos)), key=lambda i: -pos[i][0]):
            x, y = pos[i]
            shift = min(wall.get(y + r, self.W) - (x + span[1]) - 1
                        for r, span in enumerate(rows[i]) if span)
            right[i] = x + max(0, shift)
            for r, span in enumerate(rows[i]):
                if span:
                    wall[y + r] = right[i] + span[0]
        return [((x + rx) // 2, y) for (x, y), rx in zip(pos, right)]

    def save(self, out, order):
        pos, height = self.place(order)
        pos = self.centre(self.spread(pos, height, order))
        rank = {i: k for k, i in enumerate(order)}       # kept so a later run can carry on from here
        write(out, ["id", "x", "y", "order"], [(it["id"], *p, rank[i]) for i, (it, p) in enumerate(zip(self.items, pos))])
        return height

    def run(self, out, seconds, checkpoint=3600, previous=None):
        """previous: id -> place in the packing order of an earlier run (the
        layout's order column); that order is one more start, so a new run
        carries on from the last one instead of starting over."""
        n = len(self.items)
        starts = {
            "area": sorted(range(n), key=lambda i: -self.w[i] * self.h[i]),
            "height": sorted(range(n), key=lambda i: (-self.h[i], -self.w[i])),
            "longest side": sorted(range(n), key=lambda i: -max(self.w[i], self.h[i])),
        }
        if self.rainbow:
            starts["rainbow"] = sorted(range(n), key=lambda i: (self.rank[i], -self.h[i]))
        if previous and all(it["id"] in previous for it in self.items):
            starts["previous run"] = sorted(range(n), key=lambda i: previous[self.items[i]["id"]])
        best = min(((self.score(*self.place(o)), name, o) for name, o in starts.items()), key=lambda t: t[0])
        height, order = best[0], best[2]
        print(f"start ({best[1]} first): height {self.place(order)[1] - self.extra}, score {height:.1f}", flush=True)
        bound = sum(a * b for a, b in zip(self.w, self.h)) / self.W
        self.save(out, order)
        t0 = time.time()
        end, next_save, saved = t0 + seconds, t0 + checkpoint, height
        while time.time() < end:
            trial = list(order)
            if self.rng.random() < 0.5:                 # swap a few nearby charts
                for _ in range(self.rng.randint(1, 3)):
                    i = self.rng.randrange(n)
                    j = min(n - 1, i + self.rng.randrange(1, 8))
                    trial[i], trial[j] = trial[j], trial[i]
            else:                                       # move one chart elsewhere in the order
                trial.insert(self.rng.randrange(n), trial.pop(self.rng.randrange(n)))
            pos, ht = self.place(trial)
            h = self.score(pos, ht)
            if h <= height:
                if h < height - 0.5:
                    print(f"{(time.time() - t0) / 60:6.1f} min: height {ht - self.extra}, score {h:.1f}", flush=True)
                height, order = h, trial
            if time.time() >= next_save:
                if height < saved:
                    self.save(out, order)
                    saved = height
                    print(f"checkpoint: wrote {out} (height {self.place(order)[1] - self.extra})", flush=True)
                next_save += checkpoint
        final = self.save(out, order)
        print(f"final height {final - self.extra} cells (lower bound from area {bound - self.extra:.0f})", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sheet", choices=["bands", "motifs"])
    ap.add_argument("items", help="overview-*-items.csv from build_gallery.py")
    ap.add_argument("out", help="layout file to write (gallery/layout/*.csv)")
    ap.add_argument("--time", type=float, default=300, help="seconds for Gurobi")
    ap.add_argument("--columns", type=int, default=8, help="columns on the band sheet")
    ap.add_argument("--width", type=int, default=949, help="motif sheet width in cells (= band sheet)")
    ap.add_argument("--group", type=float, default=0.0, help="weight on each source's vertical span; >0 also keeps sources in order")
    ap.add_argument("--near", type=int, default=-1,
                    help="motifs: separate only pairs this close in the start, more lazily; -1 = all pairs at once")
    ap.add_argument("--mip", action="store_true", help="motifs: use the Gurobi MIP instead of the local search")
    ap.add_argument("--checkpoint", type=float, default=3600, help="motifs: write the best layout so far every this many seconds")
    ap.add_argument("--rainbow", type=float, default=0.0,
                    help="motifs: weight on keeping sources in rainbow order top to bottom (0 = height only)")
    ap.add_argument("--seed", type=int, default=1, help="motifs: seed of the local search")
    ap.add_argument("--rounds", type=int, default=15, help="lazy non-overlap rounds (motifs)")
    args = ap.parse_args()
    items = read(args.items)
    if args.sheet == "bands":
        BandPacker(items, args.columns).run(args.out, args.time)
    elif args.mip:
        MotifPacker(items, args.width, args.group, args.near).run(args.out, args.time, args.rounds)
    else:
        MotifSearch(items, args.width, seed=args.seed, rainbow=args.rainbow).run(args.out, args.time, args.checkpoint)


if __name__ == "__main__":
    main()
