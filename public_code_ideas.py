"""Non-executing, bounded review of public, readable Luau sources.

Extracts *ideas*, not code or verified remote contracts. Never evaluate, import,
run, or save complete third-party script bodies. Public content is untrusted.
"""
from __future__ import annotations

import hashlib
import re

MAX_SCRIPT_CHARS = 28000
MAX_IDEAS = 5
# These checks are intentionally conservative. A clear-looking script can still be unsafe.
_OPAQUE = re.compile(r"\b(?:getgenv\(\)\s*\[|string\.char\s*\(|base64|decode\s*\(|loadstring\s*\(|getfenv\s*\(|setfenv\s*\(|\\x[0-9a-fA-F]{2})",re.I)
_FEATURES = (
    ("Auto Collect", r"\b(?:collect|pickup|pick_up|grab|gather)\b"),
    ("Auto Sell", r"\b(?:sell|deposit|cashout|cash_out)\b"),
    ("Auto Equip", r"\b(?:equip|unequip)\b"),
    ("Auto Claim", r"\b(?:claim|reward|redeem)\b"),
    ("Auto Farm", r"\b(?:farm|harvest|sweep|mine|gather)\b"),
    ("Auto Upgrade", r"\b(?:upgrade|levelup|level_up)\b"),
    ("Auto Interact", r"\b(?:proximityprompt|clickdetector|interact|activate)\b"),
    ("Auto Move", r"\b(?:pathfindingservice|moveto|walkspeed|tweenservice)\b"),
)


def inspect_visible_luau(code: object) -> dict:
    if not isinstance(code, str) or not code.strip():
        return {"status":"unavailable", "ideas":[]}
    if len(code) > MAX_SCRIPT_CHARS:
        return {"status":"too_large", "ideas":[]}
    # Reject non-text, packed constants, and loaders; these cannot be trusted as readable logic.
    if (sum(ord(c) < 32 and c not in "\n\r\t" for c in code) > 2
            or _OPAQUE.search(code)
            or max((len(s) for s in code.splitlines()),default=0)>1500
            or re.search(r"[A-Za-z0-9+/]{350,}={0,2}",code)):
        return {"status":"opaque_or_loader", "ideas":[]}
    # Strip comments and string constants before looking for functionality names.
    stripped = re.sub(r"--\[\[.*?\]\]", " ", code, flags=re.S)
    stripped = re.sub(r"--[^\n]*", " ", stripped)
    stripped = re.sub(r"\[\[.*?\]\]", " ", stripped, flags=re.S)
    stripped = re.sub(r"(['\"])(?:\\.|(?!\1).)*?\1", " ", stripped)
    # Signal must occur in identifiers / code, not only a user-visible title.
    ideas = []
    for title,pattern in _FEATURES:
        if re.search(pattern,stripped,flags=re.I):
            ideas.append(title)
        if len(ideas)>=MAX_IDEAS: break
    return {"status":"readable", "ideas":ideas,
            "sourceHash":hashlib.sha256(code.encode("utf-8")).hexdigest(),
            "codeExecuted":False, "behaviorVerified":False}
