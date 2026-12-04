"""Inject only the active Loop Engineering checkpoint as Codex session context."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _repository_root(start: Path) -> Path | None:
    current = start.resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def _latest_state(root: Path) -> tuple[Path, dict] | None:
    states = sorted(
        (root / "docs" / "loop-engineering").glob("PHASE-*-EXECUTION-STATE.json"),
        key=lambda path: int(path.name.split("-")[1]),
    )
    if not states:
        return None
    for path in reversed(states):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        return path, data
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        event = {}
    cwd = Path(str(event.get("cwd") or Path.cwd()))
    root = _repository_root(cwd)
    if root is None:
        return 0
    loaded = _latest_state(root)
    if loaded is None:
        return 0
    path, state = loaded
    requirement_states = state.get("requirements", {})
    incomplete = [
        name for name, detail in requirement_states.items()
        if detail.get("status") not in {"VERIFIED", "VERIFIED_OFFLINE", "COMPLETE"}
    ]
    next_requirement = state.get("next_requirement") or (incomplete[0] if incomplete else "none recorded")
    context = (
        f"StayTuned checkpoint: Phase {state.get('phase', '?')}; state {path.relative_to(root).as_posix()}; "
        f"next unresolved action: {next_requirement}. Read PROJECT_MEMORY.md and this state before work; "
        "do not repeat verified work. Use docs/engineering/INDEX.md to load only relevant details."
    )
    output = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": context,
        }
    }
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
