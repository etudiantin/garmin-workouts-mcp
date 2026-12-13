.PHONY: help init clean build test tests lint release

# The virtual environment keeps its executables in Scripts/ on Windows, bin/ elsewhere.
ifeq ($(OS),Windows_NT)
VENV_BIN := .venv/Scripts
else
VENV_BIN := .venv/bin
endif

help:
	@echo "Available targets:"
	@echo "  init     - Create .venv, install the package (editable) and dev dependencies"
	@echo "  test     - Run all tests with coverage"
	@echo "  lint     - Run ruff"
	@echo "  build    - Build the sdist and wheel into dist/"
	@echo "  release  - Build, then upload dist/ to PyPI with twine"
	@echo "  clean    - Remove build artifacts"

init:
	python -m venv .venv
	$(VENV_BIN)/python -m pip install --upgrade pip
	$(VENV_BIN)/python -m pip install -r requirements.txt -e .
	@echo "Environment ready. Activate it with: source $(VENV_BIN)/activate"

clean:
	rm -rf build/ dist/ *.egg-info/
	find . -path ./.venv -prune -o -type d -name __pycache__ -exec rm -rf {} +

build: clean
	python -m build

test:
	python -m pytest tests/ -v --tb=short --cov=garmin_workouts_mcp --cov-report=term-missing

tests: test

lint:
	ruff check .

# Publishes to PyPI: run only for a real release.
release: build
	twine upload dist/*
