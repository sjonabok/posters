#!/usr/bin/env python3
"""Web-friendly copies of the framed posters for sjonabok.github.io: WebP,
at most --width pixels wide. Only these go public; the print PDFs stay here.

    python3 scripts/web_images.py out/ ../sjonabok.github.io/img/posters --width 900
"""
import argparse
from pathlib import Path

from PIL import Image


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out_dir", help="folder with poster-bands-*-framed.png")
    ap.add_argument("web_dir", help="where the WebP files go (the site's img/posters)")
    ap.add_argument("--width", type=int, default=900)
    ap.add_argument("--quality", type=int, default=82)
    args = ap.parse_args()
    web = Path(args.web_dir)
    web.mkdir(parents=True, exist_ok=True)
    for png in sorted(Path(args.out_dir).glob("poster-bands-*-framed.png")):
        im = Image.open(png).convert("RGB")
        if im.width > args.width:
            im = im.resize((args.width, round(im.height * args.width / im.width)), Image.LANCZOS)
        dest = web / (png.stem.replace("-framed", "") + ".webp")
        im.save(dest, "WEBP", quality=args.quality, method=6)
        print(dest, f"{dest.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
