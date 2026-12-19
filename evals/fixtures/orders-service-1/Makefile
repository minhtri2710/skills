.PHONY: setup test lint

setup:
	python -m venv .venv && .venv/bin/pip install -r requirements.txt
	.venv/bin/python -m orders.seed

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check . && .venv/bin/black --check .
