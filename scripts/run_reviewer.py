"""Run an independent Engineering Reviewer CLI (GitHub Copilot or Antigravity)
on a bridge Work Package, read-only, and report what happened.

ESR-0061 WP1c (R8), per EIP-ESR0061-001 Section 7.2. Usage:

    python scripts/run_reviewer.py --tool antigravity --session ESR-0061 \
        --wp WP1c --prompt-file review.txt [--level high] [--resume "text"]
    python scripts/run_reviewer.py --check-settings
    python scripts/run_reviewer.py --install-settings

The reviewer records its own verdict with `aiems_bridge.py return-findings`;
this script never writes findings. It:

* appends the standard TOOL RULES block for the tool to the prompt, writes
  the full prompt to `.aiems-exchange/reviews/` (git-ignored), and passes the
  CLI only a fixed instruction to read that file - so no prompt text ever
  reaches a Windows `cmd.exe` command line (Copilot is a `.cmd` shim there);
* runs Copilot with narrowly scoped read-only `--allow-tool` rules (ESR-0060's
  `shell(git:*)`/`shell(python:*)` also allowed `git push` and `python -c`),
  with OpenAI's model named in `COPILOT_MODEL`, and Antigravity headless with
  Gemini 4 Carbon (`ANTIGRAVITY_MODELS`) - never a Claude model, so the review
  stays independent of the Engineering Implementer;
* lets one reviewer run at a time, and counts a run a success when a new
  `sender: reviewer` transcript entry appeared, whatever its output quotes;
* otherwise says why: either tool's quota failure, a withdrawn Copilot model,
  or Antigravity's refused-tool abort, naming the refused command so a
  `--resume` is one step.

Exit codes: 0 verdict recorded; 2 usage or settings problem, or another run in
progress; 3 quota exhausted; 4 tool refused (run aborted); 5 finished, or timed
out, without a verdict.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

REPO_ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST_PATH = REPO_ROOT / "scripts" / "reviewer" / "antigravity_allowlist.json"
ANTIGRAVITY_SETTINGS = Path.home() / ".gemini" / "antigravity-cli" / "settings.json"
ANTIGRAVITY_BRAIN = Path.home() / ".gemini" / "antigravity-cli" / "brain"
REVIEWS_DIR = REPO_ROOT / ".aiems-exchange" / "reviews"
TRANSCRIPT_DIR = REPO_ROOT / ".aiems-exchange" / "transcript"

# Gemini 4 Carbon is the tier Google describes as its deepest - a second reviewer
# is there to catch what the first missed (EIP-ESR0063-001 D-1). The level is part
# of the model name, so no separate --effort flag is passed. Medium is the default
# (EIP-ESR0063-005 D-4): four reviews at high used up the account's allowance. All
# Gemini 4 models share that allowance, so medium makes it last longer; it is not a
# fallback once it has run out. A closed choice, never a free model name: never a
# Claude or orchestrator model.
ANTIGRAVITY_MODELS = {"medium": "gemini-4-carbon-medium", "high": "gemini-4-carbon-high"}
DEFAULT_LEVEL = "medium"
RUN_TIMEOUT_SECONDS = 45 * 60

EXIT_OK, EXIT_USAGE, EXIT_QUOTA, EXIT_REFUSED, EXIT_NO_VERDICT = 0, 2, 3, 4, 5

# Copilot reviews with its account's default model unless told otherwise, and
# that default was Claude Sonnet 5.5 (found 22 December 2026): a Claude model
# reviewing the Claude Engineering Implementer is not independent. So the model
# is always named, and is OpenAI's (EIP-ESR0063-011 D-1) - never "auto", which
# could pick a Claude model. If GitHub withdraws it, Copilot says so and the
# run stops with EXIT_USAGE; change this constant to a model the account offers.
COPILOT_MODEL = "gpt-5.3-codex"
MODEL_UNAVAILABLE_MARKER = "is not available"

COPILOT_ALLOWED_TOOLS = (
    "shell(git log:*)",
    "shell(git show:*)",
    "shell(git diff:*)",
    "shell(git status:*)",
    "shell(git grep:*)",
    "shell(git ls-files:*)",
    "shell(git rev-parse:*)",
    "shell(git cat-file:*)",
    "shell(python -m pytest:*)",
    "shell(python -m ruff check:*)",
    "shell(python scripts/validate_repository.py)",
    "shell(python scripts/aiems_bridge.py return-findings:*)",
)

# Looked for only when no verdict was recorded: a review may quote any of these
# (EBG-0196). Either Antigravity phrase is enough.
QUOTA_MARKERS = {
    "copilot": ("exceeded your monthly quota",),
    "antigravity": ("resource_exhausted", "individual quota reached"),
}
REFUSED_MARKER = "auto-denied"
REFUSAL_BANNER = "jetski: no output produced"

TOOL_RULES = {
    "antigravity": """
TOOL RULES (any other tool use is refused and aborts your whole run, losing your work):
- Read files with your file-viewing tool (preferred), or cat FILE.
- Allowed shell commands: git log|show|diff|status|rev-parse|ls-files|grep|cat-file with arguments
  (no = signs, no option starting --ou, no -O); cat FILE; grep with options and a single-word or
  double-quoted pattern on files; ls; head -n N FILE; tail -n N FILE; wc FILE. Any git, cat or grep
  command may be followed by up to two read-only filters: grep, head -n N, tail -n N, wc.
  Plus python -m pytest -q (paths only), python scripts/validate_repository.py,
  python -m ruff check (paths only), and the return-findings command below.
- Never: python -c, other pipes, redirects (>), ;, &, $ or backticks. Do not create, edit or delete any file.
""",
    "copilot": """
TOOL RULES: you may read files and run only read-only git (log, show, diff, status, grep, ls-files,
rev-parse, cat-file), python -m pytest, python -m ruff check, python scripts/validate_repository.py
and the return-findings command below. Do not create, edit or delete any file.
COMMAND FORM (anything else is refused, and a refused run records no verdict): one plain command at
a time, in the repository root, which is already the working directory. Put the git subcommand
directly after git, with no global options such as -C or --no-pager. Never cd, ;, &&, pipes (|),
redirections (>, 2>&1) or environment-variable prefixes. python scripts/validate_repository.py takes
no arguments. If a command is refused, try a plainer form of it before giving up.
""",
}

VERDICT_RULES = """
- Record your verdict exactly once with:
  python scripts/aiems_bridge.py return-findings {session} {wp} --message "<full verdict and findings>"
  The message must be wrapped in double quotes and must NOT contain any of these characters:
  double quote, backtick, dollar, semicolon, ampersand, pipe, less-than, greater-than.
- Do not post any test or placeholder entry. Then print the same verdict as your final answer.
"""


def compose_prompt(tool: str, session: str, wp: str, prompt: str) -> str:
    return prompt.rstrip() + "\n" + TOOL_RULES[tool] + VERDICT_RULES.format(session=session, wp=wp)


def launcher_instruction(prompt_path: Path) -> str:
    """A fixed, shell-safe instruction: letters, digits, spaces, slashes,
    dots, hyphens and underscores only."""

    rel = prompt_path.relative_to(REPO_ROOT).as_posix()
    if not re.fullmatch(r"[A-Za-z0-9_./ -]+", rel):
        raise ValueError(f"unsafe prompt path: {rel}")
    return f"Read the file {rel} in full and follow its instructions exactly"


def build_command(tool: str, instruction: str, resume: str | None, level: str = DEFAULT_LEVEL) -> list[str]:
    if tool == "copilot":
        command = ["copilot", "-p", instruction, "-s"]
        for rule in COPILOT_ALLOWED_TOOLS:
            command += ["--allow-tool", rule]
        return command + ["--deny-tool", "write", "--model", COPILOT_MODEL]
    command = ["agy"]
    if resume is not None:
        command.append("-c")
    return command + ["-p", instruction, "--model", ANTIGRAVITY_MODELS[level], "--print-timeout", "40m"]


def load_allowlist(repo_root: Path = REPO_ROOT) -> list[str]:
    data = json.loads(ALLOWLIST_PATH.read_text(encoding="utf-8"))
    root = repo_root.as_posix()
    return [rule.replace("{repo_root}", root) for rule in data["permissions"]["allow"]]


def command_allowed(rules: list[str], command: str) -> bool:
    """Approximate Antigravity's matcher for `command(regex:...)` rules, for
    tests. The live matcher may use a different regex engine, so the rules
    avoid look-around and back-references."""

    for rule in rules:
        match = re.fullmatch(r"command\(regex:(.*)\)", rule)
        if match and re.fullmatch(match.group(1), command):
            return True
    return False


def check_settings() -> list[str]:
    """Return the allow-list rules missing from the live settings file."""

    if not ANTIGRAVITY_SETTINGS.exists():
        return load_allowlist()
    live = json.loads(ANTIGRAVITY_SETTINGS.read_text(encoding="utf-8"))
    current = set(live.get("permissions", {}).get("allow", []))
    return [rule for rule in load_allowlist() if rule not in current]


def install_settings() -> int:
    """Merge the allow-list into the live settings. Never adds deny rules, so
    the Programme Sponsor's interactive use is unaffected."""

    live = json.loads(ANTIGRAVITY_SETTINGS.read_text(encoding="utf-8")) if ANTIGRAVITY_SETTINGS.exists() else {}
    allow = live.setdefault("permissions", {}).setdefault("allow", [])
    added = [rule for rule in load_allowlist() if rule not in allow]
    allow.extend(added)
    ANTIGRAVITY_SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    ANTIGRAVITY_SETTINGS.write_text(json.dumps(live, indent=2) + "\n", encoding="utf-8")
    return len(added)


def reviewer_entries(session: str, wp: str) -> list[str]:
    """Every reviewer entry in the transcript, oldest first. A run's own verdict
    is what comes after the entries counted before it started: timestamps have
    whole seconds, so they cannot tell two quick runs apart (EBG-0196)."""

    path = TRANSCRIPT_DIR / f"{session}-{wp}.md"
    if not path.exists():
        return []
    blocks = path.read_text(encoding="utf-8", errors="replace").split("\n===\n")
    return [
        block.split("\n---\n", 1)[-1].strip()
        for block in blocks
        if re.search(r"^sender: reviewer$", block.split("\n---\n", 1)[0], re.MULTILINE)
    ]


class ReviewerBusyError(RuntimeError):
    """Another reviewer run holds the lock."""


@contextmanager
def reviewer_lock() -> Iterator[None]:
    """One reviewer at a time, so no run can claim another's verdict. An
    operating-system lock: it is released when the process ends, however it
    ends, so a killed run never leaves it behind."""

    REVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    with (REVIEWS_DIR / "reviewer.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            if sys.platform == "win32":
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ReviewerBusyError from error
        try:
            yield
        finally:
            handle.seek(0)
            if sys.platform == "win32":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def _step_time(step: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(str(step.get("created_at")))
    except ValueError:
        return None


def last_refused_command(since: datetime | None = None, brain: Path | None = None) -> str | None:
    """Best effort: the command Antigravity refused during this run.

    Only steps at or after `since` count: a resumed conversation still holds
    the previous run's refusal, which was reported again by mistake on first
    use (ESR-0061). The refusal itself is not always logged before the run
    aborts, so the last command attempted in this run is reported instead,
    marked as such."""

    brain = brain or ANTIGRAVITY_BRAIN
    if not brain.exists():
        return None
    conversations = sorted((p for p in brain.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime)
    if not conversations:
        return None
    log = conversations[-1] / ".system_generated" / "logs" / "transcript.jsonl"
    if not log.exists():
        return None
    refused = attempted = None
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            step = json.loads(line)
        except json.JSONDecodeError:
            continue
        when = _step_time(step)
        if since is not None and (when is None or when < since):
            continue
        found = re.search(r'permission check failed for command "(.*?)": ', str(step.get("error") or ""), re.DOTALL)
        if found:
            refused = found.group(1)
        for call in step.get("tool_calls") or []:
            command = (call.get("args") or {}).get("CommandLine")
            if command:
                attempted = str(command).strip('"')
    if refused is not None:
        return refused
    return f"{attempted} (last command attempted; the refusal itself was not logged)" if attempted else None


def _as_text(stream: str | bytes | None) -> str:
    """A timed-out run can hand back bytes, or nothing, even in text mode."""

    if stream is None:
        return ""
    return stream.decode("utf-8", errors="replace") if isinstance(stream, bytes) else stream


def run_review(
    tool: str, session: str, wp: str, prompt: str, resume: str | None, level: str = DEFAULT_LEVEL
) -> int:
    try:
        with reviewer_lock():
            return _run_review(tool, session, wp, prompt, resume, level)
    except ReviewerBusyError:
        print("Another reviewer run is in progress. Run reviewers one after the other.")
        return EXIT_USAGE


def _run_review(tool: str, session: str, wp: str, prompt: str, resume: str | None, level: str) -> int:
    now = datetime.now(UTC)
    # Antigravity's own log steps are compared with the start to whole seconds.
    started = now.replace(microsecond=0)
    name = f"{session}-{wp}-{now.strftime('%Y%m%dT%H%M%S%fZ')}-{tool}-{os.getpid()}"
    prompt_path = REVIEWS_DIR / f"{name}-prompt.md"
    output_path = REVIEWS_DIR / f"{name}-output.txt"
    body = resume if resume is not None else compose_prompt(tool, session, wp, prompt)
    prompt_path.write_text(body, encoding="utf-8")

    command = build_command(tool, launcher_instruction(prompt_path), resume, level)
    executable = shutil.which(command[0])
    if executable is None:
        print(f"{command[0]}: not found on PATH")
        return EXIT_USAGE
    already_recorded = len(reviewer_entries(session, wp))
    timed_out = False
    try:
        completed = subprocess.run(
            [executable, *command[1:]],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=RUN_TIMEOUT_SECONDS,
            check=False,
        )
        output = _as_text(completed.stdout) + _as_text(completed.stderr)
    except subprocess.TimeoutExpired as error:
        timed_out = True
        output = _as_text(error.stdout) + _as_text(error.stderr)
    output_path.write_text(output, encoding="utf-8")
    print(f"Output saved to {output_path.relative_to(REPO_ROOT)}")

    # A recorded verdict is the success, whatever the output quotes (EBG-0196).
    new_entries = reviewer_entries(session, wp)[already_recorded:]
    if new_entries:
        if timed_out:
            print(f"Warning: {tool} recorded a verdict but then ran past the time limit.")
        elif output.lstrip().startswith(REFUSAL_BANNER):
            print(f"Warning: {tool} recorded a verdict but was then stopped on a refused tool.")
        print(f"Verdict recorded by {tool}:\n" + new_entries[-1][:2000])
        return EXIT_OK

    if timed_out:
        print(f"{tool} ran past the time limit without recording a verdict.")
        return EXIT_NO_VERDICT
    # Copilot's answer to a withdrawn model, on either stream (EIP-ESR0063-011 C2).
    if tool == "copilot" and f'Model "{COPILOT_MODEL}" {MODEL_UNAVAILABLE_MARKER}' in output:
        print(f'copilot: the review model "{COPILOT_MODEL}" is not available to this account.')
        print("Change COPILOT_MODEL in scripts/run_reviewer.py to a model the account offers - never a Claude model.")
        return EXIT_USAGE
    if any(marker in output.lower() for marker in QUOTA_MARKERS[tool]):
        print(f"{tool}: quota exhausted - no verdict recorded.")
        return EXIT_QUOTA
    if REFUSED_MARKER in output:
        refused = last_refused_command(since=started) if tool == "antigravity" else None
        print("Reviewer run aborted on a refused tool" + (f": {refused}" if refused else "."))
        print("If the command is read-only and safe, extend the allow-list deliberately, then --resume.")
        return EXIT_REFUSED
    print(f"{tool} finished without recording a verdict in the transcript.")
    return EXIT_NO_VERDICT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tool", choices=("copilot", "antigravity"))
    parser.add_argument("--session")
    parser.add_argument("--wp")
    parser.add_argument("--prompt-file", type=Path)
    parser.add_argument("--resume", help="Continue the last Antigravity conversation with this message")
    parser.add_argument(
        "--level",
        choices=tuple(ANTIGRAVITY_MODELS),
        help=f"Antigravity's reasoning level (default {DEFAULT_LEVEL}; high for a High-risk review)",
    )
    parser.add_argument("--check-settings", action="store_true")
    parser.add_argument("--install-settings", action="store_true")
    args = parser.parse_args(argv)

    if args.check_settings:
        missing = check_settings()
        for rule in missing:
            print(f"missing: {rule}")
        print("Antigravity settings match the allow-list." if not missing else f"{len(missing)} rule(s) missing.")
        return EXIT_OK if not missing else EXIT_USAGE
    if args.install_settings:
        print(f"Added {install_settings()} rule(s) to {ANTIGRAVITY_SETTINGS}.")
        return EXIT_OK

    if not (args.tool and args.session and args.wp):
        parser.error("--tool, --session and --wp are required for a review run")
    if args.resume is not None and args.tool != "antigravity":
        parser.error("--resume is only supported for Antigravity")
    if args.level is not None and args.tool != "antigravity":
        parser.error("--level is only supported for Antigravity")
    if args.resume is None and args.prompt_file is None:
        parser.error("--prompt-file is required unless --resume is given")
    prompt = args.prompt_file.read_text(encoding="utf-8") if args.prompt_file else ""
    return run_review(args.tool, args.session, args.wp, prompt, args.resume, args.level or DEFAULT_LEVEL)


if __name__ == "__main__":
    sys.exit(main())
