"""Non-destructive active-client bridge diagnostics; does not load a Roblox script.

Run after the current generation finishes: python deploy/diagnose_snowy_hook.py
"""
import asyncio
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from config import Config, load_env
from pipeline import Pipeline


async def main():
    load_env(ROOT / '.env')
    pipe = Pipeline(Config.from_env())
    marker = 'SB_DIAG_' + secrets.token_hex(10)
    async with pipe._mcp() as mcp:
        await mcp.list_tools()
        read = mcp.find_tool('get-data-by-code', 'data-by-code')
        execute = mcp.find_tool('execute', 'execute-file', 'execute_file')
        if not read or not execute:
            print('FAIL: missing required execute or get-data-by-code bridge tool')
            return 2
        rkey = mcp.arg_key(read, 'code')
        ekey = mcp.arg_key(execute, 'code', 'content', 'source', 'script')
        if not rkey or not ekey:
            print('FAIL: bridge tool argument schema is incompatible')
            return 2
        async def check(code):
            return await mcp.call_tool(read, {rkey: code})
        print('Place (active client):', (await check('return "SB_DIAG_PLACE:"..tostring(game.PlaceId)'))[:150])
        print('Snowy hook:', (await check('return "SB_DIAG_HOOK:"..tostring(type(getgenv().SnowyStudiosUnload))'))[:150])
        # A temporary string marker is safe: no teleport, UI change, or game state change.
        write = f'getgenv().SBHookBridgeDiag={marker!r}'
        readback = 'return "SB_DIAG_READ:"..tostring(getgenv().SBHookBridgeDiag)'
        try:
            result = await mcp.call_tool(execute, {ekey: write})
            if result.startswith('ERROR:'):
                print('FAIL: execute tool could not set a temporary marker:', result[:180]); return 2
            observed = await check(readback)
            if marker in observed:
                print('PASS: execute and get-data-by-code share the same live getgenv() state')
                print('If Snowy hook is nil, inspect the generated script cleanup registration and actual UI initialization.')
                return 0
            print('FAIL: marker written by execute was not visible to get-data-by-code.')
            print('Readback:', observed[:200])
            print('The two tools may use different sessions/environments, or execute may not run the code.')
            return 1
        finally:
            try:
                await mcp.call_tool(execute, {ekey: 'getgenv().SBHookBridgeDiag=nil'})
            except Exception:
                pass

if __name__ == '__main__':
    try:
        raise SystemExit(asyncio.run(main()))
    except Exception as exc:
        print('FAIL:', type(exc).__name__, str(exc)[:240])
        raise SystemExit(2)
