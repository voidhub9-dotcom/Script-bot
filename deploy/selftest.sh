#!/usr/bin/env bash
# All collected Python tests, including simulated HTTP/MCP and Lua hierarchy.
set -euo pipefail
cd "$(dirname "$0")/.."

# Tests must never read or write the live bot state (data/). The selection
# guard and session store read DATA_DIR, so point them at a scratch dir.
TEST_DATA="$(mktemp -d)"
export DATA_DIR="$TEST_DATA"
mkdir -p "$TEST_DATA/sessions" "$TEST_DATA/scripts"
cleanup() { rm -rf "$TEST_DATA"; }
trap cleanup EXIT

# Prefer the project venv (the documented way to run tests); fall back to
# whatever python3 is on PATH.
if [ -x ".venv/bin/python" ]; then
    PY=".venv/bin/python"
else
    PY="$(command -v python3 || command -v python)"
fi

"$PY" -m compileall -q -x '(^|/)(data|\.venv|__pycache__)/' .

# pytest-timeout is optional: keep the per-test bound when present, otherwise
# run without it rather than failing on the missing plugin.
if "$PY" -c "import pytest_timeout" 2>/dev/null; then
    "$PY" -m pytest -q tests --timeout=30 -ra
else
    echo "note: pytest-timeout not installed; running without per-test bound"
    "$PY" -m pytest -q tests -ra
fi

"$PY" deploy/test_panel_selection.py
node deploy/test_switch_panel.cjs
echo 'Offline checks finished. See skipped-test summary; live functionality is not established.'
