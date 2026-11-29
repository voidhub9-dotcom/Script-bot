"""Conservative, read-only feature audit for generated Snowy Luau.

Static evidence is *never* described as proof of in-game behavior. The audit
looks for concrete anti-patterns and produces a per-control review inventory.
It does not click game controls, fire remotes, or mutate player state.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from collections import Counter
from typing import Any

_CONTROL = re.compile(r":\s*(Toggle|Button|Slider|Dropdown|Input|Keybind|Label)\s*\(\s*\{", re.I)
_TITLE = re.compile(r"\b(?:Text|Name)\s*=\s*([\"'])(.*?)\1", re.S)
_CALLBACK = re.compile(r"\b(?:Callback|OnChanged)\s*=\s*function\s*\(", re.S)
_CALLBACK_REFERENCE = re.compile(r"\b(?:Callback|OnChanged)\s*=\s*([A-Za-z_]\w*)\b")

_ACTION_TYPES = {"Toggle", "Button", "Input", "Keybind", "Slider", "Dropdown"}
_FLAG = re.compile(r"\bFlag\s*=\s*([\"'])(.*?)\1", re.S)
_PLACEHOLDER = re.compile(r"\b(?:TODO|FIXME|not implemented|would need|stub|fake data)\b", re.I)


def _lexical_masks(src: str) -> tuple[str, str]:
    """Return (comment-masked code retaining strings, noncode-masked code).

    Preserve newlines and byte positions for line numbers. Handles single/double
    quoted strings and Lua long strings/comments, without interpreting escaped
    quotes or treating text inside strings as active Luau.
    """
    comments = list(src)
    code = list(src)
    i = 0
    n = len(src)

    def blank(arr: list[str], start: int, end: int) -> None:
        for k in range(start, end):
            if src[k] != '\n':
                arr[k] = ' '

    def long_open(at: int) -> tuple[int, str] | None:
        m = re.match(r"\[(=*)\[", src[at:])
        return (len(m.group(0)), "]" + m.group(1) + "]") if m else None

    while i < n:
        if src.startswith('--', i):
            start = i
            p = long_open(i + 2)
            if p:
                close = src.find(p[1], i + 2 + p[0])
                end = n if close < 0 else close + len(p[1])
            else:
                close = src.find('\n', i)
                end = n if close < 0 else close
            blank(comments, start, end)
            blank(code, start, end)
            i = end
            continue
        if src[i] in ('"', "'"):
            quote = src[i]
            start = i
            i += 1
            while i < n:
                if src[i] == '\\':
                    i += 2
                elif src[i] == quote:
                    i += 1
                    break
                else:
                    i += 1
            blank(code, start, min(i, n))
            continue
        p = long_open(i) if src[i] == '[' else None
        if p:
            close = src.find(p[1], i + p[0])
            end = n if close < 0 else close + len(p[1])
            blank(code, i, end)
            i = end
            continue
        i += 1
    return ''.join(comments), ''.join(code)


def _matching_brace(src: str, masked: str, opening: int) -> int:
    depth = 0
    for i in range(opening, len(masked)):
        if masked[i] == '{':
            depth += 1
        elif masked[i] == '}':
            depth -= 1
            if depth == 0:
                return i
    return -1


_LUA_BLOCK_TOKEN = re.compile(
    r"--\[\[.*?\]\]|--[^\n]*"
    r"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|\[\[.*?\]\]"
    r"|\b(?:function|if|for|while|do|repeat|end|until)\b",
    re.S,
)


def _lua_block_body(src: str, start: int) -> str:
    """Body of the Lua function whose ``function`` keyword ended at ``start``.

    Matching the first ``end)`` stops at a nested closure such as
    ``pcall(function() ... end)``, which truncates the block being inspected.
    """
    depth = 1
    pending_do = False
    for token in _LUA_BLOCK_TOKEN.finditer(src, start):
        word = token.group(0)
        if word in ("for", "while"):
            depth += 1
            pending_do = True
            continue
        if word == "do":
            if pending_do:
                pending_do = False
            else:
                depth += 1
            continue
        pending_do = False
        if word in ("function", "if", "repeat"):
            depth += 1
        elif word in ("end", "until"):
            depth -= 1
            if depth == 0:
                return src[start:token.start()]
    return src[start:]


@dataclass
class Finding:
    code: str
    severity: str
    line: int
    message: str
    feature: str = ""


@dataclass
class Feature:
    title: str
    control: str
    line: int
    feature_id: str = ""
    test_guidance: str = ""
    static_status: str = "inspected"  # structural evidence ONLY
    behavioral_status: str = "not tested"
    details: list[str] = field(default_factory=list)


@dataclass
class Audit:
    script_sha256: str
    control_count: int
    features: list[Feature]
    findings: list[Finding]
    methodology: str = "Static source inspection; no feature buttons were pressed and no game-changing remote was invoked by this audit."

    @property
    def blockers(self) -> list[str]:
        return [f"feature audit L{f.line}: {f.message}" for f in self.findings if f.severity == 'blocker']

    def as_dict(self, *, place_id: int | None = None, live_ui_passed: bool = False) -> dict[str, Any]:
        result = asdict(self)
        result.update({
            'schema_version': 2,
            'place_id': place_id,
            'ui_startup_passed': live_ui_passed,
            'feature_behavior_verified': False,
            'coverage': 'recognized direct and add(section, kind, options) control tables; dynamic factories may be unresolved',
            'blocker_count': len(self.blockers),
            'warning_count': sum(f.severity == 'warning' for f in self.findings),
        })
        return result


def audit_script(src: str) -> Audit:
    comments_stripped, executable = _lexical_masks(src)
    features: list[Feature] = []
    findings: list[Finding] = []
    seen: set[tuple[str, int]] = set()
    titles_seen: Counter[tuple[str, str]] = Counter()
    flags_seen: dict[str, Feature] = {}

    def add(code: str, severity: str, at: int, message: str, title: str = '') -> None:
        line = src.count('\n', 0, at) + 1
        if (code, line) in seen:
            return
        seen.add((code, line))
        findings.append(Finding(code, severity, line, message, title))

    # Parse direct controls and the add(section, "Toggle", {...}) adapter
    # used by the supplied historical samples. A literal in a comment/string
    # must never be counted as an executable factory invocation.
    matches = [(m, m.group(1)) for m in _CONTROL.finditer(executable)]
    adapter = re.compile(r'\badd\s*\(\s*[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\s*,\s*(["\'])(Toggle|Button|Slider|Dropdown|Input|Keybind|Label)\1\s*,\s*\{', re.I)
    matches.extend((m, m.group(2)) for m in adapter.finditer(comments_stripped)
                   if executable[m.start():m.start()+3] == 'add')
    for m, control_name in sorted(matches, key=lambda pair: pair[0].start()):
        opening = executable.find('{', m.start(), m.end())
        closing = _matching_brace(src, executable, opening)
        if closing < 0:
            add('CONTROL_TABLE', 'blocker', m.start(), 'UI control options table is not closed')
            continue
        section = comments_stripped[opening:closing + 1]
        section_code = executable[opening:closing + 1]
        control = control_name.capitalize()
        title_match = _TITLE.search(section)
        title = title_match.group(2).strip() if title_match else f'{control} at line {src.count(chr(10), 0, m.start()) + 1}'
        title = title[:120]
        titles_seen[(control, title)] += 1
        # Stable across line-number changes and unaffected by unrelated controls.
        identity = f"{control}\0{title}\0{titles_seen[(control, title)]}"
        feature_id = hashlib.sha256(identity.encode('utf-8')).hexdigest()[:16]
        guidance = (
            "Observe the configured value and check that the related feature responds; "
            "record your result only after using it in Roblox."
            if control in {'Slider', 'Dropdown', 'Keybind'} else
            "Operate the control in Roblox, observe its intended effect, then return the game "
            "to its original state. Do not test purchases/selling with valuable items."
            if control != 'Label' else
            "Confirm the displayed value matches the live game state."
        )
        item = Feature(title, control, src.count('\n', 0, m.start()) + 1,
                       feature_id=feature_id, test_guidance=guidance)
        features.append(item)
        flag_match = _FLAG.search(section)
        if flag_match:
            flag_name = flag_match.group(2).strip()
            if flag_name and flag_name in flags_seen:
                item.static_status = 'review'
                item.details.append('shares state flag with another control')
                add('DUPLICATE_FLAG', 'warning', m.start(),
                    f'{control} "{title}" reuses Flag {flag_name!r} from '
                    f'"{flags_seen[flag_name].title}"; ensure the controls intentionally share state', title)
            elif flag_name:
                flags_seen[flag_name] = item
        # An existing callable reference is a legitimate callback: for example
        # `Callback = unload` in the standard Snowy shell. Resolve simple local
        # function declarations conservatively; an arbitrary identifier is NOT
        # sufficient evidence that a callback exists.
        callable_reference = False
        for callback_ref in _CALLBACK_REFERENCE.finditer(section_code):
            name = callback_ref.group(1)
            prefix = executable[:opening]
            if (re.search(r'\b(?:local\s+)?function\s+' + re.escape(name) + r'\s*\(', prefix)
                    or re.search(r'\blocal\s+' + re.escape(name) + r'\s*=\s*function\s*\(', prefix)):
                callable_reference = True
                break
        if control in _ACTION_TYPES and not (_CALLBACK.search(section_code) or callable_reference):
            # A stateful widget may intentionally expose only a Flag consumed
            # elsewhere. We cannot prove that from a local control table.
            advisory = control in {'Slider', 'Dropdown'} and bool(flag_match)
            item.static_status = 'review' if advisory else 'blocked'
            item.details.append('no callback; possible external flag consumer' if advisory else 'no callback')
            add('NO_CALLBACK', 'warning' if advisory else 'blocker', m.start(),
                f'{control} "{title}" has no callback'
                + (' (has a Flag; check its external consumer)' if advisory else ''), title)
        # For a common model-generated mistake, a slider only updates a local
        # variable that is never read by any feature. Only report when the
        # callback is a simple, isolated assignment, avoiding complex semantics.
        if control in {'Slider', 'Dropdown', 'Input', 'Keybind'}:
            setter = re.search(
                r'\b(?:Callback|OnChanged)\s*=\s*function\s*\(\s*(\w+)\s*\)\s*'
                r'(\w+)\s*=\s*\1\s*end\b', section_code)
            if setter:
                variable = setter.group(2)
                outside = executable[:opening] + (' ' * (closing + 1 - opening)) + executable[closing + 1:]
                occurrences = list(re.finditer(r'\b' + re.escape(variable) + r'\b', outside))
                if (len(occurrences) == 1 and
                    re.search(r'\blocal\s+' + re.escape(variable) + r'\s*=', outside)):
                    item.static_status = 'blocked'
                    item.details.append('setting assigned but never consumed')
                    add('DEAD_SETTING', 'blocker', m.start(),
                        f'{control} "{title}" updates {variable}, which no feature reads', title)
        if control in {'Button', 'Input'} and re.search(
            r'\b(?:redeem|purchase|buy|sell|claim|collect|equip|teleport|farm|rebirth)\b', title, re.I
        ) and not re.search(
            r'\b(?:Remotes\.|safeFire\s*\(|safeInvoke\s*\(|:FireServer\s*\(|'
            r':InvokeServer\s*\(|:Activate\s*\(|:Teleport\s*\(|:Destroy\s*\()', section_code
        ) and re.search(r'\b(?:Notify|print|warn)\s*\(', section_code):
            item.static_status = 'review' if item.static_status != 'blocked' else item.static_status
            item.details.append('appears to notify, not perform advertised action')
            add('NOTIFY_ONLY_ACTION', 'warning', m.start(),
                f'{control} "{title}" appears to show a message without performing its advertised action', title)
        if control in _ACTION_TYPES and (
            _PLACEHOLDER.search(src[opening:closing+1])
            or re.search(r'--[^\n]*\bplaceholder\b', src[opening:closing+1], re.I)
            or re.search(r'\bremote not evidenced\b', section, re.I)
        ):
            item.static_status = 'blocked'
            item.details.append('placeholder instead of action')
            add('PLACEHOLDER_CONTROL', 'blocker', m.start(), f'{control} "{title}" includes placeholder/unfinished logic', title)
        # Known model failure: an "auto sell" switch that only requests the
        # inventory does not actually sell anything. Require evidence of a
        # selling operation in the control's own callback.
        if (control in {'Toggle', 'Button'} and re.search(r'auto\s*sell', title, re.I)
                and not re.search(r'\b(?:safeFire|safeInvoke)\s*\(\s*Remotes\.(?:SellItem|SellAll)\b|\bRemotes\.(?:SellItem|SellAll)\s*:\s*(?:FireServer|InvokeServer)\s*\(', section_code)):
            item.static_status = 'blocked'
            item.details.append('does not invoke any sell operation')
            add('AUTO_SELL_STUB', 'blocker', m.start(), f'"{title}" never invokes a sell operation', title)
        # All included controls are unproven behaviorally until someone tests
        # them; a callback and an interface alone are not enough.

    # Scheduling and lifecycle regressions: heartbeat is a per-frame signal,
    # not a three-second or ten-second timer. Keep the check conservative by
    # requiring a remote mutation directly or via a locally defined helper.
    for tick in re.finditer(r'\b(?:Heartbeat|RenderStepped|Stepped)\s*:\s*Connect\s*\(\s*function\s*\(', executable):
        body = _lua_block_body(executable, tick.end())
        calls_remote = bool(re.search(r':\s*(?:FireServer|InvokeServer)\s*\(|\b(?:safeFire|safeInvoke)\s*\(', body))
        if not calls_remote:
            for call in re.finditer(r'\b([A-Za-z_]\w*)\s*\(\s*\)', body):
                fn = call.group(1)
                if fn in {'if', 'print', 'warn', 'pcall', 'wait', 'task'}:
                    continue
                decl = re.search(r'\blocal\s+function\s+' + re.escape(fn) + r'\s*\(', executable[:tick.start()])
                if decl and re.search(r':\s*(?:FireServer|InvokeServer)\s*\(|\b(?:safeFire|safeInvoke)\s*\(', executable[decl.end():tick.start()]):
                    calls_remote = True
                    break
        if calls_remote and not re.search(r'\b(?:os\.clock|time|tick)\s*\(|\b(?:elapsed|accumulator|lastRun|nextRun|lastCall|cooldown)\b', body, re.I):
            add('UNTHROTTLED_FRAME_REMOTE', 'blocker', tick.start(),
                'per-frame callback can invoke a gameplay remote without an elapsed-time throttle; '
                'task.wait() inside the callback does not throttle it (each frame starts a new '
                'coroutine) - compare os.clock() against a stored timestamp before calling, or '
                'replace the frame connection with a task.spawn loop that waits between calls')

    # Direct chained indexing of a game remote can raise an exception even
    # when guarded by `if remote then`; use FindFirstChild and class checks.
    for lookup in re.finditer(r'\bgame\.ReplicatedStorage\.Remotes\.[A-Za-z_]\w*\b', executable):
        add('UNSAFE_REMOTE_LOOKUP', 'blocker', lookup.start(),
            'direct chained remote lookup can throw if a folder/object is missing; use guarded FindFirstChild')

    # A game toggle that adds an event connection on each activation must
    # release it on disable, not only when the whole UI unloads.
    for item in features:
        if item.control != 'Toggle':
            continue
        block_start = next((m.start() for m, name in matches if m.start() <= len(src) and
                            src.count('\n', 0, m.start()) + 1 == item.line), None)
        if block_start is None:
            continue
        opening = executable.find('{', block_start)
        closing = _matching_brace(src, executable, opening)
        if closing < 0:
            continue
        block = executable[opening:closing + 1]
        if re.search(r':Connect\s*\(', block) and not re.search(r':Disconnect\s*\(', block):
            add('TOGGLE_CONNECTION_LEAK', 'blocker', block_start,
                f'Toggle "{item.title}" creates connections without disconnecting them when disabled', item.title)

    # Missing references in an explicit Remotes table are certain no-ops even
    # if guarded with `if Remotes.SomeName then`.
    if re.search(r'\blocal\s+Remotes\s*=\s*\{', executable):
        unbound_seen: set[str] = set()
        dynamically_bound = bool(re.search(r'\bRemotes\s*\[[^\]\n]+\]\s*=(?!=)', executable))
        assigned = set(re.findall(r'\bRemotes\.([A-Za-z_]\w*)\s*=(?!=)', executable))
        for m in re.finditer(r'\bRemotes\.([A-Za-z_]\w*)\b', executable):
            name = m.group(1)
            if name not in assigned and name not in unbound_seen and not dynamically_bound:
                unbound_seen.add(name)
                add('UNBOUND_REMOTE', 'blocker', m.start(),
                    f'Remotes.{name} is used but never assigned in the Remotes table')

    # Lua lexical scope: a function declared before `local win` cannot capture
    # that later local. Calling unload then looks up a (usually nil) global.
    unload = re.search(r'\blocal\s+function\s+(?:unload|Unload|cleanup|Cleanup)\s*\(', executable)
    if unload:
        hook = re.search(r'\bSnowyStudiosUnload\s*=', executable[unload.end():])
        segment_end = unload.end() + hook.start() if hook else min(len(src), unload.end() + 1300)
        segment = executable[unload.end():segment_end]
        if re.search(r'\bwin\s*:', segment):
            decls = list(re.finditer(r'\blocal\s+win\b', executable))
            if decls and all(d.start() > unload.start() for d in decls):
                add('LATE_WINDOW_SCOPE', 'blocker', unload.start(),
                    'unload() uses win before `local win` is declared; declare `local win` before unload()')

    # The classic `ok and res or nil` idiom loses truthiness semantics and is
    # often destructured as `(ok, result)` elsewhere, silently doing nothing.
    bad_invoke = re.search(r'\breturn\s+ok\s+and\s+res\s+or\s+nil\s*,\s*ok\s+and\s+nil\s+or\s+res', executable)
    if bad_invoke and re.search(r'\blocal\s+ok\s*,\s*\w+\s*=\s*safeInvoke\s*\(', executable):
        add('INVOKE_CONTRACT', 'blocker', bad_invoke.start(),
            'safeInvoke returns a result where callers expect (success, value); use `return ok, result`')

    # Watch for disconnected cleanup connections that won't be removed by
    # the registered unload, but warn only: they are not always harmful.
    if re.search(r'\bdisconnectAll\s*\(', executable):
        for m in re.finditer(r'\b(?:LocalPlayer|Players\.LocalPlayer)\.AncestryChanged:Connect\s*\(', executable):
            add('UNTRACKED_CONNECTION', 'warning', m.start(),
                'AncestryChanged connection is not registered for disconnectAll(); track it for repeat runs')

    return Audit(hashlib.sha256(src.encode('utf-8')).hexdigest(), len(features), features,
                 sorted(findings, key=lambda f: (f.line, f.code)))


def remote_names_for_observation(src: str, max_names: int = 16) -> list[str]:
    """Collect named remote references for optional read-only live observations.

    The observation can show that an instance of this name exists somewhere
    under ReplicatedStorage; it cannot prove correct path, arguments or server
    acceptance. Never read arguments or send a remote request here.
    """
    _, executable = _lexical_masks(src)
    names = {m.group(1) for m in re.finditer(r'\bRemotes\.([A-Za-z_]\w*)\b', executable)}
    # These are literal names from user/generated script and must be serialized
    # as Lua strings, not interpolated into executable code.
    return sorted(names)[:max_names]


def remote_call_modes(src: str) -> dict[str, set[str]]:
    """Static *intent* of named remotes, not a claim their arguments work."""
    _, code = _lexical_masks(src)
    modes: dict[str, set[str]] = {}
    patterns = (
        (r'\b(?:safeFire)\s*\(\s*Remotes\.(\w+)', 'RemoteEvent'),
        (r'\b(?:safeInvoke)\s*\(\s*Remotes\.(\w+)', 'RemoteFunction'),
        (r'\bRemotes\.(\w+)\s*:\s*FireServer\s*\(', 'RemoteEvent'),
        (r'\bRemotes\.(\w+)\s*:\s*InvokeServer\s*\(', 'RemoteFunction'),
    )
    for pattern, kind in patterns:
        for match in re.finditer(pattern, code):
            modes.setdefault(match.group(1), set()).add(kind)
    return modes


def remote_class_conflicts(src: str, observations: dict[str, str]) -> list[str]:
    """Cautionary name-only class mismatches; never automatic hard failures.

    ReplicatedStorage may contain duplicate names at different paths, so this
    is diagnostic evidence only, never proof about the actual referenced remote.
    """
    modes = remote_call_modes(src)
    return [
        f'{name}: script calls {"/".join(sorted(modes[name]))}, name-only probe saw {observed}'
        for name, observed in sorted(observations.items())
        if name in modes and observed in {'RemoteEvent', 'RemoteFunction'}
        and observed not in modes[name]
    ]


def read_only_remote_probe_lua(names: list[str]) -> str:
    """Bounded, side-effect-free Roblox inspection probe (never Fire/Invoke)."""
    valid = [n for n in names[:16] if re.fullmatch(r'[A-Za-z_]\w{0,60}', n)]
    literals = ','.join('"' + n + '"' for n in valid)
    return (
        'local ok, report=pcall(function() '
        'local wanted={} '
        f'for _,n in ipairs({{{literals}}}) do wanted[n]=true end '
        'local found={} local scanned=0 '
        'local rs=game:GetService("ReplicatedStorage") '
        'for _,obj in ipairs(rs:GetDescendants()) do '
        'scanned=scanned+1 if scanned>20000 then break end '
        'if wanted[obj.Name] and not found[obj.Name] then '
        'found[obj.Name]=obj.ClassName end end '
        'local parts={} '
        f'for _,n in ipairs({{{literals}}}) do '
        'parts[#parts+1]=n..":"..(found[n] or "not-found") end '
        'return table.concat(parts,",") end) '
        'return "SB_READONLY_REMOTES:"..(ok and report or "unavailable")'
    )


def write_report(path: str, audit: Audit, *, place_id: int | None = None,
                 live_ui_passed: bool = False, report_data: dict | None = None) -> None:
    """Write a human/audit-friendly JSON report (no prompts, tokens or secrets)."""
    from pathlib import Path
    import os
    import tempfile
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report_data if report_data is not None else audit.as_dict(place_id=place_id, live_ui_passed=live_ui_passed), indent=2)
    fd, tmp = tempfile.mkstemp(prefix='.audit-', suffix='.tmp', dir=str(destination.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, destination)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
