set shell := ["bash", "-euo", "pipefail", "-c"]

uv := "uv run --locked"

[private]
default:
    @just --list

# create or update the locked dev environment
sync:
    uv sync --locked

lint:
    {{uv}} ruff check .
    {{uv}} ruff format --check .

fmt:
    {{uv}} ruff check --fix .
    {{uv}} ruff format .

test *args:
    {{uv}} pytest {{args}}

# include tests that hit the live network
test-all:
    {{uv}} pytest -m ''

cov:
    {{uv}} pytest --cov --cov-report=term-missing --cov-report=xml

# scan locked dependencies for known vulnerabilities
audit:
    uv export --locked --no-emit-project --no-hashes -o .just-audit.txt
    {{uv}} pip-audit --no-deps --disable-pip -r .just-audit.txt

# refresh the lockfile to the newest allowed versions
upgrade:
    uv lock --upgrade

# build the sdist and wheel and validate them
build:
    uv build
    {{uv}} twine check dist/*

check: lint test
