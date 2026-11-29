#!/usr/bin/env python3
"""Read local structural-pass history. Zero API/model calls."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model_router import ModelQualityRouter


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data-dir', default='data')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args()
    records = ModelQualityRouter(Path(args.data_dir) / 'model_quality.json').summary()
    if args.json:
        print(json.dumps(records, indent=2, sort_keys=True))
        return
    if not records:
        print('No local model quality history yet.')
        return
    for model, values in sorted(records.items()):
        print(model)
        for role in ('generate', 'repair'):
            row = values.get(role, {})
            count = int(row.get('requests', 0))
            if count:
                passed = int(row.get('accepted', 0))
                print(f'  {role}: {passed}/{count} structural pass ({passed/count:.0%}); '
                      f'{row.get("contract",0)} rejected; {row.get("rate_limited",0)} 429; '
                      f'{row.get("timeout",0)} timeout')
    print('Structural pass is not gameplay verification. Cost is tracked separately.')


if __name__ == '__main__':
    main()
