# Sjónabók posters

Print-ready posters set from Íslensk sjónabók, and the layout optimisation
(Gurobi) behind the overview sheets on the
[Explore page](https://sjonabok.github.io/explore.html).

The charts come from [sjonabok/data](https://github.com/sjonabok/data) (submodule `data/`,
which pins every dataset repo at `data/<id>`). The public digitiser,
[sjonabok/digitiser](https://github.com/sjonabok/digitiser) (submodule `digitiser/`), supplies
the code that assembles and measures them. Web pictures of the posters
are shown on this repository's own page, <https://sjonabok.github.io/posters/> (`site/`,
rendered by Quarto into `docs/`: GitHub Pages serves main `/docs`), which the Explore page
embeds in an iframe. The print PDFs are made with `make posters` (in `out/`, not committed).

## The posters

Three posters, each in English and Icelandic: **bands**, **motifs** (motifs and
rosettes at their own size) and **alphabets** (whole alphabet
sheets). Motifs and alphabets are packed to the shape of the space between the
poster's header and footer (about 34x32 cm on the A2) by `make layouts`; the
layouts are committed in `layouts/`. Without them the posters use a quick packing.

## The band poster

Every band that repeats in the ten Icelandic manuscripts, laid flat and repeated
as far as the cell size allows (at least two repeats of the widest band), packed into columns so each manuscript ends about level. One
colour per manuscript, numbered in time order from the top (`digitiser/gallery/map/manuscripts.csv`).
Title "Sjónabók", a line on what a sjónabók is, legend, caption and credit, in
English and Icelandic.

- Default format `ikea50x70-a2`: an A2 sheet for an IKEA 50x70 frame with its own
  white mount (opening about 39x49 cm). The card hides the paper's edge.
- One equal margin from the mount edge on all four sides; the artwork runs 5 mm
  under the card, and grey corner ticks under the card mark the opening.
- Bands with several kinds of stitch: `MULTI=cyclic` (default) keeps the main
  stitch in the manuscript's colour and gives the others the colours next to it
  in the cycle (+1, -1, then +-2 so + and - cover about as many cells);
  `MULTI=shades` uses lighter shades of the manuscript's colour.

## Make

    make all                          # layouts (long) + posters + mock-ups + web previews
    make init                         # digitiser/, data/ and the datasets in it (never --recursive)
    make layouts LAYOUT_TIME=3600     # bands: Gurobi; motifs, alphabets: local search -> layouts/
    make posters                      # out/poster-<sheet>-<format>-<lang>.pdf + .png
    make mockups                      # out/...-framed.png, a drawn black frame with mount
    make web                          # WebP pictures into site/img
    make pages                        # web + the poster page (Quarto) into docs/
    make overview                     # Explore page overview layouts -> digitiser/gallery/layout/

Options: `FORMATS`, `LANGS`, `MULTI`, `DPI`, `JOST` (the site's Jost WOFF2;
Helvetica without it), `MOCKUP_PHOTO`.

## Rights

Originals public domain (Þjóðminjasafn Íslands; N.453.a at Nationalmuseet).
Poster arrangement CC BY 4.0, Helga Ingimundardóttir, Háskóli Íslands (HiDef Textiles).
