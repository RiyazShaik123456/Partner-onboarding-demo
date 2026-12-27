"""MOCK of the document authentication tool.

It only reads an "Authenticity:" line that the sample documents carry. It does NOT detect
real forgery. Replace check() with the vendor's API (your team's authentication tool)."""
import re

FLAGGED = {"forged", "suspicious"}


def check(text: str) -> str:
    """Return 'forged', 'suspicious', 'clear' or 'not_checked'."""
    if not text.strip():
        return "not_checked"
    values = {v.lower() for v in re.findall(r"^\s*Authenticity\s*:\s*(\w+)", text, re.I | re.M)}
    for level in ("forged", "suspicious"):
        if level in values:
            return level
    return "clear"
