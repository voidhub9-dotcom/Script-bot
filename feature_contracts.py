"""Typed, conservative feature evidence. Models cannot create observations.

The resolver deliberately accepts only literal GetService/child paths and
simple aliases. Unknown/dynamic expressions stay unknown. These static checks
are not a sandbox or a complete Luau parser.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import re
from typing import Literal

from feature_audit import Audit, _lexical_masks

EvidenceLevel = Literal['unverified', 'object-seen', 'call-observed']
REMOTE_CLASSES = {'RemoteEvent', 'RemoteFunction', 'UnreliableRemoteEvent'}
_ALLOWED_TYPES = {'nil','boolean','number','string','table','Instance','Vector3','Vector2',
                  'CFrame','Color3','EnumItem','UDim','UDim2','NumberRange','Rect','Ray'}
_LITERAL = r'''(["'])([A-Za-z0-9_ ./-]+)\1'''


def resolve_object_bindings(source: str) -> dict[str, str]:
    """Resolve a conservative subset; reassignment invalidates old bindings."""
    comments, code = _lexical_masks(source)
    bindings: dict[str, str] = {}
    for m in re.finditer(r'\b([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*=(?!=)', code):
        lhs=m.group(1)
        end=comments.find('\n', m.end())
        rhs=comments[m.end():end if end>=0 else len(comments)].strip()
        rhs=rhs.split(';',1)[0].strip()
        root=re.match(r'''game:GetService\(\s*(["'])([A-Za-z]\w*)\1\s*\)''',rhs)
        if root:
            path=root.group(2); rest=rhs[root.end():]
        else:
            alias=re.match(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*',rhs)
            if not alias:
                bindings.pop(lhs,None); continue
            text=alias.group()
            # Longest known alias, then literal .child segments.
            found=next((k for k in sorted(bindings,key=len,reverse=True)
                        if text==k or text.startswith(k+'.')),None)
            if found:
                path=bindings[found]+text[len(found):]; rest=rhs[alias.end():]
            elif text.startswith('game.'):
                path=text[5:]; rest=rhs[alias.end():]
            else:
                bindings.pop(lhs,None); continue
        while rest:
            child=re.match(r'''\s*:(?:FindFirstChild|WaitForChild)\(\s*(["'])([A-Za-z0-9_ /-]+)\1\s*\)''',rest)
            dot=re.match(r'\s*\.([A-Za-z_]\w*)',rest)
            if child:
                path+='.'+child.group(2); rest=rest[child.end():]
            elif dot:
                path+='.'+dot.group(1); rest=rest[dot.end():]
            else: break
        if not rest.strip(): bindings[lhs]=path
        else: bindings.pop(lhs,None)
    return bindings


@dataclass(frozen=True)
class ObjectEvidence:
    path: str
    confirmed_class: str
    source: str = 'current client inventory'


@dataclass(frozen=True)
class ArgumentSchema:
    path: str
    method: str
    argument_types: tuple[str, ...]
    source: str = 'passive client call observation'
    semantics_verified: bool = False


@dataclass
class FeatureContract:
    feature_id: str
    advertised_title: str
    observed_objects: list[ObjectEvidence] = field(default_factory=list)
    argument_schemas: list[ArgumentSchema] = field(default_factory=list)
    expected_effect: str | None = None
    expected_effect_status: str = 'unknown; UI title is not evidence of an effect'
    safe_test_plan: str = ('Read the callback and identify its effect first. Do not automatically activate it. '
                          'Use a controlled disposable game state; obtain explicit consent before any purchase, '
                          'sale, trade or other irreversible action. Record before/after observations and reset.')
    evidence_level: EvidenceLevel = 'unverified'
    structural_status: str = 'not checked'
    behavior_status: str = 'not tested'
    missing_evidence: list[str] = field(default_factory=list)


def observed_schemas(observations: list[dict], snapshot: dict | None) -> list[ArgumentSchema]:
    if not snapshot: return []
    inventory={r['path']:r['class'] for r in snapshot.get('records',[])}
    # Typed records are passed separately from the prompt. A game object name
    # containing a fake Markdown observation section cannot mint a contract.
    schemas=[]
    for obj in observations[:120]:
        if not isinstance(obj,dict): continue
        path,kind,method=obj.get('path'),obj.get('class'),obj.get('method')
        types=obj.get('argumentTypes')
        if (not isinstance(path,str) or not isinstance(kind,str) or kind not in REMOTE_CLASSES
            or inventory.get(path)!=kind or obj.get('placeId')!=snapshot.get('placeId')
            or obj.get('jobId')!=snapshot.get('jobId')
            or not isinstance(types,list) or len(types)>8
            or not all(isinstance(t,str) and t in _ALLOWED_TYPES for t in types)):
            continue
        if method != ('InvokeServer' if kind=='RemoteFunction' else 'FireServer'): continue
        schema=ArgumentSchema(path,method,tuple(types))
        if schema not in schemas: schemas.append(schema)
    return schemas


def remote_contract_issues(source: str, observations: list[dict], snapshot: dict | None) -> list[str]:
    """Fail closed on remote calls lacking exact-path passive call evidence.

    Matching a shape is necessary, never sufficient to prove safe semantics.
    Dynamic helpers and variadic calls require a reviewed module, not guesses.
    """
    from pipeline import _split_call_args, _arg_kind
    comments,code=_lexical_masks(source)
    bindings=resolve_object_bindings(source)
    schemas=observed_schemas(observations,snapshot)
    issues=[]
    calls=list(re.finditer(r'\b([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*:\s*(FireServer|InvokeServer)\s*\(',code))
    # A method accessed as a value/dynamic dispatch cannot be verified here.
    if len(calls)!=len(re.findall(r'\b(?:FireServer|InvokeServer)\b',code)):
        issues.append('remote contract: dynamic dispatch is unresolved; omit it or use a reviewed module')
    for m in calls:
        alias,method=m.group(1,2); path=bindings.get(alias)
        applicable=[s for s in schemas if s.path==path and s.method==method]
        if not applicable:
            issues.append(f'remote contract: {alias}:{method} lacks exact-path observed argument evidence; omit this action')
            continue
        pos=m.end(); depth=1; end=pos
        while end<len(code) and depth:
            if code[end]=='(': depth+=1
            elif code[end]==')': depth-=1
            end+=1
        args=_split_call_args(comments[pos:end-1]) if depth==0 else None
        if args is None:
            issues.append(f'remote contract: {alias} arguments cannot be resolved'); continue
        args=[] if len(args)==1 and not args[0].strip() else args
        kinds=[_arg_kind(a.strip()) for a in args]
        if any(k is None for k in kinds) or not any(tuple(kinds)==s.argument_types for s in applicable):
            issues.append(f'remote contract: {alias} arguments do not have a confirmed literal shape; omit unsupported arguments')
    # Generated code commonly hides network actions behind wrappers. Inspect
    # literal Remotes.X arguments as well, rather than validating only direct
    # :FireServer/:InvokeServer calls. Only a matching, current-session typed
    # observation supports a call shape; it never proves the gameplay effect.
    helper_calls = re.finditer(
        r'(?<![\w.])(safeFire|safeInvoke)\s*\(\s*(Remotes\.[A-Za-z_]\w*)\s*(,|\))',
        code,
    )
    inventory = {r.get('path'): r.get('class') for r in (snapshot or {}).get('records', [])
                if isinstance(r, dict)}
    for match in helper_calls:
        helper, alias = match.group(1, 2)
        method = 'FireServer' if helper == 'safeFire' else 'InvokeServer'
        path = bindings.get(alias)
        if not path:
            issues.append(f'remote contract: {alias} has no statically resolved object path')
            continue
        kind = inventory.get(path)
        wanted = 'RemoteFunction' if method == 'InvokeServer' else ('RemoteEvent', 'UnreliableRemoteEvent')
        if kind not in ((wanted,) if isinstance(wanted, str) else wanted):
            issues.append(f'remote contract: {alias} ({path}) lacks a current observed {method}-compatible remote type')
            continue
        # Parse the entire helper call so a second argument cannot be ignored.
        start = code.find('(', match.start()) + 1
        cursor, depth = start, 1
        while cursor < len(code) and depth:
            if code[cursor] == '(': depth += 1
            elif code[cursor] == ')': depth -= 1
            cursor += 1
        if depth:
            issues.append(f'remote contract: {alias} helper arguments are incomplete')
            continue
        args = _split_call_args(comments[start:cursor-1])
        if not args or args[0].strip() != alias:
            issues.append(f'remote contract: {alias} helper call cannot be resolved')
            continue
        kinds = [_arg_kind(arg.strip()) for arg in args[1:]]
        applicable = [s for s in schemas if s.path == path and s.method == method]
        if any(k is None for k in kinds) or not any(tuple(kinds) == s.argument_types for s in applicable):
            issues.append(f'remote contract: {alias} helper argument shape has not been passively observed')
    return list(dict.fromkeys(issues))[:8]


def build_contracts(source: str, audit: Audit, snapshot: dict | None, observations: list[dict] | None = None) -> list[dict]:
    bindings=resolve_object_bindings(source)
    records={r['path']:r for r in (snapshot or {}).get('records',[])}
    schemas=observed_schemas(observations or [],snapshot)
    comments,code=_lexical_masks(source)
    lines=code.splitlines()
    result=[]
    for i,feature in enumerate(audit.features):
        # Conservative control-local references. Shared helpers are explicitly
        # unresolved, rather than assigning all game objects to every button.
        stop=audit.features[i+1].line-1 if i+1<len(audit.features) else len(lines)
        block='\n'.join(lines[feature.line-1:stop])
        paths={path for alias,path in bindings.items()
               if re.search(r'(?<![\w.])'+re.escape(alias)+r'(?![\w.])',block)}
        objects=[ObjectEvidence(p,records[p]['class']) for p in sorted(paths) if p in records]
        arguments=[s for s in schemas if s.path in paths]
        contract=FeatureContract(feature.feature_id,feature.title,objects,arguments,
                                 structural_status=feature.static_status)
        contract.evidence_level='call-observed' if arguments else 'object-seen' if objects else 'unverified'
        contract.missing_evidence=['expected gameplay effect','controlled before/after behavior test']
        if not objects: contract.missing_evidence.append('control-local observed object paths (shared helpers may be unresolved)')
        if not arguments: contract.missing_evidence.append('remote argument schema, if applicable')
        result.append(asdict(contract))
    return result


def summarize_contracts(contracts: list[dict], *, script_sha256: str,
                        inventory_sha256: str | None = None,
                        scan_complete: bool = False) -> dict:
    """Conservative coverage for a single exact Lua candidate.

    Objects and observed argument shapes are structural evidence only. This
    never returns an assertion of verified gameplay effects. Incomplete scans
    cannot justify negative claims about unavailable objects.
    """
    import collections
    if not re.fullmatch(r'[0-9a-f]{64}', script_sha256):
        raise ValueError('script hash must be a lowercase SHA-256')
    counts = collections.Counter()
    for contract in contracts:
        level = contract.get('evidence_level', 'unverified')
        if level not in ('call-observed', 'object-seen', 'unverified'):
            level = 'unverified'
        counts[level] += 1
    total = len(contracts)
    return {
        'schema_version': 1,
        'script_sha256': script_sha256,
        'inventory_sha256': inventory_sha256,
        'scan_complete': bool(scan_complete),
        'feature_count': total,
        'controls_with_observed_call_shapes': counts['call-observed'],
        'controls_with_objects_only': counts['object-seen'],
        'controls_without_linked_evidence': counts['unverified'],
        'behavior_verified_count': 0,
        'gameplay_verified': False,
        'verification_meaning': (
            'Client-visible object and call-shape evidence only; no feature outcome '
            'was automatically tested. Controls may depend on shared helpers, '
            'so unlinked evidence is not proof of missing game functionality.'
        ),
    }
