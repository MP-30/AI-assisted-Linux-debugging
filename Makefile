# Define the default shell
SHELL := /bin/bash
cmd ?= summary
COMMAND ?= $(cmd)

.PHONY: help install run cli ingest test clean format lint

## help: Show this help message
help:
	@echo "Usage: make [target]"
	@echo ""
	@echo "Targets:"
	@fgrep -h "##" $(MAKEFILE_LIST) | fgrep -v fgrep | sed -e 's/\\$$//' | sed -e 's/## //'

## install: Install all project dependencies using uv
install:
	uv sync --locked

## run: Run the local FastAPI development server
run:
	uv run --locked uvicorn main:app --reload

## cli: Print the summary by default or pass COMMAND=debug
cli:
	uv run --locked python cli.py $(COMMAND)

## ingest: Rebuild the runbook index from Markdown files
ingest:
	uv run --locked python ingest.py

## test: Run the project tests
test:
	uv run --locked python -m unittest discover -s tests

## format: Format the codebase with Ruff
format:
	uv run --locked ruff format .

## lint: Lint the codebase with Ruff
lint:
	uv run --locked ruff check .

## clean: Remove cached Python and build directories
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name ".ruff_cache" -exec rm -rf {} +
