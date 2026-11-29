import re
import sys

PPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
DPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"

src = open(PPATH, encoding="utf-8").read()

# 1. user-visible stage lines: drop attempt counters
REPL = [
    ('stream_phase[0] = f"generating (attempt {attempt}/{max_attempts})"',
     'stream_phase[0] = "generating"'),
    ('stream_phase[0] = f"revising (attempt {attempt}/{max_attempts})"',
     'stream_phase[0] = "revising"'),
    ('await _emit(f"✨ Generating the script… (attempt {attempt}/{max_attempts})")',
     'await _emit("Generating the script…")'),
    ('await _emit(f"🧪 Live-verifying in game… (attempt {attempt}/{max_attempts})")',
     'await _emit("Live-verifying in game…")'),
    ('await _emit(f"Attempt {attempt}/{max_attempts} failed: {reason[:180]}")',
     'await _emit(f"Retrying: {reason[:180]}")'),
    ('await _emit(f"Attempt {attempt}/{max_attempts}: script too large; regenerating")',
     'await _emit("Script too large; regenerating")'),
    ('await _emit(f"Attempt {attempt}/{max_attempts}: incomplete Lua output; retrying")',
     'await _emit("Incomplete output; retrying")'),
    ('await _emit(f"Attempt {attempt}/{max_attempts}: no usable Lua; regenerating")',
     'await _emit("No usable script; regenerating")'),
    ('await _emit(f"Attempt {attempt}/{max_attempts}: structural check failed: {issues[0][:120]}")',
     'await _emit(f"Script check failed: {issues[0][:120]}")'),
    ('''                    "❌ Attempt %d/%d failed: %s — retrying"
                    % (attempt, max_attempts, (detail[-1] if detail else "unknown")[:200])''',
     '''                    "Live check failed: %s. Retrying"
                    % ((detail[-1] if detail else "unknown")[:200],)'''),
]

for old, new in REPL:
    if old in src:
        src = src.replace(old, new)
    else:
        print("note: not found ->", old[:70])

# 2. internal log lines: drop the "attempt N:" prefix so failure views read clean
src = re.sub(r'log\.append\(f"attempt \{attempt\}: ([^"]*)"\)', r'log.append(f"\1")', src)
src = re.sub(r'log\.extend\(f"attempt \{attempt\}: \{issue\}" for issue in issues\)',
             'log.extend(issues)', src)
src = re.sub(r'log\.extend\(\[f"attempt \{attempt\}: \{line\}" for line in detail\]\)',
             'log.extend(detail)', src)

open(PPATH, "w", encoding="utf-8", newline="").write(src)
print("pipeline cleaned")

# 3. Discord: no attempt count in the result card
d = open(DPATH, encoding="utf-8").read()
for old, new in [
    ('f"**Run:** {kind} · attempt(s): {result.attempts}",', 'f"**Run:** {kind}",'),
    ('f"**Run:** {kind} · attempt(s): {result.attempts}"', 'f"**Run:** {kind}"'),
]:
    if old in d:
        d = d.replace(old, new)
        print("discord: result line cleaned")
        break
else:
    print("note: result run line not found")

open(DPATH, "w", encoding="utf-8", newline="").write(d)
