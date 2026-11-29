"""Request-level planning and post-generation fulfillment checks.

No user request is considered complete merely because a Snowy window loads.
Evidence here is structural/client-visible, never proof of gameplay behavior.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import re
from feature_audit import audit_script
from feature_contracts import observed_schemas

_UNLOAD = re.compile(r'\b(?:unload|close|destroy|exit|hide|settings|keybind|theme|information|diagnostic|debug|about)\b', re.I)
_ACTION = re.compile(r'\b(?:auto|collect|claim|bid|equip|farm|sell|buy|purchase|upgrade|rebirth|teleport|move|speed|jump|interact|attack|harvest|open|roll|spin|activate|use|toggle|show|display|monitor|track|scan|highlight|mog|start|stop|sweep|clean|dust|dig|mine|fish|chop|steal|deposit|empty|craft|cook|deliver|refine|smelt|gather|loot|hunt|grind|plant|water|breed|hatch|enchant)\b', re.I)
_STOP = {'auto','the','a','an','for','with','to','in','on','and','of','me','please','make','create','script','utility','utilities','general','feature','features','hub','game','that','does','working'}

@dataclass(frozen=True)
class PlannedFeature:
    title: str
    path: str
    kind: str
    method: str
    argument_types: tuple[str, ...]
    evidence: str = 'observed call shape only; gameplay outcome not verified'

    def as_dict(self):
        return asdict(self)


def is_general_request(request: str) -> bool:
    value = ' '.join((request or '').lower().replace('_', ' ').split())
    return value in ('', 'general utility', 'general utilities', 'general', 'utility', 'utilities',
                     'general utility hub', 'qol', 'quality of life', 'quality of life hub')


def plan_features(snapshot: dict | None, observations: list[dict] | None,
                  *, max_features: int = 5) -> list[PlannedFeature]:
    """Use ONLY exact current-session object+call evidence; never derive a remote by name.

    The title is a candidate for investigation, NOT evidence of semantics.
    """
    if not snapshot or not isinstance(snapshot.get('records'), list):
        return []
    results: list[PlannedFeature] = []
    seen = set()
    for s in observed_schemas(observations or [], snapshot):
        if s.path in seen:
            continue
        seen.add(s.path)
        name = s.path.rsplit('.', 1)[-1]
        # Prefer obvious action-like names, but don't claim the name proves the effect.
        if not re.search(r'(collect|claim|bid|equip|sell|purchase|upgrade|rebirth|roll|interact|activate|request|start|stop|open|use|mog)', name, re.I):
            continue
        record = next((r for r in snapshot['records'] if r.get('path') == s.path), None)
        if record is None or record.get('class') not in ('RemoteEvent','RemoteFunction','UnreliableRemoteEvent'):
            continue
        display = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', name)
        results.append(PlannedFeature(display[:90], s.path, record['class'], s.method, s.argument_types))
        if len(results) >= max(1, min(max_features, 5)):
            break
    return results


_LOOKUP = re.compile(
    r"(?:FindFirstChild|WaitForChild|FindFirstChildOfClass)\s*\(\s*[\"']([^\"']{3,})[\"']")


def invented_lookup_issues(script: str, request: str,
                           snapshot: dict | None) -> list[str]:
    """Instance names invented from the request wording.

    Only names derived from a request word are judged, and only when the current
    scan never saw them, so ordinary engine objects are not reported.
    """
    if not snapshot or not isinstance(snapshot.get("records"), list):
        return []
    evidence = set()
    for record in snapshot["records"]:
        for segment in str(record.get("path", "")).split("."):
            evidence.add(segment.strip().lower())
    if not evidence:
        return []
    words = [w for w in re.findall(r"[A-Za-z]{4,}", request or "") if w.lower() not in _STOP]
    if not words:
        return []
    problems: list[str] = []
    seen: set[str] = set()
    for match in _LOOKUP.finditer(script):
        name = match.group(1)
        low = name.lower()
        if low in seen or low in evidence:
            continue
        if not any(word.lower() in low for word in words):
            continue
        seen.add(low)
        problems.append(
            f'evidence: script looks up "{name}", named after the request but absent from the '
            f"current-session scan; use only paths the scan observed")
        if len(problems) >= 3:
            break
    return problems



def evidence_repair_guidance(snapshot: dict | None, issues: list[str], *, limit: int = 12) -> str:
    """Give the repair model bounded, observed alternatives without fabricating actions.

    Observed paths are inventory facts, not permission to invoke a remote.
    A complete list is never required and may be very large.
    """
    records = snapshot.get("records", []) if isinstance(snapshot, dict) else []
    seen: set[str] = set()
    paths: list[str] = []
    for record in records if isinstance(records, list) else []:
        if not isinstance(record, dict):
            continue
        path = str(record.get("path", ""))
        kind = str(record.get("class", ""))
        if not path or path in seen or len(path) > 180:
            continue
        if kind not in ("RemoteEvent", "RemoteFunction", "ProximityPrompt", "ClickDetector", "BasePart", "Tool", "Model"):
            continue
        seen.add(path)
        paths.append(f"- {path} ({kind})")
        if len(paths) >= max(1, min(limit, 20)):
            break
    parts = [
        "Rejected because the candidate uses names not present in the current-session inventory.",
        "Remove ALL unobserved lookups; never rename a guessed object to disguise it.",
        "Do not create a fake gameplay toggle or a settings-only replacement.",
        "If the requested action has no observed, authorized interaction contract, stop proposing it; further generation cannot establish evidence.",
    ]
    if paths:
        parts.append("Some observed object paths (existence alone DOES NOT prove an actionable contract):\n" + "\n".join(paths))
    else:
        parts.append("No usable current-session object paths are available; do not invent any.")
    return "\n".join(parts + ["Rejected findings: " + "; ".join(issues[:4])])


def fulfillment_report(script: str, request: str, plan: list[PlannedFeature] | None = None) -> dict:
    """Conservative product acceptance, separate from Lua structural/startup validation."""
    audit = audit_script(script)
    def display_title(raw: str) -> str:
        # The deterministic Snowy shell encodes titles using Lua \ddd byte escapes.
        return re.sub(r'\\(\d{3})', lambda m: chr(int(m.group(1))), raw)

    actions = [f for f in audit.features if f.control in ('Toggle','Button','Input','Slider','Dropdown','Keybind')
               and not _UNLOAD.search(display_title(f.title))]
    # Only callbacks/controls that are not already structurally blocked can count.
    real = [f for f in actions if f.static_status != 'blocked' and
            (f.control in ('Button','Toggle','Input')) and _ACTION.search(display_title(f.title))]
    general = is_general_request(request)
    problems = []
    requested_gameplay = general or bool(re.search(
        r'\b(?:auto|farm|sell|collect|claim|bid|equip|purchase|buy|upgrade|rebirth|teleport|attack|mog|harvest|spin|roll)\b',
        request or '', re.I))
    if requested_gameplay and not real:
        problems.append('request fulfillment: no implemented gameplay utility; Snowy settings/unload-only shell is not deliverable')
    else:
        # An "auto" request is a repeating action; a one-shot button is not it.
        requested_auto = bool(re.search(r'\bauto(?:matic|mated)?\b', request or '', re.I))
        if requested_auto and not any(f.control == 'Toggle' for f in real):
            problems.append('request fulfillment: an auto request needs a toggle that starts and stops the loop; a one-shot button is not automatic')
    if general and plan is not None and not plan:
        problems.append('request fulfillment: no current-session observed call evidence for a General Utility feature; investigate instead of shipping an empty shell')
    elif general and plan and not any(module_implements_plan(script, p) for p in plan):
        problems.append('request fulfillment: none of the observed planned remote actions is implemented; a button title is not sufficient')
    # A plan is an opportunity to investigate, NOT a claim that the emitted code implements it.
    return {
        'request_kind': 'general' if general else 'specific',
        'recognized_ui_controls': audit.control_count,
        'candidate_gameplay_controls': len(actions),
        'implemented_gameplay_controls_static_only': len(real),
        'planned_candidate_count': len(plan or []),
        'planned_candidates': [p.as_dict() for p in (plan or [])],
        'startup_verified': False,
        'gameplay_behavior_verified': False,
        'issues': problems,
        'verification_meaning': 'UI controls and evidence only; no gameplay behavior proven',
    }


def module_source(raw: str) -> str:
    """Extract a single modular factory, never execute or evaluate response text here."""
    from llm import extract_lua_info
    body, incomplete = extract_lua_info(raw)
    if incomplete or not body:
        return ''
    body = body.strip()
    if not body.startswith('return {') or len(body.encode('utf-8')) > 6000:
        return ''
    return body


def module_implements_plan(source: str, candidate: PlannedFeature) -> bool:
    """A module must call the *observed exact remote*, not just print a success message.

    This does not establish gameplay effect or prove server-side authorization.
    Other remote calls are validated by the existing feature-contract gate.
    """
    from feature_contracts import resolve_object_bindings
    from feature_audit import _lexical_masks
    bindings = resolve_object_bindings(source)
    _, code = _lexical_masks(source)
    for match in re.finditer(r'\b([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*:\s*(FireServer|InvokeServer)\s*\(', code):
        if bindings.get(match.group(1)) == candidate.path and match.group(2) == candidate.method:
            return True
    return False
