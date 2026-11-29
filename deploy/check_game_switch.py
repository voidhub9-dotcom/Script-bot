#!/usr/bin/env python3
"""Read-only game switch diagnostics; prints no device tokens or API keys."""
from __future__ import annotations
import argparse, json, os, sys, urllib.error, urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config import load_env
from store import Store


def main():
    p=argparse.ArgumentParser();p.add_argument('--url',default='');a=p.parse_args()
    base=Path(__file__).resolve().parents[1]
    load_env(base/'.env')
    data=os.getenv('DATA_DIR','data')
    s=Store(str((base/data).resolve()) if not os.path.isabs(data) else data)
    selected=s.load_selected()
    print('SELECTED:',json.dumps({k:v for k,v in (selected or {}).items()
             if k in ('placeId','game','requestId','updatedAt')},ensure_ascii=False))
    pf=Path(s.root)/'game-presence.json'
    if pf.exists():
        presence=json.loads(pf.read_text())
        print('EXECUTOR PRESENCE:',json.dumps({k:v for k,v in presence.items()
             if k in ('placeId','requestId','connected','observedPlaceIds','observedAt')}))
    url=(a.url or os.getenv('CONNECT_HOST','')).rstrip('/')+'/api/panel'
    if url.startswith('http'):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'Cache-Control':'no-cache'}),timeout=10) as resp:
                payload=json.loads(resp.read(100000))
            print('LIVE PANEL:',json.dumps(payload))
        except (urllib.error.URLError,TimeoutError,ValueError) as exc:
            print('LIVE PANEL UNAVAILABLE:',type(exc).__name__)
            return 1
    else:
        print('No public panel URL configured; pass --url https://...')
    return 0
if __name__=='__main__':raise SystemExit(main())
