"""Run unit and integration suites separately under a finite process bound."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TIMEOUT_SECONDS = 90
SUITES = (("unit", "tests/unit"), ("integration", "tests/integration"))


def terminate_tree(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (OSError, ProcessLookupError):
            process.kill()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def print_log(label: str, stream_name: str, path: Path) -> None:
    content = path.read_text(encoding="utf-8", errors="replace")
    if content:
        print(f"--- {label} {stream_name} ---")
        print(content, end="" if content.endswith("\n") else "\n")


def run_suite(name: str, target: str, work: Path) -> bool:
    command = [sys.executable, "-m", "pytest", target, "-v", "-p", "no:cacheprovider"]
    env = os.environ.copy()
    # Apply only to child test processes so ambient .env values cannot trigger
    # optional provider/search requests in this offline regression workflow.
    env.update(
        AI_ENRICHMENT_ENABLED="false",
        GEMINI_ENRICHMENT_ENABLED="false",
        GROQ_ENRICHMENT_ENABLED="false",
        TAVILY_SEARCH_ENABLED="false",
    )
    stdout_path = work / f"{name}.stdout.txt"
    stderr_path = work / f"{name}.stderr.txt"
    started = time.monotonic()
    print(f"=== {name}: {' '.join(command)} (timeout {TIMEOUT_SECONDS}s) ===", flush=True)
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        options: dict = {
            "cwd": ROOT,
            "env": env,
            "stdout": stdout,
            "stderr": stderr,
        }
        if os.name == "nt":
            options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            options["start_new_session"] = True
        process = subprocess.Popen(command, **options)
        try:
            exit_code = process.wait(timeout=TIMEOUT_SECONDS)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
            terminate_tree(process)
            exit_code = process.returncode
    elapsed = time.monotonic() - started
    print_log(name, "stdout", stdout_path)
    print_log(name, "stderr", stderr_path)
    if timed_out:
        print(f"=== {name}: TIMEOUT after {elapsed:.2f}s; process tree terminated ===")
        return False
    print(f"=== {name}: exit {exit_code}, elapsed {elapsed:.2f}s ===")
    return exit_code == 0


def main() -> int:
    passed = True
    with tempfile.TemporaryDirectory(prefix="staytuned-regression-") as temp_dir:
        work = Path(temp_dir)
        for name, target in SUITES:
            if not run_suite(name, target, work):
                passed = False
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
