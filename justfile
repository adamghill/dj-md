import? '../django-lib-conventions/release.justfile'

src := "src/dj_md"

# List commands
_default:
    just --list --unsorted --justfile {{ justfile() }}

# Set up .venv with the dev group (the latest Django) and install the git hooks
sync:
    uv sync
    uvx prek install

# Tests
test *ARGS:
    .venv/bin/python -m pytest {{ ARGS }}

# The CI matrix (python x django) locally, via nox + uv. e.g. `just matrix -s tests-3.13`
matrix *ARGS="-s tests":
    uvx nox {{ ARGS }}

# Benchmarks, with compiled bytecode
bench *ARGS:
    .venv/bin/python -m compileall -q src .venv/lib > /dev/null
    env -u PYTHONDONTWRITEBYTECODE .venv/bin/python benchmarks/bench.py {{ ARGS }}

# Lint Python
lint:
    .venv/bin/ruff check src tests benchmarks noxfile.py
    .venv/bin/ruff format --check src tests benchmarks noxfile.py

# Format Python
fmt:
    .venv/bin/ruff format src tests benchmarks noxfile.py
    .venv/bin/ruff check --fix src tests benchmarks noxfile.py

# Type-check the package code with ty (tests are left out: Django's dynamic attributes)
type *ARGS="src":
    .venv/bin/ty check {{ ARGS }}

# Lint, type-check and test: run before you commit
check: lint type test

# Build the sdist and wheel into dist/
build:
    rm -rf dist && uv build
