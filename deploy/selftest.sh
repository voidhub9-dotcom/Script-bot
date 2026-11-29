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

python -m compileall -q -x '(^|/)(data|\.venv|__pycache__)/' .
python -m pytest -q tests --timeout=30 -ra
python deploy/test_panel_selection.py
node deploy/test_switch_panel.cjs
echo 'Offline checks finished. See skipped-test summary; live functionality is not established.'
