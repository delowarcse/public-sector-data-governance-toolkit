# Shortcuts for Linux and macOS. On Windows, run the govkit command shown in
# each recipe directly: govkit demo works the same everywhere.
PY ?= python
SRC = src tests scripts app

.PHONY: install test lint format demo data full notebooks docs clean

install:  ## the package, with the tools for tests, docs and the web app
	$(PY) -m pip install -e ".[dev,docs,app]"

test:  ## the tests, with coverage
	$(PY) -m pytest --cov=govkit --cov-report=term-missing

lint:  ## style and formatting checks
	ruff check $(SRC)
	ruff format --check $(SRC)

format:
	ruff format $(SRC)
	ruff check --fix $(SRC)

demo:  ## every check on the sample datasets, then the catalogue page
	govkit demo

data:  ## the full open datasets
	govkit download

full: data  ## every check on the full open data
	govkit run --config examples/full/govkit.yaml

notebooks:  ## re-run the data literacy notebooks
	$(PY) scripts/build_notebooks.py --execute

docs:  ## the documentation site, with the demo catalogue it links to
	govkit demo
	rm -rf docs/demo-catalogue
	cp -r govkit-demo/outputs/catalogue docs/demo-catalogue
	mkdocs build --strict

clean:
	rm -rf outputs site govkit-demo docs/demo-catalogue .pytest_cache .ruff_cache .coverage htmlcov
