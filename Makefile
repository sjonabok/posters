# Sjónabók posters (private). Print-ready posters set from the charts in
# sjonabok/data (submodule data/, which pins every dataset repo at data/<id>),
# read and measured by the public digitiser (sjonabok/digitiser, submodule
# digitiser/, used for its code only).
# The print PDFs stay in this repository; only web-friendly pictures go on
# sjonabok.github.io (make web).
#
# make all      : per sheet, in parallel: layout (long: Gurobi or local search),
#                 then poster, mock-up and web picture as soon as it is laid out
# make init     : fetch digitiser/, data/ and the dataset repos in data/ (never
#                 --recursive)
# make patterns : the digitiser assembles the charts from data/
# make layouts  : poster layouts -> layouts/*.csv (commit them): bands by Gurobi
#                 (needs gurobipy and a licence), motifs and alphabets by local
#                 search; LAYOUT_TIME seconds each, best so far saved hourly
# make posters  : bands, motifs and alphabets posters, vector PDF + PNG preview
#                 per format and language -> out/
# make mockups  : each poster in a drawn frame with a white mount -> out/
# make web      : WebP copies of the framed posters into site/img
# make pages    : web, then the poster page (Quarto) into docs/ for GitHub Pages
# make overview : optimise the Explore page's overview layouts (bands: Gurobi,
#                 needs gurobipy and a licence; motifs: local search) and write
#                 them into digitiser/gallery/layout/ (commit them there by PR)
# make clean

DIGITISER ?= digitiser
DATA ?= $(CURDIR)/data
# the site checkout (sjonabok/sjonabok.github.io), next to this one
SITE ?= $(firstword $(wildcard ../gallery ../sjonabok.github.io) ../sjonabok.github.io)
OUT ?= out
# Formats (scripts/posters.py FORMATS): noora-a2 = full A2 print in a
# 42x59.4 frame without a mount; ikea50x70-a2 = A2 sheet for an IKEA
# 50x70 frame with its own mount (opening about 39x49 cm); rodalm-a1 = A1 for
# RÖDALM 61x91 with its own mount (49x69); a2 = A2 for a mount cut to 40x56.3;
# 50x70 = 50x70 cm print for RÖDALM's mount.
FORMATS ?= ikea50x70-a2
LANGS ?= en is
# Bands with several kinds of stitch: cyclic = main stitch in the manuscript's
# colour, the others in the colours next to it (+1, -1, then +-2 balancing the
# cells); shades = lighter shades of the manuscript's colour.
MULTI ?= cyclic
# Columns of bands: empty = the number that gives the largest cells (bands as
# long as the cell size allows, at least two repeats of the widest band);
# make layouts tries Gurobi on that number and its neighbours
BAND_COLUMNS ?= 6
BANDCOLS = $(if $(BAND_COLUMNS),--band-columns $(BAND_COLUMNS))
DPI ?= 72
JOST ?= $(SITE)/styles/jost/jost-latin-wght-normal.woff2
# web pictures go to this repo's own page (site/, rendered into docs/ for
# GitHub Pages: https://sjonabok.github.io/posters/), which the Explore page
# of sjonabok.github.io shows in an iframe
WEB ?= site/img
WEB_WIDTH ?= 1400
# MOCKUP_PHOTO=<frame photo with an empty grey opening> also pastes the English
# poster into that photo (keep the photo out of the repository)
MOCKUP_FORMAT ?= ikea50x70-a2
PACK_TIME ?= 600
LAYOUT_TIME ?= 1800
SHEETS ?= bands motifs alphabets
PATTERNS = $(DIGITISER)/patterns
CHARTS = $(PATTERNS)/min --extra $(PATTERNS)/colour --alphabets $(PATTERNS)/alphabets

export DIGITISER

init:
	git submodule update --init --depth 1 $(DIGITISER) data
	git -C data submodule update --init --depth 1

patterns:
	@test -f $(DIGITISER)/Makefile -a -f data/thjms1105/books/charts.csv || "$(MAKE)" init
	"$(MAKE)" -C $(DIGITISER) patterns DATA_DIR="$(DATA)"

posters: patterns
	python3 scripts/posters.py $(CHARTS) $(OUT) $(foreach s,$(SHEETS),--sheet $(s)) \
		$(foreach f,$(FORMATS),--format $(f)) $(foreach l,$(LANGS),--lang $(l)) \
		--font $(JOST) --multi $(MULTI) --png $(DPI) $(BANDCOLS)

mockups: posters
	for s in $(SHEETS); do for f in $(FORMATS); do for l in $(LANGS); do \
		python3 scripts/poster_mockup.py $(OUT)/poster-$$s-$$f-$$l.png $$f $(OUT)/poster-$$s-$$f-$$l-framed.png --dpi $(DPI); \
	done; done; done
	$(if $(MOCKUP_PHOTO),python3 scripts/poster_mockup.py $(OUT)/poster-bands-$(MOCKUP_FORMAT)-en.png $(MOCKUP_FORMAT) \
		$(OUT)/poster-bands-$(MOCKUP_FORMAT)-en-photo.png --photo $(MOCKUP_PHOTO))

web: mockups
	python3 scripts/web_images.py $(OUT) $(WEB) --width $(WEB_WIDTH)

# make pages: the swipe gallery (site/index.qmd) with the web pictures -> docs/
pages: web render

render:
	quarto render site

# all: the three sheets side by side (one job each): each lays out its poster
# and draws it (PDF, PNG, mock-up, web picture) as soon as its layout is done,
# so the motif and alphabet posters do not wait for Gurobi on the bands
all: patterns
	"$(MAKE)" -j $(words $(SHEETS)) $(addprefix sheet-,$(SHEETS))
	"$(MAKE)" render

sheet-%:
	python3 scripts/poster_layout.py $(CHARTS) layouts --sheet $* \
		--format $(firstword $(FORMATS)) --time $(LAYOUT_TIME) $(BANDCOLS)
	"$(MAKE)" web SHEETS=$*

layouts: patterns
	python3 scripts/poster_layout.py $(CHARTS) layouts $(foreach s,$(SHEETS),--sheet $(s)) \
		--format $(firstword $(FORMATS)) --time $(LAYOUT_TIME) $(BANDCOLS)

overview: patterns
	"$(MAKE)" -C $(DIGITISER) gallery-data DATA_DIR="$(DATA)"
	python3 scripts/pack_overview.py bands  $(DIGITISER)/gallery/patterns/overview-band-items.csv  $(DIGITISER)/gallery/layout/bands.csv  --time $(PACK_TIME)
	python3 scripts/pack_overview.py motifs $(DIGITISER)/gallery/patterns/overview-motif-items.csv $(DIGITISER)/gallery/layout/motifs.csv --time $(PACK_TIME) --rainbow 1
	"$(MAKE)" -C $(DIGITISER) gallery-data DATA_DIR="$(DATA)"

clean:
	rm -rf $(OUT) build

.PHONY: all init patterns layouts posters mockups web pages render overview clean
