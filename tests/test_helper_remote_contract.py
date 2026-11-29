from feature_contracts import remote_contract_issues

BASE = '''local rs = game:GetService("ReplicatedStorage")
local Remotes = {}
Remotes.Bid = rs:FindFirstChild("Bid")
'''
SNAP = {'placeId':123,'jobId':'abc','records':[{'path':'ReplicatedStorage.Bid','name':'Bid','class':'RemoteEvent'}]}
OBS = [{'placeId':123,'jobId':'abc','path':'ReplicatedStorage.Bid','class':'RemoteEvent','method':'FireServer','argumentTypes':['number']}]

def test_observed_helper_literal_accepted():
    assert remote_contract_issues(BASE+'safeFire(Remotes.Bid, 12)',OBS,SNAP)==[]

def test_guessed_helper_remote_rejected():
    assert remote_contract_issues(BASE+'safeFire(Remotes.MogCheck, 12)',OBS,SNAP)

def test_helper_must_match_observed_argument_type():
    assert remote_contract_issues(BASE+'safeFire(Remotes.Bid, "guess")',OBS,SNAP)

def test_helper_rejects_dynamic_value_without_observation():
    assert remote_contract_issues(BASE+'safeFire(Remotes.Bid, amount)',OBS,SNAP)

def test_helper_rejects_wrong_remote_class():
    other=dict(SNAP,records=[{'path':'ReplicatedStorage.Bid','name':'Bid','class':'Folder'}])
    assert remote_contract_issues(BASE+'safeFire(Remotes.Bid, 12)',OBS,other)

def test_helper_rejects_no_passive_call_evidence():
    assert remote_contract_issues(BASE+'safeFire(Remotes.Bid, 12)',[],SNAP)

def test_function_helper_method_mismatch_rejected():
    assert remote_contract_issues(BASE+'safeInvoke(Remotes.Bid, 12)',OBS,SNAP)
