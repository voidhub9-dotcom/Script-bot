import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()


def sub(old, new, label, count=1):
    global src
    got = src.count(old)
    if got != count:
        print(f"ABORT {label}: found {got}x")
        sys.exit(1)
    src = src.replace(old, new, 1)
    print("ok", label)


GUARD = """                # A broken/unclear executor baseline is an infrastructure failure,
                # not something a new AI-written script can repair.
                if any("cannot establish clean Snowy readiness baseline" in line for line in detail):
                    await _emit(
                        "Snowy baseline blocked: check the executor/bridge; "
                        "stopping instead of spending more model calls"
                    )
                    break
"""

# 1. stop retrying when the baseline itself is broken (generate + revise + reverify)
old_retry = """                history = _runtime_retry_history(history, script, self._fix_prompt(detail))"""
new_retry = (
    GUARD
    + """                history = _runtime_retry_history(history, script, self._fix_prompt(detail))"""
)
if src.count(old_retry) >= 1:
    src = src.replace(old_retry, new_retry)
    print("ok guard x", src.count("Snowy baseline blocked"))

# 2. distinguish a stale hook from an unreadable probe
sub(
    '''                old_state = await self._snowy_state(mcp)
                if old_state is not False:
                    return False, ["cannot establish clean Snowy readiness baseline"]''',
    '''                old_state = await self._snowy_state(mcp)
                if old_state is True:
                    return False, [
                        "cannot establish clean Snowy readiness baseline: the previous unload hook "
                        "is still live after cleanup; reconnect the executor or unload the old script"
                    ]
                if old_state is None:
                    return False, [
                        "cannot establish clean Snowy readiness baseline: the Snowy probe returned an "
                        "unrecognized result; inspect the bridge get-data-by-code output"
                    ]''',
    "baseline/diagnose",
)

# 3. tagged probe so wrapped MCP results are readable
sub(
    '''        code = ('local ok,result=pcall(function() '
                'return type(getgenv().SnowyStudiosUnload) end) '
                'if not ok then return "probe-failed" end return result')''',
    '''        code = (
            'local ok,result=pcall(function() '
            'return type(getgenv().SnowyStudiosUnload) end) '
            'if not ok then return "SB_SNOWY_STATE:probe-failed" end '
            'return "SB_SNOWY_STATE:"..tostring(result)'
        )''',
    "baseline/probe",
)

sub(
    '''        normalized = result.strip().strip('"\\'').lower()
        if normalized == "function":
            return True
        if normalized in ("nil", "false", "probe-failed"):
            return False
        return None''',
    '''        match = re.search(
            r"SB_SNOWY_STATE:(function|nil|false|probe-failed)\\b", result, re.I
        )
        if match:
            state = match.group(1).lower()
        else:
            # Compatibility with bridges that return the raw Lua value.
            state = result.strip().strip('"\\'').lower()
        if state == "function":
            return True
        if state in ("nil", "false"):
            return False
        return None''',
    "baseline/parse",
)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("baseline fix applied")
