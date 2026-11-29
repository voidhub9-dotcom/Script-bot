"""Read-only acceptance probe for ScriptBot's Oracle VPS/UGPhone bridge.

Usage:
  python3 production_readiness.py --live
  python3 production_readiness.py --live --target-place 123 --target-universe 456 --json

This NEVER selects clients, fires gameplay remotes, executes a saved script,
teleports, resets supervisor state, or launches Android/Roblox. The optional
code-inspection query ONLY reads game.PlaceId, game.GameId and game.JobId.
JobId is client-reported metadata, not authoritative server-side proof.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from config import Config, load_env
from session_supervisor import parse_fingerprint

_READ_IDENTITY = ('return "SB_SESSION_ID:"..tostring(game.PlaceId)..":"..'
                  'tostring(game.GameId)..":"..tostring(game.JobId)')
_UNSAFE = {"interrupted", "quarantined", "recovering"}
_CLIENT_PLACE = re.compile(r"\bplace\s*=\s*(\d+)\b", re.IGNORECASE)


def _presence_state(raw: str) -> tuple[str, list[int]]:
    """Classify a registry read without trusting it as execution proof."""
    response = str(raw or '').strip()
    if response.startswith('ERROR:'):
        return 'registry_error', []
    places = [int(value) for value in _CLIENT_PLACE.findall(response)]
    if places:
        return 'registered', sorted(set(places))[:20]
    if any(phrase in response.lower() for phrase in (
        'no roblox client', 'no clients', '0 clients', 'no active client',
        'no connected client', 'empty registry', '[]',
    )):
        return 'no_registered_client', []
    return 'unknown', []


def _inspection_error_type(raw: str) -> str:
    """Return only a safe category, never the raw bridge error body."""
    message = str(raw).lower()
    if any(term in message for term in ('no client', 'not connected', 'client expired', 'client not found', 'client offline')):
        return 'client_unavailable'
    if any(term in message for term in ('timeout', 'timed out', 'deadline')):
        return 'inspection_timeout'
    if any(term in message for term in ('session expired', 'session not found', 'invalid session')):
        return 'inspection_session_expired'
    return 'inspection_handler_error'



def endpoint_issue(url: str, token: str) -> str | None:
    """Never send credentials over non-TLS public connections."""
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        host = (parts.hostname or '').lower()
        if parts.username or parts.password or parts.fragment:
            return "bridge_url_contains_credentials_or_fragment"
        if scheme not in ('http', 'https') or not host:
            return "invalid_bridge_url"
        if scheme == 'http' and host not in ('127.0.0.1', 'localhost', '::1'):
            return "non_tls_remote_bridge"
        if host not in ('127.0.0.1', 'localhost', '::1') and not token:
            return "remote_bridge_without_token"
    except ValueError:
        return "invalid_bridge_url"
    return None


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        obj = json.loads(path.read_text(encoding='utf-8'))
        return obj if isinstance(obj, dict) else None
    except (OSError, ValueError, UnicodeError):
        return None


def _nonnegative_int(value: Any) -> int:
    try:
        result = int(value)
        return result if result > 0 else 0
    except (TypeError, ValueError, OverflowError):
        return 0


def saved_state(data_dir: str | Path, *, target_place: int = 0,
                target_universe: int = 0) -> dict[str, Any]:
    """Read files WITHOUT instantiating SessionSupervisor or writing to data/."""
    root = Path(data_dir)
    selected_path = root / 'selected-game.json'
    stored = _read_json(selected_path) or {}
    place = target_place or _nonnegative_int(stored.get('placeId'))
    universe = target_universe or _nonnegative_int(stored.get('universeId'))
    state_path = root / 'session_supervisor.json'
    state = _read_json(state_path) if state_path.exists() else None
    if state_path.exists() and (state is None or state.get('schema') != 1):
        status = 'invalid'
        active = True  # invalid state is NOT permission to proceed
    else:
        status = str((state or {}).get('status') or 'not_initialized')
        active = bool((state or {}).get('active_operation'))
    if status not in {'unknown','healthy','degraded','recovering','quarantined',
                      'interrupted','not_initialized'}:
        status = 'invalid'
        active = True
    persisted_place = _nonnegative_int((state or {}).get('target_place_id'))
    persisted_universe = _nonnegative_int((state or {}).get('target_universe_id'))
    # A selected-game request can get ahead of the last recorded supervisor
    # target. This is NOT confirmation that the new game has been adopted.
    mismatch = bool(state and persisted_place and place and persisted_place != place)
    mismatch |= bool(state and persisted_universe and universe and persisted_universe != universe)
    return {
        'target_place_id': place,
        'target_universe_id': universe,
        'supervisor_status': status,
        'active_operation': active,
        'manual_review_required': status in _UNSAFE or status == 'invalid' or active,
        'selection_pending_revalidation': mismatch,
    }


async def probe_bridge(config: Config, *, target_place: int = 0,
                       target_universe: int = 0, timeout: float = 12.0,
                       client_factory=None) -> dict[str, Any]:
    """Read-only MCP health probe. Never dispatch or replay gameplay actions.

    A failed inspection may be retried once using a fresh MCP session only if
    time remains. No client registry entry is ever promoted to verified identity.
    """
    report: dict[str, Any] = {
        'transport': 'not_checked', 'inspection_contract': 'not_checked',
        'identity': 'unavailable', 'place_id': None, 'universe_id': None,
        'session_tag': None, 'reason': None, 'bridge_ready': False,
        'evidence': 'client_reported_only', 'client_presence': 'not_checked',
        'registered_places': [], 'inspection_error_kind': None,
        'inspection_attempts': 0,
    }
    issue = endpoint_issue(config.mcp_url, config.mcp_token)
    if issue:
        report['reason'] = issue
        return report
    if client_factory is None:
        from mcp_client import MCPClient
        client_factory = MCPClient

    async def once():
        async with client_factory(config.mcp_url, config.mcp_token,
                                  timeout=max(2, min(12, int(timeout)))) as mcp:
            report['transport'] = 'connected'
            await mcp.list_tools()
            # Registry is diagnostic only. A present client is not proof that
            # its executor is alive or that a particular game is loaded.
            registry = mcp.find_tool('list-clients', 'clients')
            if registry:
                try:
                    registry_raw = await mcp.call_tool(registry, {})
                    state, places = _presence_state(registry_raw)
                    report['client_presence'] = state
                    report['registered_places'] = places
                except Exception:
                    report['client_presence'] = 'registry_error'
                if report['client_presence'] == 'no_registered_client':
                    report['reason'] = 'no_registered_client'
                    return
            else:
                report['client_presence'] = 'registry_tool_unavailable'

            tool = mcp.find_tool('get-data-by-code', 'data-by-code')
            key = mcp.arg_key(tool, 'code', 'source', 'script') if tool else None
            if not tool or not key:
                report['inspection_contract'] = 'missing'
                report['reason'] = 'read_only_inspection_tool_unavailable'
                return
            report['inspection_contract'] = 'available'
            report['inspection_attempts'] += 1
            raw = await mcp.call_tool(tool, {key: _READ_IDENTITY})
            if str(raw).lstrip().startswith('ERROR:'):
                report['inspection_error_kind'] = _inspection_error_type(str(raw))
                report['reason'] = report['inspection_error_kind']
                return
            identity = parse_fingerprint(str(raw))
            if not identity:
                report['reason'] = 'session_fingerprint_unavailable'
                return
            report['place_id'] = identity['place_id']
            report['universe_id'] = identity['universe_id']
            report['session_tag'] = hashlib.sha256(
                identity['job_id'].encode('utf-8')).hexdigest()[:12]
            if target_universe and identity['universe_id'] != int(target_universe):
                report['identity'] = 'wrong_universe'
                report['reason'] = 'connected_to_other_universe'
            elif target_place and identity['place_id'] != int(target_place):
                if target_universe and identity['universe_id'] == int(target_universe):
                    report['identity'] = 'same_universe_other_place'
                    report['bridge_ready'] = True
                else:
                    report['identity'] = 'wrong_place'
                    report['reason'] = 'connected_to_other_place'
            else:
                report['identity'] = 'matched'
                report['bridge_ready'] = True
                report['reason'] = None
                report['inspection_error_kind'] = None

    budget = max(2., min(float(timeout), 30.))
    deadline = asyncio.get_running_loop().time() + budget
    for attempt in range(2):
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            report['reason'] = 'bridge_probe_timed_out'
            break
        try:
            await asyncio.wait_for(once(), timeout=remaining)
        except asyncio.TimeoutError:
            report['reason'] = 'bridge_probe_timed_out'
            report['inspection_error_kind'] = 'inspection_timeout' if report['inspection_attempts'] else None
        except Exception as exc:
            # Never include raw exception strings: they might contain tokens.
            report['reason'] = ('bridge_protocol_failure' if exc.__class__.__name__ == 'MCPError'
                                else 'bridge_connection_failed')
        # Only known transient read-only inspection failures are eligible for
        # one re-probe; never retry ambiguous identity or wrong-game results.
        if (attempt == 0 and report['reason'] in {
            'client_unavailable', 'inspection_timeout',
            'inspection_session_expired', 'inspection_handler_error',
            'bridge_probe_timed_out',
        } and deadline - asyncio.get_running_loop().time() > 1.0):
            await asyncio.sleep(.2)
            continue
        break
    return report


def overall(state: dict[str, Any], bridge: dict[str, Any] | None) -> dict[str, Any]:
    if state['manual_review_required']:
        result = 'BLOCKED_MANUAL_REVIEW'
    elif state.get('selection_pending_revalidation'):
        result = 'SELECTION_PENDING_REVALIDATION'
    elif bridge is None:
        result = 'LIVE_PROBE_NOT_RUN'
    elif not bridge['bridge_ready']:
        result = 'NOT_READY'
    elif state['target_place_id'] <= 0:
        result = 'NO_SELECTED_GAME'
    else:
        result = 'READY_FOR_CONTROLLED_SMOKE_TEST'
    return {'result': result, 'supervisor': state, 'bridge': bridge,
            'limitations': ['no APK/process restart verification',
                            'no server-authenticated gameplay confirmation',
                            'no script execution was attempted']}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Read-only ScriptBot bridge and session diagnostics')
    parser.add_argument('--live', action='store_true', help='probe MCP bridge using read-only inspection')
    parser.add_argument('--json', action='store_true', help='emit JSON without tokens or raw JobId')
    parser.add_argument('--target-place', type=int, default=0)
    parser.add_argument('--target-universe', type=int, default=0)
    parser.add_argument('--timeout', type=float, default=12.0)
    parser.add_argument('--data-dir', default=None)
    args = parser.parse_args(argv)
    if args.target_place < 0 or args.target_universe < 0:
        parser.error('target IDs must not be negative')
    load_env(Path(__file__).resolve().parent / '.env')
    cfg = Config.from_env()
    state = saved_state(args.data_dir or cfg.data_dir,
                        target_place=args.target_place,target_universe=args.target_universe)
    bridge = asyncio.run(probe_bridge(cfg,
                    target_place=state['target_place_id'],
                    target_universe=state['target_universe_id'],
                    timeout=args.timeout)) if args.live else None
    result = overall(state, bridge)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print('ScriptBot production readiness:', result['result'])
        print('Supervisor:', state['supervisor_status'],
              '(manual review required)' if state['manual_review_required'] else '')
        print('Selected place:', state['target_place_id'], 'universe:',state['target_universe_id'])
        if bridge:
            print('Bridge:', bridge['transport'], '| inspection:',bridge['inspection_contract'],
                  '| identity:',bridge['identity'], '| reason:',bridge['reason'] or 'none')
            print('Observed place:',bridge['place_id'], '| universe:',bridge['universe_id'],
                  '| session tag:',bridge['session_tag'])
        print('No gameplay action executed; a live integration test is still required.')
    return 0 if result['result'] == 'READY_FOR_CONTROLLED_SMOKE_TEST' else 1


if __name__ == '__main__':
    raise SystemExit(main())
