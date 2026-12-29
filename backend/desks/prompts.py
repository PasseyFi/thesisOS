"""Load inspectable desk prompt markdown from backend/desks/prompts/."""

from __future__ import annotations

from pathlib import Path

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def load_desk_prompt(filename: str, section: str | None = None) -> str:
    """Return a prompt file, optionally sliced to one ``## Section`` heading."""
    path = _PROMPTS_DIR / filename
    text = path.read_text(encoding="utf-8").strip()
    if not section:
        return text
    marker = f"## {section.strip()}"
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip() == marker:
            start = index + 1
            break
    if start is None:
        raise FileNotFoundError(f"Prompt section {section!r} missing from {filename}")
    collected: list[str] = []
    for line in lines[start:]:
        if line.startswith("## "):
            break
        collected.append(line)
    body = "\n".join(collected).strip()
    if not body:
        raise FileNotFoundError(f"Prompt section {section!r} is empty in {filename}")
    return body
