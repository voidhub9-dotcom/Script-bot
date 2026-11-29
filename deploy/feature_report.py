#!/usr/bin/env python3
"""Read-only standalone audit of a Luau deliverable.

Usage:
  python deploy/feature_report.py /path/to/script.lua
  python deploy/feature_report.py /path/to/script.lua --json report.json
  python deploy/feature_report.py /path/to/script.lua --strict

No Roblox, Discord, API or network connection is required. No game actions run.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from feature_audit import audit_script, write_report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description='Read-only ScriptBot Luau feature audit')
    parser.add_argument('lua', type=Path, help='generated Lua file to inspect')
    parser.add_argument('--json', type=Path, help='optionally write a JSON evidence report')
    parser.add_argument('--strict', action='store_true', help='exit with error if static blockers exist')
    args = parser.parse_args()
    try:
        script = args.lua.read_text(encoding='utf-8')
    except OSError as exc:
        parser.error(f'cannot read {args.lua}: {exc}')
    audit = audit_script(script)
    print(f'File: {args.lua.name}')
    print(f'SHA256: {audit.script_sha256}')
    print(f'Controls inspected: {audit.control_count}')
    print(f'Static blockers: {len(audit.blockers)}')
    print(f'Warnings: {sum(x.severity == "warning" for x in audit.findings)}')
    print('Live behavior: NOT TESTED (a read-only audit cannot verify gameplay actions)')
    for finding in audit.findings:
        print(f'[{finding.severity.upper()}] L{finding.line} {finding.code}: {finding.message}')
    print('Controls (all untested in-game):')
    for item in audit.features:
        print(f'  L{item.line} {item.control:9} {item.title[:72]} [{item.static_status}]')
    if args.json:
        write_report(str(args.json), audit)
        print(f'Wrote report: {args.json}')
    return 2 if args.strict and audit.blockers else 0


if __name__ == '__main__':
    raise SystemExit(main())
