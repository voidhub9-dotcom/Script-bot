import sys

PPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
psrc = open(PPATH, encoding="utf-8").read()

START = "                script, truncated = extract_lua_info(raw)\n"
NEW = '''                script, truncated = extract_lua_info(raw)
                rounds = 0
                while truncated and rounds < 10:
                    rounds += 1
                    await _emit(
                        "Output limit hit; requesting continuation %d (have %d lines)"
                        % (rounds, script.count(chr(10)) + 1)
                    )
                    tail = script[-1200:]
                    more = await self.llm.chat(
                        history
                        + [
                            {"role": "assistant", "content": script},
                            {
                                "role": "user",
                                "content": (
                                    "Your previous reply was cut off. Continue the SAME Lua file "
                                    "exactly where it stopped. Do not repeat earlier lines, do not "
                                    "open a new code fence, do not add commentary. Resume after this "
                                    "exact tail:\\n" + tail
                                ),
                            },
                        ],
                        model=model or None,
                        max_tokens=16000,
                        on_token=_fire_stream,
                    )
                    addition, still_open = extract_lua_info(more)
                    if not addition:
                        addition = more.strip().strip("`").strip()
                    if not addition:
                        break
                    script = (script.rstrip() + "\\n" + addition.lstrip()).strip()
                    raw = raw + "\\n" + more
                    closed = (not still_open) or ("SnowyStudiosUnload" in script)
                    truncated = not closed
                    if closed:
                        break
                if truncated:
                    log.append(f"attempt {attempt}: reply never completed")
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": "The file is still incomplete. Return the full corrected Snowy Luau file in one ```lua block."},
                    ]
                    continue
'''

count = psrc.count(START)
if count != 2:
    print(f"ABORT: found {count} starts")
    sys.exit(1)

out = []
idx = 0
while True:
    pos = psrc.find(START, idx)
    if pos == -1:
        out.append(psrc[idx:])
        break
    out.append(psrc[idx:pos])
    # find the end of the old truncated-block: the line starting with "                if not script:"
    end_marker = "                if not script:"
    end = psrc.find(end_marker, pos)
    if end == -1:
        print("ABORT: no end marker")
        sys.exit(1)
    out.append(NEW)
    idx = end

psrc = "".join(out)
open(PPATH, "w", encoding="utf-8", newline="").write(psrc)
print("continuation wired into both loops")
