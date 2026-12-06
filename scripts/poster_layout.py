#!/usr/bin/env python3
"""Optimise the poster layouts: bands (Gurobi), motifs and alphabets (local search).

Bands: the number of columns that gives the largest cells, then the
Gurobi model of pack_overview.py (BandPacker) shares each manuscript's bands
over the columns so the colour changes run straight across; writes
layouts/bands.csv (id,column). Needs gurobipy and a licence; skipped without.

Motifs and alphabets:

The space between a poster's header and footer is box_w x room mm (about
34x32 cm, width:height 13:12, on the A2 for an IKEA 50x70 frame). This
picks the sheet width in cells at which the charts, packed as on the
Explore page (stitches + a one-cell clear ring, outlines interlocking), fill
that shape, then runs the seeded local search of pack_overview.py with a
pull towards rainbow order (manuscript 1 at the top) and writes
layouts/<sheet>.csv (id,x,y), which posters.py reads. Long runs write the
best layout every --checkpoint seconds.

    python3 scripts/poster_layout.py digitiser/patterns/min layouts --extra digitiser/patterns/colour \
        --alphabets digitiser/patterns/alphabets --sheet motifs --time 600
"""
import argparse
import csv
from pathlib import Path

import posters as P
from pack_overview import BandPacker, MotifSearch, gp


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("txt_dir")
    ap.add_argument("out_dir", help="layouts/")
    ap.add_argument("--extra", action="append", default=[])
    ap.add_argument("--alphabets")
    ap.add_argument("--sheet", action="append", choices=["bands", "motifs", "alphabets"])
    ap.add_argument("--format", default="ikea50x70-a2", choices=sorted(P.FORMATS))
    ap.add_argument("--time", type=float, default=600, help="seconds of local search per sheet")
    ap.add_argument("--checkpoint", type=float, default=3600)
    ap.add_argument("--band-columns", type=int, help="columns of bands (as posters.py --band-columns)")
    ap.add_argument("--rainbow", type=float, default=1.0)
    ap.add_argument("--slack", type=float, default=1.06,
                    help="start this much taller than the box; the search then makes it shorter")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ms = P.Manuscripts()
    sheets = args.sheet or ["bands", "motifs", "alphabets"]
    corpus = P.Corpus(args.txt_dir, args.extra, args.alphabets if "alphabets" in sheets else None, 116, ms)
    fonts = P.Fonts(None)
    for sheet in sheets:
        if sheet == "bands":
            bands = P.BandBlock(corpus.sheets["bands"], 116, ms, columns=args.band_columns)
            w, h = P.Poster(bands, sheet, ms, fonts).box(P.FORMATS[args.format])
            bands.fit(w, h)                                   # quick packing picks the number of columns
            if gp is None:
                print("bands: gurobipy not installed; skipped (the posters use the quick column packing)")
                continue
            # Gurobi for the best number of columns and its neighbours; keep
            # the one whose tallest column gives the largest cells
            ks = [args.band_columns] if args.band_columns else [k for k in (bands.columns - 1, bands.columns,
                                                                             bands.columns + 1) if k >= 2]
            # warm start: the last run's columns, for the same number of columns
            prev = {r["id"]: int(r["column"]) for r in read_csv(out / "bands.csv")}
            ids = {b.p.id for b in bands.items}
            prev = prev if set(prev) == ids else {}
            best = None
            for k in ks:
                print(f"bands: {len(bands.items)} bands in {k} columns, Gurobi {args.time / len(ks):.0f} s", flush=True)
                trial = out / f"bands-{k}.csv"
                start = prev if prev and max(prev.values()) + 1 == k else None
                if start:
                    print(f"bands: warm start from the last run ({k} columns)", flush=True)
                tall = BandPacker(bands.items_csv(), k, start).run(trial, args.time / len(ks))
                cell, length = bands.sized(k, tall - bands.band_gap, w, h)
                print(f"bands: {k} columns: tallest {tall} cells, cell {cell:.3f} mm, {length} cells long", flush=True)
                if best is None or cell > best[0]:
                    best = (cell, k, trial)
            best[2].replace(out / "bands.csv")
            for k in ks:
                (out / f"bands-{k}.csv").unlink(missing_ok=True)
            print(f"bands: {best[1]} columns, cell {best[0]:.3f} mm -> {out / 'bands.csv'}", flush=True)
            continue
        shapes = corpus.sheets[sheet]
        w, h = P.Poster(P.Block(shapes), sheet, ms, fonts).box(P.FORMATS[args.format])
        width = P.width_for(shapes, h / w, args.slack)
        print(f"{sheet}: {len(shapes)} charts, box {w:.0f}x{h:.0f} mm (h/w {h / w:.3f}), sheet width {width} cells",
              flush=True)
        search = MotifSearch(P.shape_items(shapes, ms), width, seed=args.seed, rainbow=args.rainbow)
        rows = read_csv(out / f"{sheet}.csv")
        if rows and rows[0].get("order"):
            previous = {r["id"]: int(r["order"]) for r in rows}
        else:   # an older layout without its order: read it top to bottom, left to right
            ranked = sorted(rows, key=lambda r: (int(r["y"]), int(r["x"])))
            previous = {r["id"]: k for k, r in enumerate(ranked)}
        search.run(out / f"{sheet}.csv", args.time, args.checkpoint, previous)


def read_csv(path):
    """Rows of an earlier layout, or none."""
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


if __name__ == "__main__":
    main()
