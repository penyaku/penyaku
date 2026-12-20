# One-command verification: reproducible install, tests, build.
.PHONY: help verify test build lock fixtures clean

UV ?= uv
PYTEST_ARGS ?= -q

help:
	@echo "make verify    uv sync --locked + pytest + uv build (the one command to trust)"
	@echo "make test      pytest (PYTEST_ARGS=\"-k sign -x\" to narrow)"
	@echo "make build     build wheel and sdist into dist/"
	@echo "make lock      re-resolve uv.lock after changing pyproject.toml"
	@echo "make fixtures  regenerate tests/fixtures (needs soffice)"
	@echo "make clean     remove build artefacts and caches"

verify:
	$(UV) sync --locked
	$(UV) run pytest $(PYTEST_ARGS)
	$(UV) build

test:
	$(UV) sync --locked
	$(UV) run pytest $(PYTEST_ARGS)

build:
	$(UV) build

lock:
	$(UV) lock

fixtures:
	$(UV) sync --locked
	$(UV) run python scripts/make_fixtures.py

clean:
	rm -rf dist .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
