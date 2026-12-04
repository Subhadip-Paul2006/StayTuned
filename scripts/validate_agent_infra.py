"""Validate repository agent instructions, skills, Codex config and checkpoints."""

from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SKILLS = {
    "loop-engineering",
    "implement-feature",
    "regression-testing",
    "security-audit",
    "performance-optimization",
    "code-review",
    "context-recovery",
    "release-validation",
}
REQUIRED_AGENTS = {
    "implementation_engineer",
    "qa_regression_engineer",
    "security_auditor",
    "performance_engineer",
    "code_reviewer",
}
ERRORS: list[str] = []


def require(condition: bool, message: str) -> None:
    if not condition:
        ERRORS.append(message)


def check_instruction_entry_points() -> None:
    agents = ROOT / "AGENTS.md"
    gemini = ROOT / "GEMINI.md"
    claude = ROOT / "CLAUDE.md"
    require(agents.is_file(), "AGENTS.md is missing")
    require(gemini.is_file(), "GEMINI.md is missing")
    require(claude.is_file(), "CLAUDE.md is missing")
    if agents.exists():
        text = agents.read_text(encoding="utf-8")
        require(len(text.splitlines()) <= 150, "AGENTS.md exceeds the 150-line target")
        require("docs/engineering/quota-policy.md" in text, "AGENTS.md must prominently link the quota policy")
        require("NEVER consume weekly tokens" not in text, "stale five-hour-only quota rule remains in AGENTS.md")
    if gemini.exists():
        require("@./AGENTS.md" in gemini.read_text(encoding="utf-8"), "GEMINI.md must import shared AGENTS.md")
    if claude.exists():
        text = claude.read_text(encoding="utf-8")
        require("AGENTS.md" in text and "docs/engineering/INDEX.md" in text, "CLAUDE.md must point to shared instructions and index")


def check_toml(path: Path) -> dict | None:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        ERRORS.append(f"{path.relative_to(ROOT)}: invalid TOML: {error}")
        return None


def check_codex_config() -> None:
    config_path = ROOT / ".codex" / "config.toml"
    config = check_toml(config_path)
    if config is not None:
        require(config.get("agents", {}).get("max_concurrent_threads_per_session") == 2,
                "Codex agent concurrency should remain capped at 2")
        require(config.get("hooks", {}).get("SessionStart"), "Codex SessionStart checkpoint hook is missing")
    for name in REQUIRED_AGENTS:
        path = ROOT / ".codex" / "agents" / f"{name}.toml"
        data = check_toml(path)
        if data is None:
            continue
        for key in ("name", "description", "developer_instructions"):
            require(bool(data.get(key)), f"{path.relative_to(ROOT)} is missing {key}")
        require(data.get("name") == name, f"{path.relative_to(ROOT)} name does not match role")


def check_skills() -> None:
    for name in REQUIRED_SKILLS:
        path = ROOT / ".agents" / "skills" / name / "SKILL.md"
        require(path.is_file(), f"missing skill {name}/SKILL.md")
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        frontmatter = re.match(r"\A---\s*\n(.*?)\n---\s*\n", text, re.S)
        require(frontmatter is not None, f"{path.relative_to(ROOT)} has invalid/missing frontmatter")
        if frontmatter:
            metadata = dict(
                line.split(":", 1) for line in frontmatter.group(1).splitlines()
                if ":" in line
            )
            require(metadata.get("name", "").strip() == name, f"{name}: manifest name mismatch")
            require(bool(metadata.get("description", "").strip()), f"{name}: description missing")
        lowered = text.lower()
        require("use " in lowered, f"{name}: triggering/workflow guidance missing")
        require(
            "completion criteria" in lowered or "done means" in lowered,
            f"{name}: completion criteria missing",
        )


def check_state_and_links() -> None:
    state_path = ROOT / "docs" / "loop-engineering" / "PHASE-20-EXECUTION-STATE.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
        require(state.get("phase") == "20", "Phase 20 state has wrong phase id")
        require(isinstance(state.get("requirements"), dict), "Phase 20 state has no requirements object")
    except (OSError, ValueError) as error:
        ERRORS.append(f"Phase 20 state invalid: {error}")

    markdown_files = [
        ROOT / "AGENTS.md", ROOT / "GEMINI.md", ROOT / "CLAUDE.md", ROOT / "PLANS.md",
        *((ROOT / "docs" / "engineering").glob("*.md")),
        *((ROOT / ".agents" / "skills").glob("*/SKILL.md")),
    ]
    link_pattern = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
    for source in markdown_files:
        if not source.exists():
            continue
        for target in link_pattern.findall(source.read_text(encoding="utf-8")):
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
                continue
            clean = target.split("#", 1)[0].split(":", 1)[0]
            if clean:
                require((source.parent / clean).resolve().exists(),
                        f"broken local link in {source.relative_to(ROOT)}: {target}")


def main() -> int:
    check_instruction_entry_points()
    check_codex_config()
    check_skills()
    check_state_and_links()
    if ERRORS:
        for error in ERRORS:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"Agent infrastructure validation failed ({len(ERRORS)} errors).", file=sys.stderr)
        return 1
    print(
        f"Agent infrastructure validated: 8 skills, 5 Codex roles, config/hooks, "
        "entry points, Phase 20 JSON and local Markdown links."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
