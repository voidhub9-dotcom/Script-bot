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


TRUNC_HINT = (
    "Your previous reply was cut off by the output limit before the code fence "
    "closed. Reply again with the COMPLETE file in one ```lua block and keep it "
    "compact: under about 900 lines, no long comment banners, no repeated helper "
    "blocks. Include the Snowy library load, the window, a UI Settings tab, every "
    "feature requested, and the SnowyStudiosUnload hook."
)

sub(
    '''                script = extract_lua(raw)
                if not script:
                    log.append(f"attempt {attempt}: model returned no Lua code")
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": "Return the complete Luau file in one ```lua code block. No partial snippets or prose-only answer."},
                    ]
                    continue
                issues = _script_issues(script)
                if issues:
                    log.extend(f"attempt {attempt}: {issue}" for issue in issues)
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": "The file is incomplete: " + "; ".join(issues)
                         + ". Return the full corrected Snowy Luau file in one ```lua block."},
                    ]
                    continue''',
    '''                script, truncated = extract_lua_info(raw)
                if truncated:
                    log.append(f"attempt {attempt}: reply hit the output limit")
                    await _emit(
                        "\\u2702\\ufe0f Attempt %d/%d was cut off by the output limit \\u2014 retrying compact"
                        % (attempt, max_attempts)
                    )
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": ''' + repr(TRUNC_HINT) + '''},
                    ]
                    continue
                if not script:
                    log.append(f"attempt {attempt}: model returned no Lua code")
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": "Return the complete Luau file in one ```lua code block. No partial snippets or prose-only answer."},
                    ]
                    continue
                issues = _script_issues(script)
                if issues:
                    log.extend(f"attempt {attempt}: {issue}" for issue in issues)
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": "The file is incomplete: " + "; ".join(issues)
                         + ". Return the full corrected Snowy Luau file in one ```lua block."},
                    ]
                    continue''',
    "truncate/generate",
)

sub(
    '''                script = extract_lua(raw)
                if not script:
                    log.append(f"attempt {attempt}: model returned no Lua code")
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": "Return the full revised Luau file in one ```lua code block. Include all existing working behavior."},
                    ]
                    continue''',
    '''                script, truncated = extract_lua_info(raw)
                if truncated:
                    log.append(f"attempt {attempt}: reply hit the output limit")
                    await _emit(
                        "\\u2702\\ufe0f Attempt %d/%d was cut off by the output limit \\u2014 retrying compact"
                        % (attempt, max_attempts)
                    )
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": ''' + repr(TRUNC_HINT) + '''},
                    ]
                    continue
                if not script:
                    log.append(f"attempt {attempt}: model returned no Lua code")
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": "Return the full revised Luau file in one ```lua code block. Include all existing working behavior."},
                    ]
                    continue''',
    "truncate/revise",
)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("pipeline truncation wired")
