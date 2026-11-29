"""Evidence classification for feature tests; not a synthetic success detector.

A loaded GUI and client-observed metric differences are not gameplay proof.
The gate binds startup to the exact script version and unchanged Roblox job,
and keeps human outcomes distinct from server-backed behavior confirmation.
"""
from __future__ import annotations
import hashlib
from typing import Any


def script_sha256(script: str) -> str:
    return hashlib.sha256(script.encode('utf-8')).hexdigest()


def evaluate_startup(*, script: str, start: dict | None,
                     end: dict | None, startup_passed: bool, operation: dict | None = None) -> dict:
    from session_supervisor import same_session
    continuity = same_session(start, end)
    consistent_operation = bool(operation and operation.get('sha256') == script_sha256(script)
                                and operation.get('outcome') == 'startup_verified')
    verified = bool(startup_passed and continuity and consistent_operation)
    return {'script_sha256':script_sha256(script),
            'status':'startup_verified' if verified else 'unverified',
            'startup_verified':verified, 'behavior_verified':False,
            'session_continuity':continuity,
            'reason':('UI/startup observation only; no gameplay behavior established'
                      if verified else 'startup was not confirmed in one unchanged Roblox session')}


def evaluate_feature(diagnosis: dict[str,Any], startup: dict | None = None) -> dict:
    """Fail-closed behavior report from existing human and read-only diagnostics.

    New trusted server instrumentation can be plugged in later; the existing
    client metrics are NOT authenticated server acceptance.
    """
    status = str(diagnosis.get('status','untested_or_inconclusive'))
    if status == 'static_blocker' or status == 'human_reported_failure':
        level = 'failed_or_blocked'
    elif status == 'human_reported_pass_unconfirmed':
        level = 'user_reported_pass'
    elif startup and startup.get('startup_verified'):
        level = 'startup_verified_only'
    else:
        level = 'unverified'
    return {'feature_id': diagnosis.get('feature_id',''),
            'script_sha256':diagnosis.get('script_sha256',''),
            'level':level, 'behavior_verified':False,
            'trial_association':diagnosis.get('trial_summary',{}).get('status','inconclusive'),
            'notes':'Client measurements and human reports are not server-authenticated behavior proof.'}
