PY ?= python3

.PHONY: check
check:  ## everything CI runs: lint, shell lint, tests (incl. doc-drift lints)
	$(PY) -m ruff check scripts tests
	shellcheck scripts/*.sh
	$(PY) -m pytest -q
