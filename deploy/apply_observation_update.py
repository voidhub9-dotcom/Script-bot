#!/usr/bin/env python3
"""Source-only incremental deployment: plan/apply/rollback with hash conflict checks.

Do not run apply while ScriptBot is active. This does not restart services.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from release_ops import apply, plan, rollback


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('plan','apply','rollback'))
    p.add_argument('--target', required=True, type=Path)
    p.add_argument('--backup', type=Path)
    p.add_argument('--confirm-idle', action='store_true')
    args=p.parse_args()
    if args.action == 'rollback':
        if not args.confirm_idle or not args.backup:
            p.error('rollback requires --confirm-idle and --backup')
        print(json.dumps({'restored':rollback(args.target,args.backup)}))
        return
    manifest=json.loads((ROOT/'OBSERVATION_RELIABILITY_MANIFEST.json').read_text())
    if args.action == 'plan':
        print(json.dumps({'changes':plan(ROOT,args.target,manifest)},indent=2))
        return
    if not args.confirm_idle or not args.backup:
        p.error('apply requires --confirm-idle and --backup')
    print(json.dumps({'changed':len(apply(ROOT,args.target,manifest,args.backup)),
                      'backup':str(args.backup)}))

if __name__=='__main__':
    main()
