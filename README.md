# Sjónabók posters

Posters from the ten Icelandic pattern manuscripts of Íslensk sjónabók: **bands**,
**motifs** and **alphabets**, each in English and Icelandic. They are shown at
<https://sjonabok.github.io/posters/>, which
the [Explore page](https://sjonabok.github.io/explore.html) embeds.

The `noora-a2` format fills a 42x59.4 cm A2 frame without a mount. Run
`make all FORMATS=noora-a2` for the full-sheet poster set; the band layout uses
six columns by default.

## Make

    make init      # fetch digitiser/ and data/ (the 50 dataset repos)
    make all       # everything: layouts (long), posters, mock-ups, poster page
    make posters   # print PDFs + PNGs from the committed layouts -> out/
    make pages     # mock-ups -> WebP in site/img -> poster page (Quarto) -> docs/

Longer or shorter layout runs: `make all LAYOUT_TIME=7200` (seconds per poster;
each run carries on from the last layout). One poster only: `make sheet-motifs`.

## What is in git

- `layouts/*.csv`: the solved layouts (bands: column per band; motifs and
  alphabets: x, y and packing order). Commit these after a run.
- `site/`: the poster page (Quarto) and its WebP mock-ups in `site/img`. Commit
  the pictures after `make web`. GitHub Actions renders the page and publishes it
  on every push to main (`.github/workflows/pages.yml`); `docs/` is only a local preview.
- Not in git: the PDFs and full-size PNGs in `out/`; `make posters` remakes them.

## Needs

Python with `requirements.txt` (`gurobipy` and a Gurobi licence for the band
layout; without it the bands use a quick packing), Quarto for `make pages`.

## Rights

Originals public domain (Þjóðminjasafn Íslands; N.453.a at Nationalmuseet).
Arrangement CC BY 4.0 Helga Ingimundardóttir. HiDef Textiles, University of Iceland.
