#!/usr/bin/env python3
"""Offline, read-only evidence coverage report for an exact Luau file.

Never launches Roblox or invokes a remote. An inventory may be supplied from a
previous scan; call schemas are deliberately omitted because a snapshot alone
cannot prove an observed gameplay call.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from feature_audit import audit_script
from feature_contracts import build_contracts, summarize_contracts, remote_contract_issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('script', type=Path, help='Lua file to inspect (read-only)')
    parser.add_argument('--inventory', type=Path, help='Optional saved inventory JSON')
    parser.add_argument('--output', type=Path, help='Optional destination JSON report')
    parser.add_argument('--observations', type=Path, help='Optional passive call observations JSON (must match inventory place/job)')
    args = parser.parse_args(argv)
    src = args.script.read_text(encoding='utf-8')
    inventory = None
    if args.inventory:
        inventory = json.loads(args.inventory.read_text(encoding='utf-8'))
        if not isinstance(inventory, dict) or not isinstance(inventory.get('records'), list):
            parser.error('inventory must be an object with records array')
    observations = []
    if args.observations:
        if inventory is None:
            parser.error('--observations requires --inventory')
        observations = json.loads(args.observations.read_text(encoding='utf-8'))
        if not isinstance(observations, list) or len(observations) > 120:
            parser.error('observations must be an array of at most 120 entries')
    audit = audit_script(src)
    contracts = build_contracts(src, audit, inventory, observations)
    remote_issues = remote_contract_issues(src, observations, inventory)
    coverage = summarize_contracts(contracts, script_sha256=audit.script_sha256,
                                    inventory_sha256=(inventory or {}).get('sha256'),
                                    scan_complete=bool((inventory or {}).get('complete', False)))
    doc = {
        'source': args.script.name,
        'coverage': coverage,
        'static_blockers': audit.blockers,
        'remote_contract_blockers': remote_issues,
        'static_warnings': [f.message for f in audit.findings if f.severity == 'warning'],
        'feature_contracts': contracts,
        'notice': 'Read-only inspection: observed object classes and call shapes cannot establish gameplay effects; unknown calls must be tested in controlled conditions.',
    }
    rendered = json.dumps(doc, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + '\n', encoding='utf-8')
    else:
        print(rendered)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
