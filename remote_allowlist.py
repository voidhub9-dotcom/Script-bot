"""Small, non-authoritative prompt aid sourced only from typed live observations.

A listed call shape is observable, not proof that the gameplay effect is known.
Never synthesize missing arguments, infer semantics from names, or turn the
allowlist into a bypass of the independent feature contract validator.
"""
from __future__ import annotations
from feature_contracts import observed_schemas


def prompt_allowlist(snapshot: dict | None, observations: list[dict] | None,
                     *, limit: int = 24) -> str:
    schemas = observed_schemas(observations or [], snapshot)
    lines = [
        "AUTHORITATIVE CALL-SHAPE ALLOWLIST (from current-session observations; effects UNVERIFIED):",
        "Only these exact paths + method + argument-type sequences have call evidence.",
        "A name discovered in the hierarchy is NOT permission to call it.",
        "Do not create generic `remote:FireServer()` or `remote:InvokeServer()` wrappers;",
        "resolve each remote via a literal GetService/FindFirstChild chain first.",
        "Do not invent Remotes.Offline or any other binding; omit unsupported actions.",
    ]
    if not schemas:
        lines.append("NONE. No game-mutating remote action is currently supported by call evidence.")
        lines.append("You may propose client-only, read-only functions using supported Roblox APIs.")
        return '\n'.join(lines)
    for schema in schemas[:max(1, min(limit, 40))]:
        args = ', '.join(schema.argument_types) if schema.argument_types else '(no args)'
        lines.append(f"- {schema.path} | {schema.method} | {args}")
    if len(schemas) > limit:
        lines.append(f"Additional {len(schemas)-limit} observed shapes omitted; do not guess them.")
    lines.append("Matching a call shape does NOT verify its gameplay result or safety.")
    return '\n'.join(lines)


def evidence_blocked_repair(issues: list[str], snapshot: dict | None,
                            observations: list[dict] | None) -> bool:
    """True only when all remote contract errors are unrepairable without observation.

    Other problems can be corrected by code editing; these must not be marked
    as data-collection blockers. Caller still retains the rejected source.
    """
    contract = [i for i in issues if i.startswith('remote contract:')]
    return bool(contract) and not observed_schemas(observations or [], snapshot)
