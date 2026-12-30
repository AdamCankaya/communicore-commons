"""Redact sensitive text before telemetry is retained or published."""
from __future__ import annotations

import re

_SECRET_PATTERNS = (
    re.compile(r"""(?i)(["']?\b(?:[\w-]*[_-])?(?:token|key|password|secret|passwd|authorization|cookie|api[_-]?key)\b["']?\s*[:=]\s*)(?:Bearer\s+|Basic\s+)?(?:"[^"\n]*"|'[^'\n]*'|[^\s,;]+)"""),
    re.compile(r"(?i)(\b(?:authorization|api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|password)\b\s*[:=]\s*)(?:Bearer\s+)?([^\s,;]+)"),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{16,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})\b"),
    re.compile(r"\b(?:(?:AKIA|ASIA)[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|hf_[A-Za-z0-9]{20,}|npm_[A-Za-z0-9]{20,})\b"),
    re.compile(r"(?i)(https?://)[^/\s:@]+:[^/\s@]+(@)"),
    re.compile(r"(?i)(\bBearer\s+)[A-Za-z0-9._~+/=-]{8,}"),
)
_URL_USERINFO_PATTERN = _SECRET_PATTERNS[4]
_ENV = re.compile(r"\b(?:OPENAI|ANTHROPIC|AZURE|AWS|GITHUB|GH)_?[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD)\s*=\s*[^\s,;]+", re.I)
_ENV_ASSIGN = re.compile(r"""(?:\b[A-Z_][A-Z0-9_]*|\$env:[\w]+)\s*=\s*(?:"[^"\n]*"|'[^'\n]*'|[^\s,;]+)""")
_USER_PATH = re.compile(r"(?i)(?:[A-Z]:\\Users\\[^\\\s]+|/home/[^/\s]+|/Users/[^/\s]+)")
_DIFF = re.compile(r"(?ms)(^diff --git .*?$.*?)(?=^diff --git |\Z)")


def redact(value: object, *, redact_env: bool = True, redact_paths: bool = True, max_chars: int = 1200, max_diff: int = 300) -> str:
    """Return bounded display text with common credentials and diffs removed."""
    text = str(value or "")
    for pattern in _SECRET_PATTERNS:
        if pattern is _URL_USERINFO_PATTERN:
            text = pattern.sub(lambda m: m.group(1) + "[REDACTED]" + m.group(2), text)
        elif pattern.groups:
            text = pattern.sub(lambda m: m.group(1) + "[REDACTED]", text)
        else:
            text = pattern.sub("[REDACTED]", text)
    if redact_env:
        text = _ENV.sub("[REDACTED_ENV]", text)
        text = _ENV_ASSIGN.sub("[REDACTED_ENV]", text)
    if redact_paths:
        text = _USER_PATH.sub("[USER]", text)
    def shorten_diff(match: re.Match[str]) -> str:
        block = match.group(1)
        if len(block) <= max_diff:
            return block
        return "[DIFF OMITTED]"
    text = _DIFF.sub(shorten_diff, text)
    if len(text) > max_chars:
        text = text[:max_chars] + "… [TRUNCATED]"
    return text
