"""Extract a small, safe profile from an agent's initial instructions.

Only fixed vocabulary is returned. The prompt itself is never copied into the
profile, which keeps project instructions and user data out of character cards.
"""

from __future__ import annotations

import re


_CHARACTERISTICS = {
    "meticulous": "Meticulous",
    "analytical": "Analytical",
    "careful": "Careful",
    "thorough": "Thorough",
    "concise": "Concise",
    "collaborative": "Collaborative",
    "skeptical": "Skeptical",
    "curious": "Curious",
    "detail-oriented": "Detail-oriented",
}
_SPECIALTIES = {
    "python development": "Python development",
    "data analysis": "Data analysis",
    "testing": "Testing",
    "code review": "Code review",
    "documentation": "Documentation",
    "debugging": "Debugging",
    "research": "Research",
    "machine learning": "Machine learning",
    "data engineering": "Data engineering",
    "frontend development": "Frontend development",
    "backend development": "Backend development",
    "security review": "Security review",
    "quality assurance": "Quality assurance",
    "technical writing": "Technical writing",
}
_ROLE_PATTERNS = (
    (r"\bcode\s+reviewer\b", "Code reviewer"),
    (r"\b(?:software\s+)?developer\b", "Developer"),
    (r"\bresearcher\b", "Researcher"),
    (r"\b(?:auditor|audit[ _-]worker)\b", "Auditor"),
    (r"\btrack[ _-]worker\b", "Track worker"),
    (r"\bdata scientist\b", "Data scientist"),
    (r"(?<!code )\breviewer\b", "Reviewer"),
    (r"\b(?:software\s+)?engineer\b", "Engineer"),
    (r"\banalyst\b", "Analyst"),
    (r"\bwriter\b", "Writer"),
    (r"\btester\b", "Tester"),
    (r"\bplanner\b", "Planner"),
    (r"\barchitect\b", "Architect"),
)


def _assignment_text(message: str) -> str:
    """Keep only direct agent-assignment sentences, excluding quoted examples."""
    text = re.sub(r"(?m)^\s*>.*$", " ", message)
    text = re.sub(r"\"[^\"]*\"|'[^']*'|`[^`]*`", " ", text)
    sentences = re.split(r"(?<=[.!?])\s+|[\r\n]+", text)
    accepted = []
    for sentence in sentences:
        if re.search(r"\b(?:not|never|don't)\b", sentence, re.I):
            continue
        if re.match(r"\s*(?:please\s+)?(?:you are|act as|your role is|you specialize in|you focus on|your expertise is in)\b", sentence, re.I):
            accepted.append(sentence)
    return " ".join(accepted).casefold()


def infer_profile(message: str) -> dict[str, list[str]]:
    """Return allowlisted role, specialty, and characteristic labels.

    This is deliberately conservative and only reads explicit assignment
    statements such as ``You are ...`` or ``Act as ...``.
    """
    if not isinstance(message, str) or not message.strip():
        return {}
    text = _assignment_text(message)
    if not text:
        return {}

    result: dict[str, list[str]] = {}
    # Stop before descriptions of colleagues or tasks involving another role.
    assignments = [
        re.split(r"\b(?:working|helping|supporting|with|for|to|on|who|the team's|reviewing|speciali[sz]ing)\b|[,;.!?]",
                 part, maxsplit=1)[0]
        for part in re.split(r"\b(?:you are|act as|your role is)\s+", text)[1:]
    ]
    roles = []
    for pattern, label in _ROLE_PATTERNS:
        if any(re.search(pattern, assignment) for assignment in assignments) and label not in roles:
            roles.append(label)
    if roles:
        result["roles"] = roles

    specialties = ["Python development"] if any(
        re.search(r"\bpython (?:developer|engineer)\b", assignment) for assignment in assignments
    ) else []
    for phrase, label in _SPECIALTIES.items():
        term = re.escape(phrase)
        if label not in specialties and re.search(r"\b(?:speciali[sz](?:e|es|ing|ed)\s+in|expertise\s+(?:is\s+)?in|"
                     r"responsible\s+for|focus(?:es|ing)?\s+on)\s+(?:"
                     r"[\w -]+?\s+and\s+)?" + term + r"\b", text):
            specialties.append(label)
    if specialties:
        result["specialties"] = specialties

    characteristics = [label for phrase, label in _CHARACTERISTICS.items()
                       if re.search(r"\byou are\s+(?:an?\s+)?(?:"
                                    r"[\w-]+\s+){0,3}" + re.escape(phrase) + r"\b", text)
                       and not re.search(r"\byou are\s+not\b", text)]
    if characteristics:
        result["characteristics"] = characteristics
    return result
