"""Read-only OFF/ON rate comparisons, not automated gameplay verification.

The user controls the feature. Captures are tied to exact channel, place,
server job, script hash, feature ID, and time. Metrics are discovered from
client-visible observations rather than a fixed currency/stat whitelist.
"""
from __future__ import annotations

import math
import time
import os
import threading
import uuid
from contextlib import contextmanager
from typing import Any
from feature_outcomes import _safe_path, _atomic, MAX_AGE
import json

SCHEMA = 1
# Protect read-modify-write trial transactions. flock provides cross-process
# exclusion on the Linux VPS; the per-process RLock covers threads too.
_TRIAL_LOCK = threading.RLock()
try:
    import fcntl
except ImportError:  # non-POSIX development/test hosts
    fcntl = None

@contextmanager
def _trial_transaction(path):
    with _TRIAL_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path) + '.lock', os.O_CREAT | os.O_RDWR, 0o600)
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

MIN_WINDOW_SECONDS = 5
MAX_TRIAL_SECONDS = MAX_AGE
MAX_TOTAL_SECONDS = 1200


def _path(root: str, channel: int, place: int, sha: str, feature: str):
    return _safe_path(root, channel, place, sha, feature).with_suffix('.dynamic.json')


def _load(path):
    try:
        doc = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError('no active dynamic test; start with /featureoffstart') from exc
    if not isinstance(doc, dict) or doc.get('schema') != SCHEMA:
        raise ValueError('invalid dynamic test record')
    return doc


def _check_observation(obs, place):
    if not isinstance(obs, dict) or obs.get('place') != place or not isinstance(obs.get('job'), str) or not obs['job']:
        raise ValueError('wrong game or missing server job')
    stats = obs.get('stats')
    if not isinstance(stats, list) or len(stats) > 16:
        raise ValueError('invalid metric observation')
    seen = set()
    for entry in stats:
        if not isinstance(entry, dict) or set(entry) != {'n', 't', 'v'}:
            raise ValueError('invalid metric entry')
        name, kind, value = entry['n'], entry['t'], entry['v']
        if not isinstance(name, str) or not name or len(name)>32 or name in seen:
            raise ValueError('duplicate or invalid metric')
        seen.add(name)
        if kind == 'number':
            if type(value) not in (int, float) or not math.isfinite(value) or abs(value)>1e15:
                raise ValueError('invalid numeric metric')
        elif kind == 'boolean':
            if type(value) is not bool:
                raise ValueError('invalid boolean metric')
        else:
            raise ValueError('unsupported metric type')



def _check_saved_phases(doc: dict, names: tuple[str, ...]) -> None:
    """Fail closed if a saved measurement was edited, truncated, or reordered."""
    recorded = doc.get('phases')
    if not isinstance(recorded, dict) or len(recorded) >= len(names):
        raise ValueError('corrupt saved measurement phases')
    if set(recorded) != set(names[:len(recorded)]):
        raise ValueError('corrupt saved measurement sequence')
    previous = None
    for phase in names[:len(recorded)]:
        entry = recorded[phase]
        if not isinstance(entry, dict) or set(entry) != {'time','observation'}:
            raise ValueError('corrupt saved measurement entry')
        when = entry['time']
        if type(when) not in (int, float) or not math.isfinite(when):
            raise ValueError('corrupt saved measurement timestamp')
        if previous is not None and when <= previous:
            raise ValueError('corrupt saved measurement chronology')
        previous = when
        _check_observation(entry['observation'], doc['place_id'])
        if entry['observation']['job'] != doc['job_id']:
            raise ValueError('corrupt saved measurement server identity')
    for prefix in ('off', 'on'):
        if prefix+'_end' in recorded:
            duration=recorded[prefix+'_end']['time']-recorded[prefix+'_start']['time']
            if not MIN_WINDOW_SECONDS <= duration <= MAX_TRIAL_SECONDS:
                raise ValueError('corrupt saved measurement duration')
    if recorded and (previous-recorded['off_start']['time'] > MAX_TOTAL_SECONDS):
        raise ValueError('corrupt saved measurement total duration')

def _record_phase_unlocked(root: str, channel: int, place: int, sha: str, feature: str,
                 phase: str, observation: dict, *, now: float | None = None) -> dict:
    """Phase order: off_start, off_end, on_start, on_end.

    Neither this function nor the Discord command activates any feature.
    """
    phases = ('off_start', 'off_end', 'on_start', 'on_end')
    if phase not in phases:
        raise ValueError('invalid measurement phase')
    now = time.time() if now is None else float(now)
    if not math.isfinite(now):
        raise ValueError('invalid sample timestamp')
    _check_observation(observation, place)
    path = _path(root, channel, place, sha, feature)
    if phase == 'off_start':
        doc = {'schema': SCHEMA, 'script_sha256': sha, 'place_id': place,
               'channel_id': channel, 'feature_id': feature, 'job_id': observation['job'],
               'trial_id': uuid.uuid4().hex, 'phases': {}}
    else:
        doc = _load(path)
        if any((doc.get('script_sha256') != sha, doc.get('place_id') != place,
                doc.get('channel_id') != channel, doc.get('feature_id') != feature,
                doc.get('job_id') != observation['job'])):
            raise ValueError('script, feature or Roblox server changed; restart test')
        if (not isinstance(doc.get('phases'), dict)
                or not isinstance(doc['phases'].get('off_start'), dict)
                or type(doc['phases']['off_start'].get('time')) not in (int, float)):
            raise ValueError('corrupt trial state; restart the OFF baseline')
        _check_saved_phases(doc, phases)
        if now - doc['phases']['off_start']['time'] > MAX_TOTAL_SECONDS:
            raise ValueError('test exceeded total time window; restart test')
    phase_index = phases.index(phase)
    recorded = doc['phases']
    if set(recorded) != set(phases[:phase_index]) or len(recorded) != phase_index:
        raise ValueError(f'out-of-order phase: expected {phases[len(recorded)] if len(recorded)<4 else "new off_start"}')
    if phase_index:
        previous = recorded[phases[phase_index-1]].get('time')
        if type(previous) not in (int, float) or not math.isfinite(previous):
            raise ValueError('corrupt phase timestamp')
        if now <= previous:
            raise ValueError('sample timestamps must increase')
        if (phase in ('off_end', 'on_end') and
                (now-previous<MIN_WINDOW_SECONDS or now-previous>MAX_TRIAL_SECONDS)):
            raise ValueError(f'measurement window must be {MIN_WINDOW_SECONDS}–{MAX_TRIAL_SECONDS} seconds')
    recorded[phase] = {'time': now, 'observation': observation}
    if phase == 'on_end':
        result = compare_phases(doc)
        _atomic(path.with_suffix('.result.json'), result)
        # Keep bounded, hash-bound observations for repeatability assessments.
        history_path = path.with_suffix('.trials.json')
        try:
            old = json.loads(history_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            old = {}
        history = old.get('trials', []) if isinstance(old, dict) else []
        if not isinstance(history, list):
            history = []
        compatible = (isinstance(old, dict) and old.get('script_sha256') == sha
                      and old.get('job_id') == observation['job']
                      and old.get('place_id') == place
                      and old.get('feature_id') == feature)
        if not compatible:
            history = []
        history.append(result)
        _atomic(history_path, {'schema': 1, 'script_sha256': sha,
              'job_id': observation['job'], 'place_id': place,
              'feature_id': feature, 'trials': history[-10:]})
        path.unlink(missing_ok=True)
        return result
    _atomic(path, doc)
    return {'status': 'phase_recorded', 'phase': phase, 'next_phase': phases[phase_index+1],
            'script_sha256': sha, 'job_id': observation['job']}


def record_phase(root: str, channel: int, place: int, sha: str, feature: str,
                 phase: str, observation: dict, *, now: float | None = None) -> dict:
    """Serialize the complete four-phase transaction for this feature."""
    path = _path(root, channel, place, sha, feature)
    with _trial_transaction(path):
        return _record_phase_unlocked(root, channel, place, sha, feature,
                                      phase, observation, now=now)


def compare_phases(doc: dict) -> dict:
    phases = doc['phases']
    for phase in ('off_start','off_end','on_start','on_end'):
        if phase not in phases:
            raise ValueError('incomplete measurement')
    def stats(k):
        return {s['n']:s for s in phases[k]['observation']['stats']}
    a,b,c,d = [stats(k) for k in ('off_start','off_end','on_start','on_end')]
    common = sorted(a.keys() & b.keys() & c.keys() & d.keys())
    off_dt = phases['off_end']['time']-phases['off_start']['time']
    on_dt = phases['on_end']['time']-phases['on_start']['time']
    results = []
    for name in common:
        values=(a[name],b[name],c[name],d[name])
        if not all(v['t']==values[0]['t'] for v in values):
            continue
        if values[0]['t']=='number':
            off_rate=(values[1]['v']-values[0]['v'])/off_dt
            on_rate=(values[3]['v']-values[2]['v'])/on_dt
            delta=on_rate-off_rate
            results.append({'name':name,'kind':'numeric_rate','off_rate_per_second':round(off_rate,6),
                            'on_rate_per_second':round(on_rate,6),'rate_difference_per_second':round(delta,6),
                            'off_delta':values[1]['v']-values[0]['v'],
                            'on_delta':values[3]['v']-values[2]['v'],
                            'relative_rate_change_percent':(round(100*delta/abs(off_rate),2)
                                                             if abs(off_rate)>1e-9 else None)})
        elif values[0]['t']=='boolean':
            results.append({'name':name,'kind':'boolean_transition',
                            'off_start':values[0]['v'],'off_end':values[1]['v'],
                            'on_start':values[2]['v'],'on_end':values[3]['v']})
    incomplete=any(phases[k]['observation'].get('truncated',False) for k in phases)
    status = 'comparative_observations' if results else 'inconclusive_no_comparable_metrics'
    return {'schema':SCHEMA,'status':status,'script_sha256':doc['script_sha256'],
            'trial_id':doc.get('trial_id'),
            'place_id':doc['place_id'],'job_id':doc['job_id'],'feature_id':doc['feature_id'],
            'off_seconds':round(off_dt,3),'on_seconds':round(on_dt,3),
            'metrics':results,'metric_count':len(results),'incomplete':incomplete,
            'behavior_verified':False,
            'interpretation':('Feature OFF vs ON observations only; background trends, upgrades, '
                              'other players, lag and time-varying effects may confound the comparison. '
                              'Even a larger ON rate is not proof the feature caused it.')}


def load_trials(root: str, channel: int, place: int, sha: str, feature: str,
                *, job_id: str | None = None) -> list[dict]:
    """Read recent comparisons for this exact script/feature/server; never imply a pass."""
    path = _path(root, channel, place, sha, feature).with_suffix('.trials.json')
    try:
        doc=json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, OSError):
        return []
    if (not isinstance(doc, dict) or doc.get('schema')!=1
            or doc.get('script_sha256')!=sha or doc.get('place_id')!=place
            or doc.get('feature_id')!=feature
            or (job_id is not None and doc.get('job_id')!=job_id)):
        return []
    trials=doc.get('trials')
    return [x for x in trials[-10:] if isinstance(x,dict)] if isinstance(trials,list) else []
