"""Hash-bound coverage reporting; never equates metadata with feature behavior."""
import hashlib
from pathlib import Path

import pytest

from feature_audit import audit_script
from feature_contracts import build_contracts, summarize_contracts
from config import Config
from pipeline import Pipeline
from roblox import GameRef


def test_real_v9_fixture_and_counts():
    src = (Path(__file__).parent / 'fixtures' / 'place-85834455114754_v9.lua').read_text()
    audit = audit_script(src)
    assert audit.control_count > 30
    contracts = build_contracts(src, audit, None, [])
    summary = summarize_contracts(contracts, script_sha256=audit.script_sha256)
    assert summary['feature_count'] == audit.control_count
    assert summary['controls_without_linked_evidence'] == audit.control_count
    assert summary['behavior_verified_count'] == 0
    assert summary['gameplay_verified'] is False
    assert summary['script_sha256'] == hashlib.sha256(src.encode()).hexdigest()


def test_partial_scan_does_not_imply_missing_game_objects():
    sha = 'a' * 64
    contracts = [
        {'evidence_level': 'call-observed'},
        {'evidence_level': 'object-seen'},
        {'evidence_level': 'unverified'},
    ]
    s = summarize_contracts(contracts, script_sha256=sha, scan_complete=False)
    assert (s['controls_with_observed_call_shapes'], s['controls_with_objects_only'],
            s['controls_without_linked_evidence']) == (1, 1, 1)
    assert s['scan_complete'] is False
    assert s['gameplay_verified'] is False
    assert 'not proof' in s['verification_meaning']
    with pytest.raises(ValueError):
        summarize_contracts([], script_sha256='bad')


def test_pipeline_audit_summary_includes_hash_locked_coverage(tmp_path):
    class NoLLM: last_provider = 'none'
    source = '''local win = nil
local function unload() end
local sec = nil
sec:Button({Text="Test",Callback=function() print("ok") end})'''
    pipe = Pipeline(Config(data_dir=str(tmp_path)), NoLLM())
    report = pipe._audit_summary(source, GameRef(123), False, [])
    cov = report['evidence_coverage']
    assert cov['script_sha256'] == report['script_sha256']
    assert cov['feature_count'] == report['control_count']
    assert cov['behavior_verified_count'] == 0
    assert cov['gameplay_verified'] is False
