.PHONY: build check test serve watch stats explain clean

build:
	python3 -m desmos_music

check:
	python3 -m desmos_music --check

test:
	python3 -m pytest -q

serve:
	python3 -m desmos_music serve

watch:
	python3 -m desmos_music watch

stats:
	python3 -m desmos_music stats

# make explain SONG=arrakis   (prints the graph's lines as plain text)
SONG ?= dune_one
explain:
	python3 -m desmos_music explain songs/$(SONG).json

clean:
	rm -f build/*.json build/*.console.js
