#!/usr/bin/env python3
"""Web-friendly copies of the framed posters for sjonabok.github.io: WebP,
at most --width pixels wide. Only these go public; the print PDFs stay here.

    python3 scripts/web_images.py out/ ../sjonabok.github.io/img/posters --width 900
"""
import argparse
from pathlib import Path

from PIL import Image


def self_crop(im, margin):
    """Cut the wall down to a thin margin round the frame (the frame is the
    dark part of the picture), so the poster is as large as it can be."""
    from PIL import ImageOps
    dark = ImageOps.invert(im.convert("L")).point(lambda v: 255 if v > 120 else 0)
    box = dark.getbbox()
    if not box:
        return im
    pad = round((box[2] - box[0]) * margin)
    return im.crop((max(0, box[0] - pad), max(0, box[1] - pad),
                    min(im.width, box[2] + pad), min(im.height, box[3] + pad)))


def web_name(stem):
    """poster-bands-ikea50x70-a2-en-framed -> poster-bands-en: the site names
    no frame or paper size."""
    parts = stem.replace("-framed", "").split("-")
    return "-".join([parts[0], parts[1], parts[-1]])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out_dir", help="folder with poster-*-framed.png")
    ap.add_argument("web_dir", help="where the WebP files go (the site's img/posters)")
    ap.add_argument("--width", type=int, default=900)
    ap.add_argument("--quality", type=int, default=82)
    ap.add_argument("--margin", type=float, default=0.03, help="wall kept round the frame, share of its width")
    args = ap.parse_args()
    web = Path(args.web_dir)
    web.mkdir(parents=True, exist_ok=True)
    for png in sorted(Path(args.out_dir).glob("poster-*-framed.png")):
        im = self_crop(Image.open(png).convert("RGB"), args.margin)
        if im.width > args.width:
            im = im.resize((args.width, round(im.height * args.width / im.width)), Image.LANCZOS)
        dest = web / (web_name(png.stem) + ".webp")
        im.save(dest, "WEBP", quality=args.quality, method=6)
        print(dest, f"{dest.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
