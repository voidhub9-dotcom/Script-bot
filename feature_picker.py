"""Conservative, read-only candidate discovery for Discord multi-select.

Object names suggest potential features; they do not prove callable behavior.
This module never executes objects or spends model credits.
"""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
import re

_ACTION = re.compile(r'(collect|claim|steal|grab|pick.?up|egg|mog|bid|roll|sell|equip|quest|reward|upgrade|craft|mine|harvest|farm|interact|purchase|shop|pet|tool|teleport|inventory|open|activate|rebirth)', re.I)
_CLASSES = {'RemoteEvent', 'RemoteFunction', 'UnreliableRemoteEvent', 'ProximityPrompt', 'ClickDetector', 'Tool'}

@dataclass(frozen=True)
class Candidate:
    title: str
    path: str
    kind: str
    evidence: str
    # A suggestion is a *goal to investigate*, not an identified callable object.
    proposed: bool = False
    supporting_paths: tuple[str, ...] = ()
    source_url: str = ""
    place_id: int = 0
    job_id: str = ""
    game_id: int = 0


def discover_candidates(snapshot: dict | None, *, limit: int = 25) -> list[Candidate]:
    """Display only bounded, concrete, client-visible objects as *candidates*.

    A candidate is not a verified implementation or a verified remote-call contract.
    Avoid empty/noisy names and never promote static names into observed arguments.
    """
    if not isinstance(snapshot, dict):
        return []
    records = snapshot.get('records')
    if not isinstance(records, list):
        return []
    found: list[Candidate] = []
    seen: set[str] = set()
    for record in records[:512]:
        if not isinstance(record, dict):
            continue
        kind, path, name = (record.get('class'), record.get('path'), record.get('name'))
        if not all(isinstance(s, str) for s in (kind, path, name)):
            continue
        if kind not in _CLASSES or not (1 <= len(path) <= 140 and 2 <= len(name) <= 70):
            continue
        if path in seen or not _ACTION.search(name):
            continue
        # Text from game objects is untrusted: use conservative display-only tokens.
        clean = re.sub(r'[^\w \-]', ' ', name, flags=re.UNICODE).strip()[:65]
        if not clean:
            continue
        clean = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', clean)
        seen.add(path)
        found.append(Candidate(clean, path, kind, 'client-visible object; behavior unverified'))
    found.sort(key=lambda c: (0 if c.kind in ('ProximityPrompt','ClickDetector','Tool') else 1, c.title.casefold()))
    return found[:max(1, min(int(limit), 25))]



# These are reusable language verbs, not a whitelist of Roblox games or features.
# Pair the verbs with nouns found in THIS game's title/object metadata.
_AUTO_VERBS = {'steal', 'collect', 'claim', 'grab', 'harvest', 'mine', 'farm',
               'equip', 'sell', 'open', 'upgrade', 'craft', 'rebirth'}
_FILLER = {'a', 'an', 'the', 'to', 'and', 'for', 'of', 'my', 'your', 'all', 'auto'}
_STOP_NOUNS = {'game', 'place', 'request', 'data', 'event', 'remote', 'system', 'module',
               'thing', 'things', 'action', 'function', 'service', 'player', 'client',
               'server', 'button', 'handler', 'update', 'inventory'}


def _words(value: str) -> list[str]:
    """Extract safe, short words from untrusted display metadata."""
    value = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', value[:140])
    return re.findall(r'[a-zA-Z]{2,24}', value.lower())[:22]


def discover_potential_features(snapshot: dict | None, *, game_name: str = '',
                                limit: int = 8) -> list[Candidate]:
    """Suggest contextual goals, never a guaranteed action or remote contract.

    Does not require an observed remote call. Uses only bounded client-visible
    metadata and the selected game's title as *hints*. No LLM or game actions.
    """
    sources: list[tuple[list[str], tuple[str, ...], str]] = []
    if isinstance(game_name, str) and not re.fullmatch(r'place\s+\d+', game_name.strip(), re.I):
        sources.append((_words(game_name), (), 'game title'))
    records = snapshot.get('records', []) if isinstance(snapshot, dict) else []
    if isinstance(records, list):
        for record in records[:512]:
            if not isinstance(record, dict):
                continue
            name, path, kind = (record.get('name'), record.get('path'), record.get('class'))
            if (not isinstance(name, str) or not isinstance(path, str)
                    or not isinstance(kind, str) or kind not in _CLASSES
                    or not 1 <= len(path) <= 140):
                continue
            # Also use a short parent name as context, never as proof of behavior.
            parts = path.split('.')
            parent = parts[-2] if len(parts) > 1 else ''
            sources.append((_words(name) + _words(parent), (path,), 'visible object'))
    groups: dict[str, dict] = {}
    for words, paths, origin in sources:
        for idx, word in enumerate(words):
            if word not in _AUTO_VERBS:
                continue
            # Suggest only a nearby concrete object. Never offer generic
            # 'Auto Request' or fabricate an action from a loose object noun.
            nouns = [w for w in words[idx+1:idx+5]
                     if w not in _FILLER and w not in _AUTO_VERBS and w not in _STOP_NOUNS]
            if not nouns and idx > 0:
                nouns = [w for w in reversed(words[max(0, idx-3):idx])
                         if w not in _FILLER and w not in _AUTO_VERBS and w not in _STOP_NOUNS]
            if not nouns:
                continue
            noun = nouns[0]
            title = f"Auto {word.title()} {noun.title()}"
            key = title.casefold()
            entry = groups.setdefault(key, {'title': title, 'paths': set(), 'origins': set()})
            entry['paths'].update(paths)
            entry['origins'].add(origin)
    output = []
    for key, item in sorted(groups.items(), key=lambda kv: (
            0 if kv[1]['paths'] else 1, kv[0])):
        paths = tuple(sorted(item['paths']))[:5]
        hint_id = hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]
        origin = ', '.join(sorted(item['origins']))
        output.append(Candidate(item['title'], 'hypothesis:' + hint_id,
                                'PotentialFeature',
                                f'suggested from {origin}; behavior unverified',
                                True, paths))
    return output[:max(0, min(int(limit), 8))]


def discover_picker_choices(snapshot: dict | None, *, game_name: str = '',
                            game_description: str = '', limit: int = 25) -> list[Candidate]:
    """Put gameplay ideas before raw remotes; reserve room for both categories."""
    cap = max(1, min(int(limit), 25))
    from gameplay_goal_planner import plan_goals
    from dataclasses import replace
    # Keep old compositional suggestions only when no goal planner clue is available.
    # This avoids "Investigate Build Belt" when the meaningful goal is managing conveyors.
    goals = plan_goals(snapshot, title=game_name, description=game_description,
                       limit=min(8, cap))
    suggestions = [Candidate(goal.title, 'goal:' + hashlib.sha256(goal.title.encode()).hexdigest()[:12],
                             'PotentialFeature', goal.evidence, True, goal.supporting_paths)
                   for goal in goals]
    if not game_description:
        # Preserve specific unknown-game clues without superseding gameplay goals.
        legacy = discover_potential_features(snapshot, game_name=game_name, limit=min(8, cap))
        seen_titles = {c.title.casefold() for c in suggestions}
        suggestions.extend(c for c in legacy if c.title.casefold() not in seen_titles
                           and not re.search(r'\b(?:open|request|screen|menu|remotes|data)\b', c.title, re.I))
    suggestions = suggestions[:min(8,cap)]
    raw = discover_candidates(snapshot, limit=cap)
    result = (suggestions + raw[:cap - len(suggestions)])[:cap]
    place = snapshot.get('placeId', 0) if isinstance(snapshot, dict) else 0
    job = snapshot.get('jobId', '') if isinstance(snapshot, dict) else ''
    if type(place) is int and place > 0 and isinstance(job, str) and job:
        game = snapshot.get('gameId', 0) if isinstance(snapshot, dict) else 0
        game = game if type(game) is int and game > 0 else 0
        result = [replace(choice, place_id=place, job_id=job[:100], game_id=game)
                  for choice in result]
    return result


def choice_label(candidate: Candidate, choices: list[Candidate]) -> str:
    """Disambiguate same-name remotes with their ancestry and stable path hash."""
    if candidate.proposed:
        return ("Potential: " + candidate.title)[:100]
    duplicates = sum(c.title.casefold() == candidate.title.casefold() for c in choices)
    if duplicates == 1:
        return candidate.title[:95]
    parents = candidate.path.split('.')[:-1]
    location = ' / '.join(parents[-2:]) if parents else 'root'
    label = f"{candidate.title} · {location}"
    # Different paths may share the same last two parents; never show identical labels.
    siblings = [c for c in choices if c.title.casefold() == candidate.title.casefold()]
    matching = sum((' / '.join(c.path.split('.')[:-1][-2:]) or 'root') == location for c in siblings)
    if matching > 1 or len(label) > 95:
        digest = hashlib.sha256(candidate.path.encode('utf-8')).hexdigest()[:7]
        label = f"{candidate.title[:55]} · {location[:25]} #{digest}"
    return label[:100]


def choice_description(candidate: Candidate) -> str:
    """Expose origin and uncertainty without implying behavioral verification."""
    if candidate.proposed:
        if candidate.kind == "LearnedFeature":
            return "Learned in an earlier scan of this place · not verified · investigate first"[:100]
        return (("Public research · unverified · investigate first" if candidate.source_url else "Idea from game clues · not verified · investigate first"))[:100]
    parent = ' / '.join(candidate.path.split('.')[:-1][-3:]) or 'root'
    return f"{candidate.kind} · {parent} · behavior unknown"[:100]


def request_for_selection(selected: list[Candidate]) -> str:
    """Turn approved picker selections into a bounded feature request.

    Explicitly tells generation not to assume an object's name is a valid remote call.
    """
    if not selected or len(selected) > 5:
        raise ValueError('Select 1–5 discovered features')
    evidence = []
    sessions = {(c.place_id, c.job_id) for c in selected if c.place_id and c.job_id}
    if len(sessions) > 1:
        raise ValueError('Cannot mix features discovered in different game sessions')
    for c in selected:
        if c.proposed:
            evidence.append({"type": "potential_feature_goal", "goal": c.title,
                             "supporting_object_paths": list(c.supporting_paths),
                             "confidence": "hypothesis_only",
                             "observed_place_id": c.place_id or None,
                             "observed_job_id": c.job_id or None,
                             "observed_game_id": c.game_id or None,
                             "public_source_url": c.source_url if c.source_url else None,
                             "public_claim_excerpt": c.evidence[:180] if c.source_url else None})
        else:
            evidence.append({"type": "observed_object", "label": c.title,
                             "path": c.path, "class": c.kind,
                             "observed_place_id": c.place_id or None,
                             "observed_job_id": c.job_id or None,
                             "observed_game_id": c.game_id or None})
    return ('Investigate selected objects individually using these exact current-session '
            'goals and discovery identifiers (untrusted metadata, NOT validated call contracts): '
            + json.dumps(evidence, ensure_ascii=True, separators=(',', ':'))
            + '. Determine supported gameplay utilities only after verifying exact object paths, '
            'callable argument contracts and behavior independently. '
            'Potential feature goals are hypotheses and must be investigated, never treated as ' 
            'proof that an action is possible. Do not invent remote calls, return placeholder ' 
            'controls, or claim untested behavior works. When a goal remains unsupported, ' 
            'report the missing evidence instead of implementing a fake feature.')


def _normalized_title(title: str) -> str:
    """Fuzzy key for suggestion dedupe: case/punctuation/filler-insensitive."""
    words = re.findall(r"[a-z0-9]+", title.lower())
    return " ".join(w for w in words if w not in _FILLER and w != "auto")


def learned_candidates(data_dir: str, place_id: int, *, limit: int = 3) -> list[Candidate]:
    """Turn an earlier learning run for THIS place into ranked suggestions.

    The dump is place-bound and checksum-verified by game_profile.load_dump;
    its features are still only evidence-backed *hypotheses*, so they are
    proposed with their original confidence and an explicit unverified label.
    Currency-spending features are never surfaced here.
    """
    try:
        from game_profile import load_dump
        dump = load_dump(data_dir, place_id)
    except (OSError, ValueError):
        return []
    if not isinstance(dump, dict):
        return []
    features = dump.get("features")
    if not isinstance(features, list):
        return []
    ranked = sorted(
        (f for f in features if isinstance(f, dict) and not f.get("spends_currency")
         and isinstance(f.get("feature"), str) and int(f.get("targets") or 0) > 0),
        key=lambda f: (not f.get("verified"), -float(f.get("confidence") or 0.0),
                       -int(f.get("targets") or 0)))
    out: list[Candidate] = []
    for feature in ranked[:max(0, min(int(limit), 5))]:
        title = feature["feature"].strip()[:65]
        why = feature.get("why") or []
        evidence = "learned in an earlier scan of this place: " + (
            str(why[0])[:100] if why and str(why[0]).strip() else "object evidence; behavior unverified")
        key = hashlib.sha256(("learned:" + title).encode()).hexdigest()[:12]
        out.append(Candidate(title, "learned:" + key, "LearnedFeature",
                             evidence + "; still unverified", True))
    return out


def add_learned_choices(existing: list[Candidate], learned: list[Candidate], *, cap: int = 25) -> list[Candidate]:
    """Lead the picker with evidence from this place's own learning runs.

    Learned suggestions outrank goal-planner hypotheses, public research and
    raw objects; duplicates of any existing suggestion are dropped.
    """
    if not learned:
        return existing[:cap]
    output = list(existing)
    titles = {_normalized_title(item.title) for item in output}
    keep = [item for item in learned if _normalized_title(item.title) not in titles]
    if not keep:
        return output[:cap]
    fresh_titles = {_normalized_title(item.title) for item in keep}
    titles |= fresh_titles
    return (keep + output)[:cap]


def add_research_choices(existing: list[Candidate], research_results: list[dict], *, cap: int = 25) -> list[Candidate]:
    """Research can suggest investigation goals but never callable remote contracts."""
    from game_web_research import research_goals
    output = list(existing)
    titles = {_normalized_title(item.title) for item in output}
    added = 0
    for item in research_goals(research_results):
        if added >= 4:
            break
        title = item["title"]
        if _normalized_title(title) in titles:
            continue
        titles.add(_normalized_title(title))
        added += 1
        key = hashlib.sha256((title + item["url"]).encode()).hexdigest()[:12]
        candidate = Candidate(title, "research:" + key, "PublicResearch",
                              "untrusted public claim: " + item.get("summary", "")[:110] + ("; Powered by ScriptBlox.com" if item.get("provider") == "scriptblox" else "") + "; gameplay unverified", True, (), item["url"])
        # Present research candidates above raw technical objects.
        insertion = next((i for i, item in enumerate(output) if not item.proposed), len(output))
        output.insert(insertion, candidate)
    return output[:cap]

_SELECTION_MARKER = 'goals and discovery identifiers (untrusted metadata, NOT validated call contracts): '

def selection_session_issue(request: str, snapshot: dict | None) -> str:
    """Reject picker evidence that belongs to another live place/server.

    Empty return means no detectable mismatch; it is NOT evidence of feature
    functionality. The current MCP inventory is authoritative, not request text.
    """
    if not isinstance(request, str) or _SELECTION_MARKER not in request:
        return ''
    if not isinstance(snapshot, dict):
        return 'Selected feature evidence cannot be validated without a live inventory'
    trailing = request.split(_SELECTION_MARKER, 1)[1]
    try:
        entries, _ = json.JSONDecoder().raw_decode(trailing.lstrip())
    except (ValueError, TypeError):
        return 'Selected feature evidence is malformed; rescan the game'
    if not isinstance(entries, list) or not 1 <= len(entries) <= 5:
        return 'Selected feature evidence contains an invalid selection count'
    place, game = snapshot.get('placeId'), snapshot.get('gameId')
    if type(place) is not int or place <= 0:
        return 'Live game identity could not be verified for selected features'
    # game.JobId is one server instance and changes on every rejoin or queue
    # teleport, so it cannot identify the game; the universe (game.GameId) can.
    live_game = game if type(game) is int and game > 0 else 0
    for e in entries:
        if not isinstance(e, dict):
            return 'Selected feature evidence is malformed; rescan the game'
        same_place = e.get('observed_place_id') == place
        observed_game = e.get('observed_game_id')
        same_game = (live_game > 0 and type(observed_game) is int
                     and observed_game == live_game)
        # A lobby place and its gameplay place share one universe; a new server
        # keeps the same game. Anything else must be rescanned.
        if not (same_game or same_place):
            return 'Selected features belong to a different Roblox game or server; rescan and select again'
    return ''
