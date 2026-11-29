"""Optional authorized-ADB fallback for cloud-phone game switching.

Works only if the user's UGPhone exposes an ADB device reachable from the VPS.
No root or remote shell listening socket is created by this module.
"""
from __future__ import annotations
import asyncio
import os
import re
import shutil
import subprocess


def configured() -> bool:
    return bool(os.getenv('UGPHONE_ADB_SERIAL','').strip()) and bool(shutil.which('adb'))


def _switch_blocking(target: int) -> tuple[bool,str]:
    serial=os.getenv('UGPHONE_ADB_SERIAL','').strip()
    package=os.getenv('UGPHONE_ROBLOX_PACKAGE','com.roblox.client').strip()
    if not serial or not shutil.which('adb'):
        return False,'ADB device not configured or adb not installed'
    if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}',serial):
        return False,'Invalid ADB device serial'
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.]{2,128}',package):
        return False,'Invalid Roblox package name'
    target=int(target)
    if target<=0 or target>2**63-1:
        return False,'Invalid Roblox place ID'
    base=['adb','-s',serial,'shell']
    try:
        close=subprocess.run(base+['am','force-stop',package],
                             text=True,capture_output=True,timeout=15,check=False)
        if close.returncode:
            return False,f'ADB stop failed (code {close.returncode})'
        start=subprocess.run(base+['am','start','-a','android.intent.action.VIEW',
                                   '-d',f'roblox://experiences/start?placeId={target}'],
                             text=True,capture_output=True,timeout=20,check=False)
        if start.returncode:
            return False,f'ADB launch failed (code {start.returncode})'
        return True,'ADB deep link dispatched; waiting for MCP executor confirmation'
    except (OSError,subprocess.TimeoutExpired) as exc:
        return False,f'ADB unavailable: {type(exc).__name__}'


async def switch(target:int) -> tuple[bool,str]:
    return await asyncio.to_thread(_switch_blocking,target)
