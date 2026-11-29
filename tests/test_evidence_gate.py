import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evidence_gate import explicit_evidence_failures


def test_real_admissions():
    content = '''Limitations:
Evidence for MogCheck remote was not observed in the provided context; the MogCheck remote call is included as a placeholder based on the user's description.
The MogStart and MogStop remotes are assigned based on naming convention.
No evidence was found for specific Mog egg types or mog requirements, so the implementation cannot distinguish between insta mog and extra mog eggs.'''
    failures = explicit_evidence_failures(content)
    assert len(failures) >= 3, failures


def test_not_generic_caution():
    assert not explicit_evidence_failures('All called remotes were observed, but runtime behavior has not been demonstrated.')
    assert not explicit_evidence_failures('No placeholder remotes should be invented.')


def test_undocumented_name_not_automatically_a_failure():
    assert not explicit_evidence_failures('This script uses MogStart and MogStop as observed in the live client.')
