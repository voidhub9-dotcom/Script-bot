#!/usr/bin/env python3
"""Check source checksums for this release; local only, never needs secrets/network."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / 'FEATURE_RELEASE_MANIFEST.json'


def check() -> tuple[bool, list[str]]:
    payload = json.loads(MANIFEST.read_text(encoding='utf-8'))
    details = []
    healthy = True
    for relative, expected in payload['source_sha256'].items():
        path = ROOT / relative
        # Only known manifest files: guard against unexpected path traversal.
        if path.resolve().is_relative_to(ROOT.resolve()) and path.is_file():
            observed = hashlib.sha256(path.read_bytes()).hexdigest()
            ok = observed == expected
        else:
            ok = False
        healthy &= ok
        details.append(('PASS' if ok else 'MISMATCH') + ' ' + relative)
    return healthy, details


if __name__ == '__main__':
    ok, lines = check()
    print('\n'.join(lines))
    print('SOURCE CHECKSUMS: ' + ('PASS' if ok else 'FAIL'))
    raise SystemExit(0 if ok else 2)
