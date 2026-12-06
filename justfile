set shell := ["bash", "-euo", "pipefail", "-c"]

# Python 3.15, found the way the hooks find it.
py := "sh plugins/agent-workflows/scripts/py3"
extensionless_python := "plugins/agent-workflows/bin/run-check plugins/agent-workflows/bin/run-coordinator plugins/agent-workflows/bin/run-drive plugins/agent-workflows/bin/run-status plugins/agent-workflows/bin/wait-until plugins/agent-workflows/tools/tracker/with-token"

# List supported tasks.
default:
    @just --list

# Check the tools the plugin and its tests need.
setup:
    @command -v git uv >/dev/null
    @{{ py }} -c ''

# Format the task interface and Python files.
[group('check')]
fmt:
    just --fmt
    uv run --locked ruff format .

# Check task interface and Python formatting.
[group('check')]
fmt-check:
    just --fmt --check
    uv run --locked ruff format --check .

# Compile the hook scripts, the tools and the extensionless programs, run Ruff and check whitespace.
[group('check')]
lint:
    {{ py }} -m py_compile plugins/agent-workflows/scripts/*.py plugins/agent-workflows/tools/*/*.py
    {{ py }} -c 'import ast, sys; [ast.parse(open(p).read(), p) for p in sys.argv[1:]]' {{ extensionless_python }}
    uv run --locked ruff check .
    git diff --check

# Type-check Python, including extensionless entry points.
[group('check')]
typecheck:
    uv run --locked ty check . {{ extensionless_python }}

# Drive the hooks, the loop skill, the bin/ programs, dsreview and the tracker (with a stand-in gh)
# against temporary repositories.
[group('check')]
test:
    {{ py }} -m unittest discover -s tests

# The pre-commit gate.
[group('check')]
check: fmt-check lint typecheck test
