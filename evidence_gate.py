"""Reject generated code when the model explicitly discloses invented mechanics.

This is a narrow, conservative policy gate, not a proof of game functionality.
It inspects only model-supplied commentary outside the extracted Lua source.
"""
from __future__ import annotations

import re

_ADMISSIONS = (
    ("unobserved remote", re.compile(r"(?:evidence\s+(?:for|of)\s+.{0,90}?remote\s+was\s+not\s+observed|remote\s+.{0,70}?\s+(?:not\s+observed|not\s+evidenced|unverified))", re.I)),
    ("guessed remote path", re.compile(r"(?:remotes?\s+.{0,100}?(?:assigned|chosen|inferred)\s+based\s+on\s+(?:the\s+)?naming\s+convention|(?:guessed|assumed|invented|hypothetical)\s+remote\s+(?:name|path|call))", re.I)),
    ("placeholder remote action", re.compile(r"(?:remote\s+call\s+is\s+included\s+as\s+a\s+placeholder|(?:included|used|left)\s+as\s+(?:a\s+)?placeholder\s+(?:remote|mechanic|action))", re.I)),
    ("unsupported mechanic", re.compile(r"(?:no\s+evidence\s+(?:was\s+)?found\s+for\s+.{0,110}?(?:requirements?|mechanics?|types?)|implementation\s+cannot\s+distinguish\s+between)", re.I)),
)


def explicit_evidence_failures(commentary: str) -> list[str]:
    """Return unique explicit admissions, without guessing from code identifiers."""
    text = (commentary or "")[:8000]
    # Strip quoted negations often included in instructions, rather than treating
    # ordinary text like 'do not use placeholder remotes' as an admission.
    findings = []
    for label, pattern in _ADMISSIONS:
        if pattern.search(text):
            findings.append(f"model admits {label}; omit unsupported feature or gather real game evidence")
    return findings
