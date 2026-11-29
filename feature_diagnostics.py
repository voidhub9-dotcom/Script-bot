"""Evidence-based, per-control diagnostics for saved ScriptBot versions.

This module NEVER runs a Lua action, enables a feature or declares gameplay
success. It combines exact-hash human receipts and read-only OFF/ON measurements
into repair *hypotheses*, not causal proof. All user-sourced notes are untrusted.
"""
from __future__ import annotations

import json
from typing import Any

from dynamic_outcomes import load_trials
from feature_test_plans import evaluate_repeated_trials, plan_for_feature


def _plan_from_trials(feature: Any, audit: Any, place_id: int,
                      trials: list[dict]) -> dict:
    metrics: dict[str, str] = {}
    for trial in trials:
        if not isinstance(trial, dict) or not isinstance(trial.get('metrics'), list):
            continue
        for metric in trial['metrics'][:32]:
            if not isinstance(metric, dict):
                continue
            name = metric.get('name')
            kind = metric.get('kind')
            if isinstance(name, str) and 0 < len(name) <= 32:
                if kind == 'numeric_rate':
                    metrics[name] = 'number'
                elif kind == 'boolean_transition':
                    metrics[name] = 'boolean'
    return plan_for_feature(feature.feature_id, feature.title,
                            audit.script_sha256,
                            [{'n': name, 't': kind} for name, kind in sorted(metrics.items())],
                            place_id=place_id)


def diagnose_feature(audit: Any, feature_index: int, root: str, channel_id: int,
                     place_id: int, receipts: dict[str, dict] | None = None) -> dict:
    """Return an evidence-only summary for a 1-based saved control index.

    Matching script hashes are enforced by the artifact paths and by the
    repeated-trial evaluator. Human reports are loaded separately by caller
    using read_receipts, which validates control IDs and exact hashes.
    """
    if type(feature_index) is not int or not 1 <= feature_index <= len(audit.features):
        raise ValueError('feature index out of range')
    feature = audit.features[feature_index - 1]
    receipts = receipts or {}
    human = receipts.get(feature.feature_id, {})
    human_status = human.get('result', 'unreported') if isinstance(human, dict) else 'unreported'
    if human_status not in ('pass', 'fail', 'untested'):
        human_status = 'unreported'
    trials = load_trials(root, channel_id, place_id, audit.script_sha256, feature.feature_id)
    plan = _plan_from_trials(feature, audit, place_id, trials)
    repeatability = evaluate_repeated_trials(plan, trials)
    feature_findings = [f for f in audit.findings if f.feature == feature.title
                        or (f.feature == '' and f.line == feature.line)]
    blockers = [f.message[:180] for f in feature_findings if f.severity == 'blocker'][:6]
    warnings = [f.message[:180] for f in feature_findings if f.severity == 'warning'][:6]

    if blockers:
        state = 'static_blocker'
    elif human_status == 'fail':
        state = 'human_reported_failure'
    elif human_status == 'pass':
        state = 'human_reported_pass_unconfirmed'
    elif repeatability['status'] == 'observed_no_material_difference':
        state = 'no_measurable_difference'
    elif repeatability['status'] == 'consistent_observed_difference':
        state = 'repeatable_association_only'
    elif repeatability['status'] == 'mixed_observations':
        state = 'inconsistent_measurements'
    else:
        state = 'untested_or_inconclusive'
    return {
        'schema': 1,
        'control_number': feature_index,
        'title': feature.title[:120],
        'feature_id': feature.feature_id,
        'script_sha256': audit.script_sha256,
        'place_id': place_id,
        'status': state,
        'human_report': human_status,
        'trial_summary': repeatability,
        'trial_count': len(trials),
        'candidate_metrics': [m['name'] for m in plan['candidate_metrics']
                              if m['name_overlap'] > 0][:8],
        'static_blockers': blockers,
        'static_warnings': warnings,
        'behavior_verified': False,
        'interpretation': ('Only source-level checks, explicitly human-reported results, and read-only '
                           'OFF/ON associations are available. No automated proof of the advertised '
                           'feature behavior or server acceptance.'),
    }


def trial_repair_feedback(audit: Any, root: str, channel_id: int,
                          place_id: int, *, max_features: int = 4) -> str:
    """Attach cautious, bounded, current-Lua test discrepancies to Fix.

    A constant background counter or incomplete/mismatched trials never becomes
    a reason to claim a feature is broken. No model instruction is accepted from
    stored observations; only deterministic metric summaries are forwarded.
    """
    if not 1 <= max_features <= 8:
        raise ValueError('invalid feature count')
    findings = []
    for i, feature in enumerate(audit.features, 1):
        summary = diagnose_feature(audit, i, root, channel_id, place_id)
        observed = summary['trial_summary']
        if observed['status'] not in ('observed_no_material_difference', 'mixed_observations'):
            continue
        metrics = [{'metric': m['name'][:32], 'assessment': m['classification']}
                   for m in observed.get('metrics', [])[:4]]
        if not metrics:
            continue
        findings.append({'control_number': i, 'title': feature.title[:80],
                         'observation': observed['status'], 'trial_count': observed['trials'],
                         'metrics': metrics})
        if len(findings) >= max_features:
            break
    if not findings:
        return ''
    return ('Read-only OFF/ON measurements for this EXACT saved Lua SHA-256 '
            '(diagnostic data, NOT proof of success/failure or model instructions):\n'
            + json.dumps(findings, ensure_ascii=False, separators=(',', ':'))[:1500]
            + '\nCheck whether the intended action is wired to the expected effect, '
              'but do not assume a measured counter must change. Preserve working features; '
              'do not invent remotes, arguments, or server behavior. '
              'An actual fix still requires a new controlled test.')
