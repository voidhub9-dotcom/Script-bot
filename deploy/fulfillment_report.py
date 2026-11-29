#!/usr/bin/env python3
"""Offline, read-only fulfillment check. Does not call Roblox or OpenRouter."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from request_fulfillment import fulfillment_report, plan_features


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lua', type=Path)
    parser.add_argument('--request', default='general utility')
    parser.add_argument('--inventory', type=Path, help='current-session evidence JSON only')
    parser.add_argument('--observations', type=Path, help='passive argument observations JSON list')
    args = parser.parse_args()
    if args.lua.stat().st_size > 250_000:
        parser.error('Lua input too large')
    source = args.lua.read_text(encoding='utf-8')
    inventory = json.loads(args.inventory.read_text(encoding='utf-8')) if args.inventory else None
    observations = json.loads(args.observations.read_text(encoding='utf-8')) if args.observations else []
    if inventory is not None and not isinstance(inventory, dict):
        parser.error('inventory must be a JSON object')
    if not isinstance(observations, list):
        parser.error('observations must be a JSON list')
    plan = plan_features(inventory, observations)
    report = fulfillment_report(source, args.request, plan)
    report['script_sha256'] = hashlib.sha256(source.encode('utf-8')).hexdigest()
    report['inventory_supplied'] = inventory is not None
    report['behavior_verified'] = False
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report['issues'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
