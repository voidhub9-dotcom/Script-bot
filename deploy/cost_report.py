#!/usr/bin/env python3
"""Read local month-to-date API usage without exposing API keys."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Config, load_env
from production import UsageLedger

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    load_env(root / ".env")
    cfg = Config.from_env()
    print(json.dumps(UsageLedger(Path(cfg.data_dir) / "usage.sqlite3").summary(), indent=2))
