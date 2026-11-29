"""Feature-scoped, read-only verification hypotheses.

No feature names are whitelisted; plans use observed metric names and user-request
terms. Matching names suggests *what to measure*, never what the game does.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

from targeted_discovery import search_terms


def plan_for_feature(feature_id: str, title: str, script_sha: str,
                     metrics: list[dict[str, Any]], *, place_id: int) -> dict:
    if not re.fullmatch(r'[a-f0-9]{64}', script_sha):
        raise ValueError('invalid script hash')
    if not re.fullmatch(r'[A-Za-z0-9_-]{4,128}', feature_id):
        raise ValueError('invalid feature ID')
    if type(place_id) is not int or place_id<=0:
        raise ValueError('invalid place')
    terms=set(search_terms(title))
    candidates=[]
    for item in metrics[:64]:
        if not isinstance(item,dict): continue
        name,kind=item.get('n'),item.get('t')
        if not isinstance(name,str) or not 0<len(name)<=32 or kind not in ('number','boolean'):
            continue
        metric_terms=set(search_terms(re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', name.replace('.',' '))))
        score=len(terms & metric_terms)
        candidates.append({'name':name,'type':kind,'name_overlap':score,
                           'test':'rate_comparison' if kind=='number' else 'state_transition',
                           'claim':'candidate metric only; causal link unknown'})
    candidates.sort(key=lambda x:(-x['name_overlap'],x['name']))
    plan={'schema':1,'feature_id':feature_id,'title':title[:120],
          'place_id':place_id,'script_sha256':script_sha,
          'candidate_metrics':candidates[:16],
          'method':('Record feature OFF baseline, measure feature ON over an equal window, '
                    'and if practical repeat OFF/ON under comparable game conditions. '
                    'Do not claim success from an unrelated counter increasing.'),
          'automatic_actions':False,'behavior_verified':False,
          'safety':'Only user-approved reversible tests; never auto-fire undocumented remotes, spend currency, or trade.',
          'scope':'read-only client-visible metrics; other effects require game-specific sensors'}
    return plan


def evaluate_repeated_trials(plan: dict, results: list[dict], *, minimum_trials: int=2,
                             minimum_absolute_rate_difference: float=1e-6) -> dict:
    """Summarize observational OFF/ON trials conservatively.

    A repeated, positive change can be an association, NOT proof of efficacy.
    Mixed results and near-zero changes must not be labeled consistent successes.
    Imported/truncated history is treated as untrusted input.
    """
    if not isinstance(plan, dict) or not isinstance(plan.get('candidate_metrics'), list):
        raise ValueError('invalid feature plan')
    if not 1 <= minimum_trials <= 10:
        raise ValueError('invalid minimum trials')
    if (type(minimum_absolute_rate_difference) not in (int, float)
            or not math.isfinite(minimum_absolute_rate_difference)
            or minimum_absolute_rate_difference < 0):
        raise ValueError('invalid minimum rate difference')
    if not isinstance(results, list) or len(results) > 10:
        raise ValueError('invalid trials')
    target = [x['name'] for x in plan['candidate_metrics']
              if isinstance(x, dict) and isinstance(x.get('name'), str)
              and type(x.get('name_overlap')) in (int, float)
              and x['name_overlap'] > 0]
    if not target:
        return {'status': 'inconclusive', 'reason': 'no observable metric linked even by name',
                'behavior_verified': False, 'trials': 0}
    validated = []
    seen_ids = set()
    for r in results:
        if (not isinstance(r, dict) or r.get('script_sha256') != plan.get('script_sha256')
                or r.get('place_id') != plan.get('place_id')
                or r.get('feature_id') != plan.get('feature_id')
                or r.get('incomplete') or not isinstance(r.get('metrics'), list)
                or not r['metrics'] or not isinstance(r.get('job_id'), str)
                or not r['job_id'] or r.get('behavior_verified') is True):
            continue
        # New measurements carry unique trial IDs; duplicating one saved
        # comparison must not manufacture "repeated" evidence. Old reports
        # without IDs remain readable for backward compatibility.
        trial_id = r.get('trial_id')
        if trial_id is not None:
            if (not isinstance(trial_id, str) or not re.fullmatch(r'[0-9a-f]{32}', trial_id)
                    or trial_id in seen_ids):
                continue
            seen_ids.add(trial_id)
        # If durations are present, ensure OFF/ON windows really occurred.
        if any(key in r for key in ('off_seconds', 'on_seconds')):
            a, b = r.get('off_seconds'), r.get('on_seconds')
            if (type(a) not in (int, float) or type(b) not in (int, float)
                    or not math.isfinite(a) or not math.isfinite(b)
                    or a < 5 or b < 5 or a > 300 or b > 300):
                continue
        validated.append(r)
    if len(validated) < minimum_trials or len({r['job_id'] for r in validated}) != 1:
        return {'status': 'inconclusive', 'reason': 'insufficient comparable trials in one server',
                'behavior_verified': False, 'trials': len(validated)}
    comparisons = []
    for name in dict.fromkeys(target):
        deltas = []
        for r in validated:
            metric = next((m for m in r['metrics'] if isinstance(m, dict)
                           and m.get('name') == name and m.get('kind') == 'numeric_rate'), None)
            if metric is None:
                break
            delta = metric.get('rate_difference_per_second')
            if type(delta) not in (int, float) or not math.isfinite(delta):
                break
            deltas.append(delta)
        if len(deltas) != len(validated):
            # A boolean observation is a state transition, not a rate.
            # It is only suggestive when OFF remained unchanged and ON
            # transitioned, consistently across independent trials.
            bool_results = []
            for r in validated:
                metric = next((m for m in r['metrics'] if isinstance(m, dict)
                               and m.get('name') == name
                               and m.get('kind') == 'boolean_transition'), None)
                if metric is None:
                    break
                states = [metric.get(k) for k in ('off_start', 'off_end', 'on_start', 'on_end')]
                if not all(type(v) is bool for v in states):
                    break
                bool_results.append((states[0] != states[1], states[2] != states[3]))
            if len(bool_results) != len(validated):
                continue
            if all(not off and on for off, on in bool_results):
                classification = 'consistent_on_only_boolean_transition'
            elif all(not off and not on for off, on in bool_results):
                classification = 'observed_no_material_difference'
            else:
                classification = 'mixed_or_negligible_differences'
            comparisons.append({'name': name, 'trial_transitions': [
                    {'off_changed': off, 'on_changed': on} for off, on in bool_results],
                    'consistent_direction': classification == 'consistent_on_only_boolean_transition',
                    'classification': classification,
                    'mean_rate_difference': None})
            continue
        substantial = [abs(d) > minimum_absolute_rate_difference for d in deltas]
        positive = all(d > minimum_absolute_rate_difference for d in deltas)
        negative = all(d < -minimum_absolute_rate_difference for d in deltas)
        unchanged = not any(substantial)
        classification = ('observed_no_material_difference' if unchanged
                          else 'consistent_positive_difference' if positive
                          else 'consistent_negative_difference' if negative
                          else 'mixed_or_negligible_differences')
        comparisons.append({'name': name, 'trial_rate_differences': deltas,
                            'consistent_direction': positive or negative,
                            'classification': classification,
                            'mean_rate_difference': round(sum(deltas) / len(deltas), 6)})
    classifications = {x['classification'] for x in comparisons}
    status = ('inconclusive' if not comparisons
              else 'observed_no_material_difference' if classifications == {'observed_no_material_difference'}
              else 'consistent_observed_difference' if classifications <= {
                  'consistent_positive_difference', 'consistent_negative_difference',
                  'consistent_on_only_boolean_transition'}
              else 'mixed_observations')
    return {'status': status, 'behavior_verified': False, 'trials': len(validated),
            'metrics': comparisons,
            'interpretation': ('Read-only OFF/ON association, not proof of causation or working features. '
                               'No-effect and mixed trials must not be promoted to a success. '
                               'Changing game conditions and background trends may explain differences.')}
