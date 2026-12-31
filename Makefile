# Ankimon dev harness — one-command setup, verify, and tooling.
# Dev-only: the shipped .ankiaddon is built from src/Ankimon/ only; none of this ships.
.DEFAULT_GOAL := help
.PHONY: help setup check doctor tier2 verify social-install social-build social-watch social-dev
PYTHON ?= python3

help: ## show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  make %-8s %s\n", $$1, $$2}'

setup: ## one-time: fetch the poke_engine submodule (Tier-1 needs nothing else)
	git submodule update --init --recursive

check: setup ## run the full Tier-1 harness gate (no Anki/Qt) — exactly what CI runs
	python3 harness/check.py

doctor: ## diagnose the dev environment (python version, submodule)
	python3 harness/check.py --doctor

tier2: ## one-time: build the offscreen-Qt env for Tier-2 (real windows)
	bash harness/setup_tier2.sh

verify: setup ## run ruff, Tier-1 harness, and full pytest suite before committing
	ruff check --config ci_ruff_check.toml src/ tests/ harness/
	$(PYTHON) harness/check.py
	$(PYTHON) -m pytest tests/

social-install: ## one-time: install npm deps for the social sidebar UI
	cd social-frontend && npm ci

social-build: ## build Svelte/Tailwind bundle into src/Ankimon/social/web/
	cd social-frontend && npm run build

social-watch: ## auto-rebuild social sidebar bundle on file save
	cd social-frontend && npm run watch

social-dev: ## preview the social sidebar UI in browser with mock data
	cd social-frontend && npm run dev
