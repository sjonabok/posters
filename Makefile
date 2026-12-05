# Sjónabók posters (private). Print-ready posters set from the charts that the
# public digitiser (sjonabok/digitiser, submodule digitiser/) reads and measures.
# The print PDFs stay in this repository; only web-friendly pictures go on
# sjonabok.github.io (make web).
#
# make init     : fetch the digitiser submodule (not recursive)
# make patterns : the digitiser assembles the charts from its dataset repos
# make posters  : vector PDF + PNG preview per format and language -> out/
# make mockups  : each poster in a drawn frame with a white mount -> out/
# make web      : WebP copies of the framed posters into the site's img/posters
# make layout   : optimise the Explore page's overview layouts (bands: Gurobi,
#                 needs gurobipy and a licence; motifs: local search) and write
#                 them into digitiser/gallery/layout/ (commit them there by PR)
# make clean

DIGITISER ?= digitiser
SITE ?= ../sjonabok.github.io
OUT ?= out
# Formats (scripts/poster_bands.py FORMATS): ikea50x70-a2 = A2 sheet for an IKEA
# 50x70 frame with its own mount (opening about 39x49 cm); rodalm-a1 = A1 for
# RÖDALM 61x91 with its own mount (49x69); a2 = A2 for a mount cut to 40x56.3;
# 50x70 = 50x70 cm print for RÖDALM's mount.
FORMATS ?= ikea50x70-a2
LANGS ?= en is
# Bands with several kinds of stitch: cyclic = main stitch in the manuscript's
# colour, the others in the colours next to it (+1, -1, then +-2 balancing the
# cells); shades = lighter shades of the manuscript's colour.
MULTI ?= cyclic
DPI ?= 72
JOST ?= $(SITE)/styles/jost/jost-latin-wght-normal.woff2
WEB ?= $(SITE)/img/posters
WEB_WIDTH ?= 900
# MOCKUP_PHOTO=<frame photo with an empty grey opening> also pastes the English
# poster into that photo (keep the photo out of the repository)
MOCKUP_FORMAT ?= ikea50x70-a2
PACK_TIME ?= 600

export DIGITISER

init:
	git submodule update --init --depth 1 $(DIGITISER)

patterns:
	@test -f $(DIGITISER)/Makefile || $(MAKE) init
	$(MAKE) -C $(DIGITISER) patterns

posters: patterns
	python3 scripts/poster_bands.py $(DIGITISER)/patterns/min $(OUT) --extra $(DIGITISER)/patterns/colour \
		$(foreach f,$(FORMATS),--format $(f)) $(foreach l,$(LANGS),--lang $(l)) \
		--font $(JOST) --multi $(MULTI) --png $(DPI)

mockups: posters
	for f in $(FORMATS); do for l in $(LANGS); do \
		python3 scripts/poster_mockup.py $(OUT)/poster-bands-$$f-$$l.png $$f $(OUT)/poster-bands-$$f-$$l-framed.png --dpi $(DPI); \
	done; done
	$(if $(MOCKUP_PHOTO),python3 scripts/poster_mockup.py $(OUT)/poster-bands-$(MOCKUP_FORMAT)-en.png $(MOCKUP_FORMAT) \
		$(OUT)/poster-bands-$(MOCKUP_FORMAT)-en-photo.png --photo $(MOCKUP_PHOTO))

web: mockups
	python3 scripts/web_images.py $(OUT) $(WEB) --width $(WEB_WIDTH)

layout: patterns
	$(MAKE) -C $(DIGITISER) gallery-data
	python3 scripts/pack_overview.py bands  $(DIGITISER)/gallery/patterns/overview-band-items.csv  $(DIGITISER)/gallery/layout/bands.csv  --time $(PACK_TIME)
	python3 scripts/pack_overview.py motifs $(DIGITISER)/gallery/patterns/overview-motif-items.csv $(DIGITISER)/gallery/layout/motifs.csv --time $(PACK_TIME) --rainbow 1
	$(MAKE) -C $(DIGITISER) gallery-data

clean:
	rm -rf $(OUT) build

.PHONY: init patterns posters mockups web layout clean
