# Development commands
.PHONY: install format lint format-check typecheck security test check pre-commit-install pre-commit-check radon-cc radon-mi

install:
	poetry install

format:
	poetry run ruff check --fix src tests
	poetry run ruff format src tests

lint:
	poetry run ruff check src tests

format-check:
	poetry run ruff format --check src tests

typecheck:
	poetry run mypy src

security:
	poetry run bandit -r src

test:
	poetry run pytest

check: lint format-check typecheck security test

pre-commit-install:
	poetry run pre-commit install

pre-commit-check:
	poetry run pre-commit run --all-files

radon-cc:
	poetry run radon cc src -s -a

radon-mi:
	poetry run radon mi src -s
