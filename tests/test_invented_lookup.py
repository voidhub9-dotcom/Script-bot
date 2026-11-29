"""Only request-derived, unobserved instance lookups are reported."""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from request_fulfillment import invented_lookup_issues  # noqa: E402

SNAPSHOT = {
    "records": [
        {"path": "ReplicatedStorage.Remotes.TakeDust_Take", "class": "RemoteEvent"},
        {"path": "ReplicatedStorage.Conveyor.Items", "class": "RemoteEvent"},
        {"path": "ReplicatedStorage.Remotes", "class": "Folder"},
    ]
}

FABRICATED = '''
local pg = player:FindFirstChild("PlayerGui")
local gui = pg and pg:FindFirstChild("AutoSweep")
if not gui then return end
local money = player:FindFirstChild("leaderstats") and player.leaderstats:FindFirstChild("Money")
'''

EVIDENCED = '''
local Remotes = game:GetService("ReplicatedStorage"):FindFirstChild("Remotes")
local take = Remotes and Remotes:FindFirstChild("TakeDust_Take")
local items = game:GetService("ReplicatedStorage"):FindFirstChild("Conveyor"):FindFirstChild("Items")
'''


def test_fabricated_gui_named_after_request_is_flagged():
    found = invented_lookup_issues(FABRICATED, "Auto Sweep", SNAPSHOT)
    assert len(found) == 1, found
    assert "AutoSweep" in found[0]


def test_unrelated_engine_lookups_are_not_flagged():
    found = invented_lookup_issues(FABRICATED, "Auto Sweep", SNAPSHOT)
    text = " ".join(found)
    assert "leaderstats" not in text and "Money" not in text, found


def test_observed_paths_are_not_flagged():
    assert invented_lookup_issues(EVIDENCED, "Auto Sweep", SNAPSHOT) == []


def test_no_snapshot_means_no_claim():
    assert invented_lookup_issues(FABRICATED, "Auto Sweep", None) == []
    assert invented_lookup_issues(FABRICATED, "Auto Sweep", {"records": []}) == []


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)


def test_repair_guidance_uses_observed_paths_not_guesses():
    from request_fulfillment import evidence_repair_guidance
    issues = ['evidence: script looks up "canister", absent from current-session scan']
    guidance = evidence_repair_guidance(SNAPSHOT, issues)
    assert 'ReplicatedStorage.Remotes.TakeDust_Take (RemoteEvent)' in guidance
    assert 'canister' in guidance
    assert 'existence alone DOES NOT prove' in guidance
    assert 'fake gameplay toggle' in guidance


def test_repair_guidance_bounds_paths_and_handles_no_inventory():
    from request_fulfillment import evidence_repair_guidance
    snapshot = {'records': [{'path': 'Workspace.%s' % i, 'class': 'Model'} for i in range(90)]}
    guidance = evidence_repair_guidance(snapshot, [], limit=3)
    assert 'Workspace.0' in guidance and 'Workspace.2' in guidance
    assert 'Workspace.3' not in guidance
    assert 'do not invent any' in evidence_repair_guidance(None, [])
