# Task runner for drewbert.
#
# `make fix`     — auto-apply formatting and lint fixes (mutates source).
# `make check`   — verify formatting, lint, types, and tests (read-only).
#                  Safe to wire into CI.
# `make pre-pr`  — fix-then-check; what to run before opening a PR.
#
# Targets are intentionally simple wrappers around `uv run <tool>` so that
# the canonical invocation lives here, not scattered across docs.

.PHONY: fix check pre-pr fmt lint type test profile harness-match-vs-main harness-sprt-vs-main harness-gauntlet-stockfish

fix:
	uv run ruff format
	uv run ruff check --fix

check: fmt lint type test

fmt:
	uv run ruff format --check

lint:
	uv run ruff check

type:
	uv run pyright

test:
	uv run pytest -m "not slow"

pre-pr: fix check

# Time a fixed-depth search over a position suite and print a cProfile breakdown; see benchmarks/search/README.md.
profile:
	uv run python benchmarks/search/run.py

# Stockfish skill levels for the gauntlet; override with e.g. `make harness-gauntlet-stockfish SF_LEVELS="0 1 2"`.
SF_LEVELS ?= 0 1 2 3 4 5

harness-gauntlet-stockfish:
	uv run scripts/harness.py --gauntlet --drewbert-sha HEAD=drewbert-head --external $(addprefix stockfish-level-,$(SF_LEVELS))

harness-match-vs-main:
	uv run scripts/harness.py --drewbert-sha HEAD=drewbert-head origin/main=drewbert-main

# Merge gate for strength PRs: HEAD vs origin/main until the SPRT accepts or rejects "HEAD is stronger".
# Bounds and the game cap are the SPRT_* constants in scripts/harness.py.
harness-sprt-vs-main:
	uv run scripts/harness.py --sprt --drewbert-sha HEAD=drewbert-head origin/main=drewbert-main
