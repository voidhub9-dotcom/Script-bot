import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline import (
    _execution_wrapper,
    _lua_error_context,
    _preflight_issues,
    _vararg_misuse,
)

GOOD = '''--// Snowy - Example
local url = "https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"
local Library = loadstring(game:HttpGet(url))()
local window = Library:Window({ Title = "Snowy Studios", Subtitle = "Example" })
window:Tab({ Name = "UI Settings" })
getgenv().SnowyStudiosUnload = function() window:Destroy() end
print("Example loaded")
'''


class PreflightTests(unittest.TestCase):
    def test_good_script_passes(self):
        self.assertEqual(_preflight_issues(GOOD), [])

    def test_vararg_closure_is_compile_error(self):
        bad = GOOD + "\nlocal function fire(remote, ...)\n" \
            "\tlocal ok = pcall(function()\n\t\tremote:FireServer(...)\n\tend)\n\treturn ok\nend\n"
        issues = _preflight_issues(bad)
        self.assertTrue(any("varargs" in i for i in issues), issues)

    def test_vararg_forwarding_fix_passes(self):
        fixed = GOOD + "\nlocal function fire(remote, ...)\n" \
            "\tlocal args = {...}\n" \
            "\tlocal ok = pcall(function()\n\t\tremote:FireServer(table.unpack(args))\n\tend)\n" \
            "\treturn ok\nend\n"
        self.assertEqual(_preflight_issues(fixed), [])

    def test_single_line_vararg_closure_flagged(self):
        bad = "local ok = pcall(function() remote:FireServer(...) end)\n" + GOOD
        self.assertTrue(any("varargs" in i for i in _preflight_issues(bad)))

    def test_dots_inside_string_literal_not_flagged(self):
        code = 'local t = {"Loading inventory..."}\nprint("done")\n'
        self.assertEqual(_vararg_misuse(code), [])

    def test_isloaded_wait_flagged(self):
        bad = GOOD.replace("print(", "if not game:IsLoaded() then game.Loaded:Wait() end\nprint(", 1)
        bad = bad.replace("game.Loaded:Wait()", "game:IsLoaded():Wait()", 1)
        self.assertTrue(any("IsLoaded" in i for i in _preflight_issues(bad)))

    def test_httpservice_getasync_flagged(self):
        bad = GOOD + '\nlocal r = game:GetService("HttpService"):GetAsync(url)\n'
        self.assertTrue(any("HttpService" in i for i in _preflight_issues(bad)))

    def test_library_var_used_as_window_flagged(self):
        bad = GOOD.replace("window:Tab(", "Library:Tab(", 1)
        self.assertTrue(any("library table" in i for i in _preflight_issues(bad)))

    def test_capitalized_notify_type_flagged(self):
        bad = GOOD + '\nwindow:Notify({ Type = "Info", Title = "t", Text = "x" })\n'
        self.assertTrue(any("lowercase" in i for i in _preflight_issues(bad)))

    def test_lowercase_notify_type_passes(self):
        ok = GOOD + '\nwindow:Notify({ Type = "success", Title = "t", Text = "x" })\n'
        self.assertEqual(_preflight_issues(ok), [])


class WrapperTests(unittest.TestCase):
    def test_wrapper_embeds_source_and_tag(self):
        wrapped = _execution_wrapper("print('hi')\n", "SB_CANDIDATE_a1")
        self.assertIn('loadstring("print(\'hi\')\\n", "SB_CANDIDATE_a1")', wrapped)
        self.assertIn('error("syntax error in generated script: "', wrapped)
        self.assertTrue(wrapped.endswith("__f()"))

    def test_wrapper_escapes_quotes_and_backslashes(self):
        wrapped = _execution_wrapper('local s = "a\\"b\\\\c"', "T")
        self.assertIn('local s = \\"a\\\\\\"b\\\\\\\\c\\"', wrapped)

    def test_oversized_script_executed_raw(self):
        big = "-- " + "x" * 200_000
        self.assertEqual(_execution_wrapper(big, "T"), big)


class ErrorContextTests(unittest.TestCase):
    SCRIPT = "line1\nline2\nline3\nline4\nline5\n"

    def test_candidate_chunk_error_quotes_source(self):
        detail = ["console: [MessageError t=1.0] sVbqH-SB_CANDIDATE_a2:3: attempt to call a nil value"]
        ctx = _lua_error_context(self.SCRIPT, detail)
        self.assertIn("Lua failure at line 3", ctx)
        self.assertIn("3: line3", ctx)
        self.assertNotIn("library", ctx)

    def test_foreign_chunk_error_gets_note_not_source(self):
        detail = ["console: [MessageError t=1.0] sVbqHqJamOWZtsTqGHAcohqUP:451: attempt to call a nil value"]
        ctx = _lua_error_context(self.SCRIPT, detail)
        self.assertIn("Snowy UI library or the bridge", ctx)
        self.assertNotIn("Lua failure at line", ctx)

    def test_compile_error_uses_candidate_line_only(self):
        detail = ["console: [MessageError t=1.0] sVbqH-wrap:3: syntax error in generated script: "
                  "sVbqH-SB_CANDIDATE_a3:2: Cannot use '...' outside of a vararg function"]
        ctx = _lua_error_context(self.SCRIPT, detail)
        self.assertIn("Lua failure at line 2", ctx)
        self.assertNotIn("Snowy UI library or the bridge", ctx)


if __name__ == "__main__":
    unittest.main()
