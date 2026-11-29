"""Non-invasive bounds on expensive, non-converging generation attempts.

This never marks a candidate as valid, alters Lua or relaxes live verification.
"""
from __future__ import annotations

import re


def _fingerprint(message: str) -> str:
    text = re.sub(r"\bl\d+\b", "L#", message.lower())
    text = re.sub(r"\b(?:attempt|line)\s+\d+\b", "location", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:260]


class RepairProgress:
    """Track structural error convergence, stopping cycles that never improve.

    An improved candidate (fewer defects) resets the stall counter, while an
    identical or worse candidate moves toward a bounded stop. Provider/network
    errors are deliberately excluded: they have separate cooldown semantics.
    """

    def __init__(self, stall_limit: int = 3):
        self.stall_limit = stall_limit
        self.best_count: int | None = None
        self.stalls = 0
        self.seen: set[tuple[str, ...]] = set()

    def observe(self, issues: list[str]) -> bool:
        if not issues:
            self.best_count = 0
            self.stalls = 0
            return True
        current = tuple(sorted(_fingerprint(issue) for issue in issues))
        n = len(current)
        improved = self.best_count is None or n < self.best_count
        if improved:
            self.best_count = n
            self.stalls = 0
        else:
            self.stalls += 1
            if current in self.seen:
                self.stalls += 1
        self.seen.add(current)
        return self.stalls < self.stall_limit


# A reference for the generator, not runtime replacement code. It intentionally
# does not include game-changing functionality or unsupported Snowy APIs.
SNOWY_SCAFFOLD = r'''
local libraryUrl = "https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"
local oldUnload = getgenv().SnowyStudiosUnload
if type(oldUnload) == "function" then pcall(oldUnload) end
local lib
local ok, result = pcall(function() return loadstring(game:HttpGet(libraryUrl))() end)
if ok and type(result) == "table" and type(result.Window) == "function" then lib = result end
if not lib then warn("Snowy failed to load"); return end
local win -- MUST be declared before unload() to capture this local
local connections = {}
local running = {}
local function unload()
  for name in pairs(running) do running[name] = nil end
  for _, c in ipairs(connections) do if c and c.Connected then c:Disconnect() end end
  if win and win.Destroy then pcall(function() win:Destroy() end) end
  getgenv().SnowyStudiosUnload = nil
end
getgenv().SnowyStudiosUnload = unload
win = lib:Window({Subtitle = "Game", Keybind = Enum.KeyCode.RightControl,
  Width = 720, Height = 600, MinHeight = 340, MaxHeight = 700})
local settings = win:Tab({Name = "UI Settings", Icon = "settings"})
local section = settings:Section({Title = "Settings", Column = 1})
section:Button({Text = "Unload Script", ButtonText = "Unload", Callback = function() unload() end})
print("SnowyStudios loaded for PLACEID")
'''.strip()
