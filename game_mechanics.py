"""Conservative game-goal discovery from untrusted, client-visible metadata.

A goal is a question for further investigation, never permission to call a remote.
No network calls, game actions, or fixed game-specific feature lists.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

# Broad reusable gameplay intent families, not game-specific unlock lists.
_ACTIONS = {
    'collect': 'Collect', 'claim': 'Claim', 'reward': 'Claim', 'harvest': 'Harvest',
    'mine': 'Mine', 'dig': 'Dig', 'sweep': 'Sweep', 'clean': 'Clean',
    'steal': 'Steal', 'grab': 'Collect', 'pickup': 'Collect',
    'sell': 'Sell', 'deposit': 'Deposit', 'empty': 'Empty',
    'equip': 'Equip', 'unequip': 'Unequip', 'upgrade': 'Upgrade',
    'craft': 'Craft', 'build': 'Build', 'rebirth': 'Rebirth',
    'roll': 'Roll', 'fish': 'Fish', 'plant': 'Plant', 'attack': 'Attack',
    'train': 'Train', 'quest': 'Complete quest', 'shop': 'Use shop',
}
_GENERIC = {'remote', 'remotes', 'request', 'data', 'event', 'function', 'module',
            'service', 'client', 'server', 'ui', 'gui', 'screen', 'menu', 'open',
            'trigger', 'update', 'handler', 'action', 'system', 'root', 'workspace',
            'replicated', 'storage', 'prompt', 'point', 'part', 'folder', 'base',
            'lobby', 'game', 'main', 'the', 'and', 'for', 'all', 'auto', 'player',
            'players', 'local', 'stats', 'stat', 'button', 'interact'}
_KINDS = {'ProximityPrompt', 'ClickDetector', 'Tool', 'RemoteEvent', 'RemoteFunction', 'UnreliableRemoteEvent'}


def words(value: str) -> list[str]:
    value = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', value[:140])
    return re.findall(r'[a-z]{2,24}', value.replace('_', ' ').lower())[:24]


def _display(value: str) -> str:
    return ' '.join(w.capitalize() for w in words(value)[:3])


@dataclass(frozen=True)
class MechanicsGoal:
    title: str
    evidence_paths: tuple[str, ...]
    origin: str
    priority: int
    explanation: str


def infer_goals(snapshot: dict | None, game_name: str = '', *, limit: int = 8) -> list[MechanicsGoal]:
    """Rank game-relevant investigation hypotheses; never infer call contracts.

    A raw remote name alone is weak evidence; prompts/tools and gameplay nouns
    take priority. Repeated names become one goal, preserving distinct paths.
    """
    records = snapshot.get('records', []) if isinstance(snapshot, dict) else []
    if not isinstance(records, list):
        records = []
    title_terms = words(game_name) if isinstance(game_name, str) else []
    if len(title_terms) >= 2 and title_terms[0] == 'place' and title_terms[1].isdigit():
        title_terms = []
    groups: dict[tuple[str, str], dict] = {}

    def add(action: str, noun: str, *, path: str = '', score: int = 0, origin: str = '') -> None:
        if noun in _GENERIC or not noun:
            return
        # Avoid advertising invented calls to an object whose semantics are unknown.
        label = f'Investigate {action.lower()} {noun}'
        key = (action.casefold(), noun.casefold())
        item = groups.setdefault(key, {'title': label, 'paths': set(), 'origins': set(), 'score': 0})
        if path:
            item['paths'].add(path)
        item['origins'].add(origin)
        item['score'] = max(item['score'], score)

    # Game title provides a hypothesis, not evidence of a callable mechanism.
    for ix, token in enumerate(title_terms):
        if token in _ACTIONS and _ACTIONS[token] not in ('Use shop', 'Complete quest'):
            noun = next((w for w in title_terms[ix + 1:ix + 5] if w not in _GENERIC and w not in _ACTIONS), '')
            if noun:
                add(_ACTIONS[token], noun, score=65, origin='game title')

    for obj in records[:512]:
        if not isinstance(obj, dict):
            continue
        kind, path, name = obj.get('class'), obj.get('path'), obj.get('name')
        if kind not in _KINDS or not isinstance(path, str) or not isinstance(name, str) or not (1 <= len(path) <= 140):
            continue
        # A name may repeat across different paths; preserve *all* supporting paths.
        terms = words(name)
        parents = [part for segment in path.split('.')[-4:-1] for part in words(segment)]
        strength = 80 if kind in ('ProximityPrompt', 'ClickDetector', 'Tool') else 45
        for pos, token in enumerate(terms):
            if token in _ACTIONS:
                noun = next((w for w in terms[pos+1:pos+4] if w not in _GENERIC and w != token), '')
                if not noun:
                    noun = next((w for w in reversed(parents) if w not in _GENERIC and w != token), '')
                if not noun and kind in ('ProximityPrompt', 'ClickDetector'):
                    noun = 'interaction'
                if noun:
                    add(_ACTIONS[token], noun, path=path, score=strength, origin=f'{kind} name')
        # A named prompt can imply a plausible interaction without a verb.
        if kind in ('ProximityPrompt', 'ClickDetector') and not any(t in _ACTIONS for t in terms):
            noun = next((w for w in terms + list(reversed(parents)) if w not in _GENERIC), '')
            if noun:
                add('Interact with', noun, path=path, score=70, origin=f'{kind} object')
    result = []
    for item in sorted(groups.values(), key=lambda x: (-x['score'], -len(x['paths']), x['title'])):
        result.append(MechanicsGoal(item['title'], tuple(sorted(item['paths']))[:8],
                                    ', '.join(sorted(item['origins'])), item['score'],
                                    'Potential gameplay goal; exact implementation and outcome unverified'))
    return result[:max(0, min(int(limit), 8))]
