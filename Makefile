.PHONY: install test lint simulate golden demo

install:
	pip install -e ".[dev]"

test:
	pytest

lint:
	ruff check . && ruff format --check .

simulate:
	pm-dispatch simulate --out docs

golden:
	pm-dispatch golden

demo:
	pm-dispatch agent --day 260 --limit 6
