#!/usr/bin/env python3
"""Read a previously saved per-game client-visible intelligence snapshot."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from game_intelligence import context_excerpt, load_snapshot

p = argparse.ArgumentParser()
p.add_argument('place_id', type=int)
p.add_argument('--data-dir', default='data')
p.add_argument('--json', action='store_true')
args = p.parse_args()
snapshot = load_snapshot(args.data_dir, args.place_id, max_age_s=10**9)
if not snapshot:
    raise SystemExit('No intelligence snapshot for this place; run a connected generation first.')
print(json.dumps(snapshot, indent=2) if args.json else context_excerpt(snapshot))
