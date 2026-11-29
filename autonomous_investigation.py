"""Budgeted, adaptive, *read-only* Roblox client discovery.

Names are search hints, never proof of a remote-call contract. All observations
are bound to the selected place and Roblox JobId; incomplete scans never imply
absence. This module does not execute interactions or ask a model to guess.
"""
from __future__ import annotations

import asyncio
import re
from typing import Any

from game_intelligence import REMOTE_CLASSES
from targeted_discovery import discover, merge_evidence, search_terms

_COMMON = {'game', 'place', 'unknown', 'roblox', 'utility', 'utilities', 'auto',
           'general', 'the', 'for', 'and', 'with', 'player', 'screen', 'frame',
           'button', 'value', 'remote', 'event', 'function', 'request', 'gui',
           'data', 'client', 'server', 'main', 'info', 'update', 'handler'}
_ACTION = re.compile(r'(?:bid|egg|mog|collect|claim|roll|sell|equip|upgrade|'
                     r'purchase|interact|activate|trade|farm|harvest|rebirth|'
                     r'pet|inventory|reward|quest|craft|mine|attack)', re.I)
MAX_SEARCHES = 4
MAX_REPORTED_RECORDS = 128


def _words(text: str) -> list[str]:
    """CamelCase-aware bounded search terms from untrusted game metadata."""
    if not isinstance(text, str):
        return []
    result = []
    for token in re.findall(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[a-zA-Z][a-zA-Z0-9]*', text[:160]):
        word = token.lower()
        if 3 <= len(word) <= 32 and word not in _COMMON and word not in result:
            result.append(word)
    return result[:12]


def investigation_terms(game_label: str, snapshot: dict | None) -> tuple[str, ...]:
    """Seed search with a game title and discovered action-relevant objects."""
    label = re.sub(r'\bplace\s*\d+\b', '', game_label or '', flags=re.I)
    terms: list[str] = []
    def add(w: str) -> None:
        if w not in terms and len(terms) < 12:
            terms.append(w)
    for word in search_terms(label):
        if word not in _COMMON:
            add(word)
    # Numeric/placeholder game titles are common. Seed from visible mechanics too,
    # while treating every name as untrusted search data (not gameplay proof).
    for record in (snapshot or {}).get('records', [])[:64]:
        if not isinstance(record, dict) or not isinstance(record.get('name'), str):
            continue
        cls = record.get('class')
        name = record['name']
        if (cls in REMOTE_CLASSES or cls in {'Tool', 'ProximityPrompt', 'ClickDetector'}) and _ACTION.search(name):
            for word in _words(name):
                add(word)
    return tuple(terms)


def _valid_record(r: Any) -> bool:
    return (isinstance(r, dict) and isinstance(r.get('path'), str)
            and isinstance(r.get('name'), str) and isinstance(r.get('class'), str)
            and 0 < len(r['path']) <= 140 and 0 < len(r['name']) <= 80
            and 0 < len(r['class']) <= 64)


def _next_terms(records: list[dict], used: set[str], existing: set[str]) -> tuple[str, ...]:
    """Discover action-related names with preference for remote objects.

    A token alone is never promoted to a callable API or valid feature.
    """
    scored: list[tuple[int, str]] = []
    for rec in records[:MAX_REPORTED_RECORDS]:
        if not _valid_record(rec):
            continue
        name = rec['name']
        if rec['path'] in existing:
            continue
        if rec['class'] not in REMOTE_CLASSES and not _ACTION.search(name):
            continue
        priority = 0 if rec['class'] in REMOTE_CLASSES else 1
        for word in _words(name):
            if word not in used:
                scored.append((priority, word))
    result: list[str] = []
    for _, word in sorted(scored, key=lambda p: p[0]):
        if word not in result:
            result.append(word)
        if len(result) == 6:
            break
    return tuple(result)


async def investigate(mcp: Any, place_id: int, job_id: str, game_label: str,
                      snapshot: dict | None, *, max_seconds: float = 24.0,
                      discover_fn=None) -> tuple[dict | None, dict]:
    """Adaptive discovery: at most four searches, bounded time and evidence.

    Only strict, current-session read-only metadata is admitted. Do not infer
    remote-call arguments, server behavior, completeness, or gameplay success.
    """
    if (not job_id or not isinstance(snapshot, dict)
            or snapshot.get('placeId') != place_id or snapshot.get('jobId') != job_id):
        return snapshot, {'status': 'unavailable', 'reason': 'no current-session inventory',
                          'attempts': 0, 'newRecords': 0, 'gameplayVerified': False}
    initial_records = snapshot.get('records', [])
    if not isinstance(initial_records, list):
        return snapshot, {'status': 'unavailable', 'reason': 'invalid inventory',
                          'attempts': 0, 'newRecords': 0, 'gameplayVerified': False}
    seeds = investigation_terms(game_label, snapshot)
    if not seeds:
        return snapshot, {'status': 'insufficient-evidence', 'reason': 'no meaningful query terms',
                          'attempts': 0, 'newRecords': 0, 'gameplayVerified': False}
    fn = discover_fn or discover
    original = {r['path'] for r in initial_records if _valid_record(r)}
    observed: dict[str, dict] = {}
    attempts: list[dict] = []
    merged = snapshot
    used: set[str] = set()
    pending = [tuple(seeds[:6]), tuple(seeds[6:12])]
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max(0.1, min(float(max_seconds), 30.0))
    while pending and len(attempts) < MAX_SEARCHES:
        batch = pending.pop(0)
        batch = tuple(w for w in batch if w not in used)
        if not batch:
            continue
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        used.update(batch)
        try:
            result = await asyncio.wait_for(
                fn(mcp, place_id, ' '.join(batch), timeout_seconds=min(12.0, remaining)),
                timeout=max(0.1, remaining))
        except (asyncio.TimeoutError, OSError, ValueError, RuntimeError):
            attempts.append({'status': 'unavailable', 'count': 0})
            continue
        if not isinstance(result, dict) or result.get('placeId') != place_id or result.get('jobId') != job_id:
            attempts.append({'status': 'session-mismatch', 'count': 0})
            continue
        records = result.get('records')
        if not isinstance(records, list) or len(records) > MAX_REPORTED_RECORDS or not all(_valid_record(r) for r in records):
            attempts.append({'status': 'malformed', 'count': 0})
            continue
        new = []
        for rec in records:
            path = rec['path']
            if path not in original and path not in observed:
                observed[path] = {k: rec[k] for k in ('name', 'class', 'path')}
                new.append(rec)
        merged = merge_evidence(merged, result)
        attempts.append({'status': result.get('reason', 'incomplete')[:80] if isinstance(result.get('reason'), str) else 'incomplete',
                         'count': len(records), 'new': len(new), 'complete': result.get('complete') is True})
        if new and len(attempts) < MAX_SEARCHES:
            extra = _next_terms(new, used, original)
            if extra:
                pending.append(extra)
    # Keep investigated discoveries separate from the 64-item general registry.
    # All retained records are object-existence evidence ONLY; a truncated report
    # is never treated as proof of absence.
    discoveries = list(observed.values())[:MAX_REPORTED_RECORDS]
    if isinstance(merged, dict):
        merged = {**merged, 'investigationDiscoveries': discoveries,
                  'investigationScope': 'bounded current-session client metadata; call semantics unverified'}
    return merged, {
        'status': 'investigated',
        'reason': 'adaptive read-only client discovery completed',
        'attempts': len(attempts), 'newRecords': len(observed),
        'totalRecords': len(original | set(observed)),
        'searches': attempts, 'discoveries': discoveries,
        'discoveryReportTruncated': len(observed) > MAX_REPORTED_RECORDS,
        'budgetExhausted': bool(pending) or (deadline-loop.time() <= 0),
        'gameplayVerified': False,
        'limitation': 'Client object discovery cannot establish remote arguments or server outcomes',
    }
