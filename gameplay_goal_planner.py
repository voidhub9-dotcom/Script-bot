"""Semantic gameplay-goal hypotheses from description and client inventory.

All inputs are untrusted clues, not remote evidence. This module never calls games,
executes scripts, or marks functionality as working. No game-specific place IDs.
"""
from __future__ import annotations
from dataclasses import dataclass
import re


def _words(text: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text).replace("_", " ")

@dataclass(frozen=True)
class Goal:
    title: str
    evidence: str
    supporting_paths: tuple[str, ...]
    rank: int

# Each rule represents a reusable gameplay concept, not a specific Roblox game.
# Order approximates player utility: core loop first, QoL second, infrastructure last.
_RULES = (
    ("Auto Sweep", r"\b(?:sweep|sweeping|clean(?:ing)?|dust|vacuum)\b", 100),
    ("Auto Empty Canister", r"\b(?:empty|deposit|canister|tank|storage full|capacity)\b", 95),
    ("Auto Collect Resources", r"\b(?:collect|gather|pick up|pickup|resources?|harvest)\b", 91),
    ("Auto Sell", r"\b(?:sell|selling|cash out|cashout)\b", 89),
    ("Auto Steal", r"\b(?:steal|snatch|rob)\b", 87),
    ("Auto Upgrade", r"\b(?:upgrad(?:e|es|ing)|improve equipment|level up|better tools?)\b", 82),
    ("Auto Equip Best", r"\b(?:equip best|best equipment|equipment|equip|gear)\b", 76),
    ("Auto Craft", r"\b(?:craft|fabricat|manufactur|build item)\b", 73),
    ("Auto Conveyor Management", r"\b(?:conveyor|belts?|factory|machines?)\b", 70),
    ("Auto Claim Rewards", r"\b(?:claim|rewards?|daily bonus)\b", 66),
    ("Progress Tracker", r"\b(?:progress|percent clean|completion|milestones?|cleaned)\b", 60),
)
_GENERIC = {"request", "data", "remotes", "remote", "screen", "menu", "open",
            "granted", "ui", "server", "client", "event", "pass", "perk"}

def plan_goals(snapshot: dict | None, *, title: str = "", description: str = "", limit: int = 8) -> list[Goal]:
    """Return hypotheses ranked by actual gameplay clues, never inferred arguments."""
    records = snapshot.get("records", []) if isinstance(snapshot, dict) else []
    if not isinstance(records, list): records = []
    # Cap all untrusted text; do not treat UI button labels as instructions.
    title = title[:120] if isinstance(title, str) else ""
    description = description[:1800] if isinstance(description, str) else ""
    if re.fullmatch(r"place\s+\d+", title.strip(), re.I): title = ""
    # Prefer description/title for the game loop, plus gameplay-specific object names.
    observed = []
    for rec in records[:512]:
        if not isinstance(rec, dict): continue
        path, name, kind = rec.get("path"), rec.get("name"), rec.get("class")
        if not all(isinstance(v, str) for v in (path,name,kind)) or len(path)>140: continue
        if kind not in {"RemoteEvent", "RemoteFunction", "ProximityPrompt", "ClickDetector", "Tool", "TextButton", "ImageButton", "IntValue", "NumberValue"}: continue
        observed.append((name[:90], path))
    results = []
    for label, pattern, priority in _RULES:
        regex = re.compile(pattern, re.I)
        # A match in game description is a clue, NOT proof that the action is automatable.
        sources = []
        if regex.search(description): sources.append("game description")
        if regex.search(title): sources.append("game title")
        paths = tuple(dict.fromkeys(path for name,path in observed
                                   if regex.search(name) or regex.search(_words(name)) or
                                   (label == 'Auto Conveyor Management' and
                                    re.search(r'\b(?:machine|belt|conveyor|factory)\b',
                                              re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', path).replace('_',' '), re.I))))[:5]
        if paths: sources.append("client-visible objects")
        if not sources: continue
        specific_label = "Auto Steal Egg" if label == "Auto Steal" and re.search(r"\beggs?\b", title + " " + description, re.I) else label
        results.append(Goal(specific_label, "clues: " + ", ".join(sources) + "; behavior unverified", paths,
                            priority + (7 if paths else 0) + (5 if "game description" in sources else 0)))
    return sorted(results, key=lambda g:(-g.rank,g.title))[:max(0,min(int(limit),8))]
