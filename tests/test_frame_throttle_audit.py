"""The frame-callback throttle check must grade the whole callback.

The old extraction stopped at the first ``end)``, which in real output was the
inner ``pcall(function() ... end)``. Throttle code after that point was invisible
(false positive) and a remote call after it would have been invisible too
(false negative).
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import feature_audit as fa  # noqa: E402

HEAD = '''local ReplicatedStorage = game:GetService("ReplicatedStorage")
local remote = ReplicatedStorage:FindFirstChild("Remotes")
remote = remote and remote:FindFirstChild("TakeDust_Take")
local s = win:Tab({Name = "Utilities"}):Section({Title = "Sweeping"})
'''

# Throttle stored before a nested pcall closure, remote call inside it.
THROTTLE_BEFORE = HEAD + '''s:Toggle({Text = "Auto Sweep", Callback = function(state)
  if state then
    local last = 0
    connection = game:GetService("RunService").Heartbeat:Connect(function()
      local now = os.clock()
      if now - last < 1 then return end
      last = now
      pcall(function() remote:FireServer() end)
    end)
  end
end})
'''

# Same shape, but the elapsed-time check comes after the nested closure.
THROTTLE_AFTER = HEAD + '''s:Toggle({Text = "Auto Sweep", Callback = function(state)
  if state then
    connection = game:GetService("RunService").Heartbeat:Connect(function()
      pcall(function() remote:FireServer() end)
      local now = os.clock()
      if now - last < 1 then return end
      last = now
    end)
  end
end})
'''

# The real failure: only task.wait, which starts a new coroutine every frame.
WAIT_ONLY = HEAD + '''s:Toggle({Text = "Auto Sweep", Callback = function(state)
  if state then
    connection = game:GetService("RunService").Heartbeat:Connect(function()
      pcall(function() remote:FireServer() end)
      task.wait(1)
    end)
  end
end})
'''


def codes(script: str) -> set[str]:
    return {f.code for f in fa.audit_script(script).findings}


def body_of(script: str) -> str:
    match = fa.re.search(r"Heartbeat\s*:\s*Connect\s*\(\s*function\s*\(", script)
    assert match, "fixture has no frame connection"
    return fa._lua_block_body(script, match.end())


def test_body_spans_nested_closure():
    body = body_of(WAIT_ONLY)
    # Everything inside the callback, stopping before its own closing `end`.
    assert "FireServer" in body, body
    assert "task.wait(1)" in body, body
    assert body.count("end)") == 1, body  # only the inner pcall closure


def test_throttle_before_nested_call_is_accepted():
    assert "UNTHROTTLED_FRAME_REMOTE" not in codes(THROTTLE_BEFORE)


def test_throttle_after_nested_call_is_seen():
    assert "UNTHROTTLED_FRAME_REMOTE" not in codes(THROTTLE_AFTER)


def test_task_wait_alone_is_not_a_throttle():
    assert "UNTHROTTLED_FRAME_REMOTE" in codes(WAIT_ONLY)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
