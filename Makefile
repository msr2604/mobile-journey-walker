PY ?= .venv/bin/python
# The shared types. Not on PyPI yet: from GitHub by default, or a local checkout with
#   make setup CORE="-e ../mobile-journey-core"
CORE ?= git+https://github.com/msr2604/mobile-journey-core

.PHONY: setup check lint types test

setup:            ## create the virtual environment and install with the dev tools
	python3 -m venv .venv
	$(PY) -m pip install $(CORE)
	$(PY) -m pip install -e ".[dev]"

check: lint types test   ## everything CI runs

lint:
	$(PY) -m ruff check src tests

types:
	$(PY) -m mypy

test:
	$(PY) -m pytest
