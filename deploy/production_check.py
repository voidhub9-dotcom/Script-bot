#!/usr/bin/env python3
"""Offline readiness checks, optional READ-ONLY MCP probe. Never sends model prompts."""
from __future__ import annotations

import argparse
import asyncio
import importlib
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from config import Config, load_env
from mcp_client import MCPClient
from production import UsageLedger


async def bridge_check(cfg: Config) -> list[str]:
    missing: list[str] = []
    async with MCPClient(cfg.mcp_url, cfg.mcp_token, timeout=15) as mcp:
        await mcp.list_tools()
        for group in (
            ("list-clients", "clients"), ("set-active-client", "select-client"),
            ("execute", "execute-file", "execute_file"),
            ("get-data-by-code", "data-by-code"),
            ("get-console-output", "console"),
        ):
            if not mcp.find_tool(*group):
                missing.append(group[0])
        print(f"MCP reachable; advertised {len(mcp.tools)} tools")
    return missing


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bridge", action="store_true", help="Read-only MCP connectivity check")
    args = parser.parse_args()
    load_env(ROOT / ".env")
    cfg = Config.from_env()
    problems = cfg.validate()
    for problem in problems:
        print("NOT READY: " + problem)
    for module in ("aiohttp", "discord", "mcp_client", "pipeline", "production"):
        try:
            importlib.import_module(module)
            print(f"OK: import {module}")
        except Exception as exc:
            print(f"NOT READY: import {module}: {type(exc).__name__}")
            problems.append(module)
    if not cfg.mcp_token:
        print("WARNING: MCP_AUTH_TOKEN unset; require bridge authentication for production")
    if cfg.freebuff_cli:
        print("WARNING: FreeBuff CLI enabled; not recommended for unattended automation")
    if cfg.monthly_api_budget_usd <= 0:
        print("WARNING: local API spend guard disabled. Set MONTHLY_API_BUDGET_USD")
    disk = shutil.disk_usage(Path(cfg.data_dir).absolute().parent)
    print(f"Available disk: {disk.free // (1024 ** 2):,} MiB")
    if disk.free < 300 * 1024 ** 2:
        problems.append("less than 300 MiB free disk space")
    try:
        report = UsageLedger(Path(cfg.data_dir) / "usage.sqlite3").summary()
        print(f"Usage ledger: OK ({report['runs']} runs in {report['period']})")
    except Exception as exc:
        print(f"NOT READY: usage ledger: {type(exc).__name__}")
        problems.append("usage ledger")
    if args.bridge:
        try:
            missing = asyncio.run(bridge_check(cfg))
            if missing:
                print("NOT READY: MCP tools missing: " + ", ".join(missing))
                problems.extend(missing)
        except Exception as exc:
            print(f"NOT READY: MCP unreachable ({type(exc).__name__})")
            problems.append("MCP unreachable")
    print("READINESS:", "PASS" if not problems else "FAIL")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
