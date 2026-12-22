"""Tests for scripts/run_reviewer.py (ESR-0061 WP1c, R8)."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts import run_reviewer

ALLOWED = [
    "git log --oneline -1",
    "git show --stat 23e95bd",
    "git diff e153874 1978070 -- aiems/governance/playbooks/PBK-0001_AI_ENGINEERING_PLAYBOOK.md",
    'git show 1978070:aiems/x.md | grep "REG-0001 | Register"',
    'git grep -n -i "current accepted repository baseline" -- "*.md" | grep -v -E "PST-0001|History" | wc -l',
    "git ls-files src/ jarvis/",
    'cat aiems/x.md | grep -A 10 "6.6 JRM"',
    'grep -n "JRM" aiems/governance/reviews/x.md',
    "head -n 20 scripts/run_reviewer.py",
    "wc -l scripts/run_reviewer.py",
    "git show 7f1fa93:scripts/validate_repository.py | grep -iE 'def parse_register_rows|Status' -B 2 -A 5",
    "grep -n 'x' aiems/governance/reviews/x.md",
    "git log -1 7f1fa93",
    "python -m pytest -q",
    "python -m pytest -q scripts/tests",
    "python -m ruff check scripts",
    "python scripts/validate_repository.py",
    'python scripts/aiems_bridge.py return-findings ESR-0061 WP1c --message "Pass. No findings."',
]

REFUSED = [
    "git clean -fdx",
    "git reset --hard",
    "git add .",
    "git commit -m x",
    "git push",
    "git branch evil",
    "git checkout main",
    "git diff --output x.patch a b",
    "git log --output=x",
    "git grep -Ovim x",
    "git grep -O vim x",
    "python -m ruff check --fix",
    "python -m ruff check . --fix",
    "python -m pytest --junitxml x.xml",
    "python -m pytest -p evil",
    'python -c "print(1)"',
    "cat a.md > b.md",
    "git log; rm x",
    "git log && rm x",
    "grep x a | sh",
    "git show x | wc -l | sh",
    'python scripts/aiems_bridge.py return-findings ESR-0061 WP1c --message "ok"; rm x',
    "python scripts/aiems_bridge.py submit-response ESR-0061 WP1c --message x",
    "rm -rf scripts",
    "git log -1 --format=%B 7f1fa93",
    "cat a | grep 'x' -A 3 > b",
    "git show x | grep y -A 2 | sh",
]


@pytest.fixture(scope="module")
def rules():
    return run_reviewer.load_allowlist()


@pytest.mark.parametrize("command", ALLOWED)
def test_allowlist_permits_read_only_review_commands(rules, command):
    assert run_reviewer.command_allowed(rules, command)


@pytest.mark.parametrize("command", REFUSED)
def test_allowlist_refuses_writing_pushing_or_arbitrary_code(rules, command):
    assert not run_reviewer.command_allowed(rules, command)


def test_allowlist_has_no_deny_rules_and_scopes_reads_to_the_repository(rules):
    data = json.loads(run_reviewer.ALLOWLIST_PATH.read_text(encoding="utf-8"))
    assert set(data["permissions"]) == {"allow"}
    assert [r for r in rules if r.startswith("read_file(")] == [f"read_file({run_reviewer.REPO_ROOT.as_posix()})"]


def test_launcher_instruction_is_shell_safe():
    path = run_reviewer.REVIEWS_DIR / "ESR-0061-WP1c-20261006T100000Z-prompt.md"
    instruction = run_reviewer.launcher_instruction(path)
    assert not set(instruction) & set("\"'`$;&|<>%^")
    assert ".aiems-exchange/reviews/ESR-0061-WP1c-20261006T100000Z-prompt.md" in instruction


@pytest.mark.parametrize("level", sorted(run_reviewer.ANTIGRAVITY_MODELS))
def test_build_command_for_antigravity_uses_a_gemini_model_never_claude(level):
    command = run_reviewer.build_command("antigravity", "Read the file x", None, level)
    model = command[command.index("--model") + 1]
    assert model.startswith("gemini-") and model.endswith(f"-{level}")
    # Never a Claude model, and never an orchestrator, whose routing to other
    # models is not known (EIP-ESR0063-001 C1b).
    assert not any(word in model for word in ("claude", "opus", "sonnet", "orchestrator"))
    assert "-c" not in command


def test_antigravity_reviews_at_medium_unless_told_otherwise():
    command = run_reviewer.build_command("antigravity", "Read the file x", None)
    assert command[command.index("--model") + 1] == run_reviewer.ANTIGRAVITY_MODELS["medium"]


@pytest.mark.parametrize("arguments", [["--level", "claude-opus-5-5"], ["--level", "max"], ["--model", "x"]])
def test_the_level_is_a_closed_choice(arguments):
    with pytest.raises(SystemExit) as stopped:
        run_reviewer.main(["--tool", "antigravity", "--session", "S", "--wp", "W", "--prompt-file", "x", *arguments])
    assert stopped.value.code == 2


def test_the_level_is_refused_for_copilot():
    with pytest.raises(SystemExit) as stopped:
        run_reviewer.main(["--tool", "copilot", "--session", "S", "--wp", "W", "--prompt-file", "x", "--level", "high"])
    assert stopped.value.code == 2


def test_build_command_resume_continues_the_conversation():
    assert run_reviewer.build_command("antigravity", "Read the file x", "carry on")[:2] == ["agy", "-c"]


def test_build_command_for_copilot_is_narrowly_scoped():
    command = run_reviewer.build_command("copilot", "Read the file x", None)
    allowed = [command[i + 1] for i, part in enumerate(command) if part == "--allow-tool"]
    assert "shell(git:*)" not in allowed and "shell(python:*)" not in allowed
    assert command[command.index("--deny-tool") + 1] == "write"


def test_build_command_for_copilot_names_one_non_claude_model():
    # EIP-ESR0063-011 C3: Copilot's default model was Claude Sonnet 5.5.
    command = run_reviewer.build_command("copilot", "Read the file x", None)
    models = [command[i + 1] for i, part in enumerate(command) if part == "--model"]
    assert models == [run_reviewer.COPILOT_MODEL]
    model = models[0].lower()
    assert model.startswith("gpt-") and model != "auto"
    assert not any(name in model for name in ("claude", "opus", "sonnet", "haiku"))


def test_compose_prompt_appends_tool_rules_and_the_verdict_command():
    text = run_reviewer.compose_prompt("antigravity", "ESR-0061", "WP1c", "Review this.")
    assert text.startswith("Review this.")
    assert "Never: python -c" in text
    assert "return-findings ESR-0061 WP1c" in text


def _patch_run(monkeypatch, tmp_path, output: str, transcript: str | None = None, stderr: str = "", timeout=None):
    monkeypatch.setattr(run_reviewer, "REVIEWS_DIR", tmp_path / ".aiems-exchange/reviews")
    monkeypatch.setattr(run_reviewer, "TRANSCRIPT_DIR", tmp_path / ".aiems-exchange/transcript")
    monkeypatch.setattr(run_reviewer, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(run_reviewer, "ANTIGRAVITY_BRAIN", tmp_path / "brain")
    monkeypatch.setattr(run_reviewer.shutil, "which", lambda name: f"/bin/{name}")
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        if transcript is not None:
            tdir = tmp_path / ".aiems-exchange/transcript"
            tdir.mkdir(parents=True, exist_ok=True)
            with (tdir / "ESR-0061-WP1c.md").open("a", encoding="utf-8") as handle:
                handle.write(transcript)
        if timeout is not None:
            raise subprocess.TimeoutExpired(command, 1, output=timeout[0], stderr=timeout[1])
        return subprocess.CompletedProcess(command, 0, stdout=output, stderr=stderr)

    monkeypatch.setattr(run_reviewer.subprocess, "run", fake_run)
    return calls


def _reviewer_block(verdict: str) -> str:
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"\n===\nsession: ESR-0061\nsender: reviewer\ntimestamp: {now}\n---\n{verdict}\n"


def test_run_review_reports_a_recorded_verdict(monkeypatch, tmp_path):
    calls = _patch_run(monkeypatch, tmp_path, "done", transcript=_reviewer_block("Verdict: Pass."))
    assert run_reviewer.run_review("antigravity", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_OK
    command, kwargs = calls[0]
    assert kwargs["stdin"] is subprocess.DEVNULL and "shell" not in kwargs
    assert "Review." not in " ".join(command)  # the prompt travels in a file, not on the command line


def test_run_review_detects_copilot_quota(monkeypatch, tmp_path):
    _patch_run(monkeypatch, tmp_path, "You have exceeded your monthly quota (Request ID: x)")
    assert run_reviewer.run_review("copilot", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_QUOTA


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_a_withdrawn_copilot_model_stops_with_a_plain_message(monkeypatch, tmp_path, capsys, stream):
    answer = f'Execution failed: Model "{run_reviewer.COPILOT_MODEL}" is not available.'
    if stream == "stdout":
        _patch_run(monkeypatch, tmp_path, answer)
    else:
        _patch_run(monkeypatch, tmp_path, "", stderr=answer)
    assert run_reviewer.run_review("copilot", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_USAGE
    assert "COPILOT_MODEL" in capsys.readouterr().out


def test_a_review_quoting_the_withdrawn_model_answer_still_counts(monkeypatch, tmp_path):
    answer = f'Execution failed: Model "{run_reviewer.COPILOT_MODEL}" is not available.'
    _patch_run(monkeypatch, tmp_path, answer, transcript=_reviewer_block("Verdict: Pass."))
    assert run_reviewer.run_review("copilot", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_OK


def test_run_review_detects_an_antigravity_refusal_and_names_the_command(monkeypatch, tmp_path, capsys):
    _patch_run(monkeypatch, tmp_path, 'jetski: no output produced - ... so it was auto-denied.')
    log = tmp_path / "brain/conv1/.system_generated/logs/transcript.jsonl"
    log.parent.mkdir(parents=True)
    error = 'permission check failed for command "git grep x | wc -l": user denied permission'
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    step = {"step_index": 3, "status": "ERROR", "error": error, "created_at": now}
    log.write_text(json.dumps(step) + "\n", encoding="utf-8")

    assert run_reviewer.run_review("antigravity", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_REFUSED
    assert "git grep x | wc -l" in capsys.readouterr().out


def test_run_review_reports_a_missing_verdict(monkeypatch, tmp_path):
    _patch_run(monkeypatch, tmp_path, "I reviewed it.")
    assert run_reviewer.run_review("antigravity", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_NO_VERDICT


# Real output, 8 December 2026 (EBG-0196; the error id removed).
ANTIGRAVITY_QUOTA_OUTPUT = (
    "error: Individual quota reached. Please upgrade your subscription to increase your limits. Resets in 4h9m50s.\n"
    'AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): Individual quota reached.",'
    '"status":"RESOURCE_EXHAUSTED","error_code":429,"code_kind":"http","retryable":true}\n'
)


@pytest.mark.parametrize(
    ("stdout", "stderr"),
    [
        (ANTIGRAVITY_QUOTA_OUTPUT, ""),
        ("", ANTIGRAVITY_QUOTA_OUTPUT),
        (ANTIGRAVITY_QUOTA_OUTPUT, "warning: something else"),  # both streams are searched
        ('{"status":"RESOURCE_EXHAUSTED"}', ""),  # either phrase alone is enough
        ("Individual quota reached.", ""),
    ],
)
def test_run_review_detects_antigravity_quota(monkeypatch, tmp_path, stdout, stderr):
    _patch_run(monkeypatch, tmp_path, stdout, stderr=stderr)
    assert run_reviewer.run_review("antigravity", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_QUOTA


@pytest.mark.parametrize("tool", ["copilot", "antigravity"])
def test_a_review_that_quotes_failure_phrases_is_still_a_success(monkeypatch, tmp_path, capsys, tool):
    """EBG-0196: reviews of this very script were reported as quota failures."""

    quoted = "It checks for exceeded your monthly quota, RESOURCE_EXHAUSTED and auto-denied."
    _patch_run(monkeypatch, tmp_path, quoted, transcript=_reviewer_block("Verdict: Pass."))
    assert run_reviewer.run_review(tool, "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_OK
    out = capsys.readouterr().out
    assert f"Verdict recorded by {tool}" in out and "Warning" not in out


def test_a_refusal_after_the_verdict_is_a_warning(monkeypatch, tmp_path, capsys):
    refusal = "jetski: no output produced - ... so it was auto-denied."
    _patch_run(monkeypatch, tmp_path, refusal, transcript=_reviewer_block("Verdict: Pass."))
    assert run_reviewer.run_review("antigravity", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_OK
    assert "Warning: antigravity recorded a verdict but was then stopped" in capsys.readouterr().out


def test_an_earlier_verdict_in_the_same_second_is_not_claimed(monkeypatch, tmp_path):
    _patch_run(monkeypatch, tmp_path, "done", transcript=_reviewer_block("Verdict: Pass."))
    assert run_reviewer.run_review("copilot", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_OK
    _patch_run(monkeypatch, tmp_path, ANTIGRAVITY_QUOTA_OUTPUT)
    assert run_reviewer.run_review("antigravity", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_QUOTA


def test_only_the_header_names_the_sender(monkeypatch, tmp_path):
    monkeypatch.setattr(run_reviewer, "TRANSCRIPT_DIR", tmp_path)
    (tmp_path / "ESR-0061-WP1c.md").write_text(
        "\n===\nsender: claude\n---\nlooks for\nsender: reviewer\n"
        "\n===\nsender: reviewer\n---\nVerdict: Pass.\n",
        encoding="utf-8",
    )
    assert run_reviewer.reviewer_entries("ESR-0061", "WP1c") == ["Verdict: Pass."]


@pytest.mark.parametrize("partial", [(None, None), (b"partial \xff", None), ("partial", b"x")])
def test_a_timeout_is_reported_not_raised(monkeypatch, tmp_path, capsys, partial):
    _patch_run(monkeypatch, tmp_path, "", timeout=partial)
    assert run_reviewer.run_review("antigravity", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_NO_VERDICT
    assert "past the time limit" in capsys.readouterr().out


def test_a_verdict_recorded_just_before_a_timeout_counts(monkeypatch, tmp_path, capsys):
    _patch_run(monkeypatch, tmp_path, "", transcript=_reviewer_block("Verdict: Pass."), timeout=(None, None))
    assert run_reviewer.run_review("antigravity", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_OK
    assert "Warning" in capsys.readouterr().out


def test_a_second_run_is_refused_while_one_is_in_progress(monkeypatch, tmp_path, capsys):
    calls = _patch_run(monkeypatch, tmp_path, "done", transcript=_reviewer_block("Verdict: Pass."))
    with run_reviewer.reviewer_lock():
        result = run_reviewer.run_review("copilot", "ESR-0061", "WP1c", "Review.", None)
    assert result == run_reviewer.EXIT_USAGE and calls == []
    assert "in progress" in capsys.readouterr().out
    # Released afterwards.
    assert run_reviewer.run_review("copilot", "ESR-0061", "WP1c", "Review.", None) == run_reviewer.EXIT_OK


def test_a_killed_run_leaves_no_lock_behind(monkeypatch, tmp_path):
    _patch_run(monkeypatch, tmp_path, "")
    code = (
        "import pathlib, sys, time\n"
        "from scripts import run_reviewer\n"
        "run_reviewer.REVIEWS_DIR = pathlib.Path(sys.argv[1])\n"
        "with run_reviewer.reviewer_lock():\n"
        "    print('held', flush=True)\n"
        "    time.sleep(60)\n"
    )
    root = Path(__file__).resolve().parents[2]
    holder = subprocess.Popen(
        [sys.executable, "-c", code, str(run_reviewer.REVIEWS_DIR)], cwd=root, stdout=subprocess.PIPE, text=True
    )
    try:
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(run_reviewer.ReviewerBusyError), run_reviewer.reviewer_lock():
            pass
    finally:
        holder.kill()
        holder.wait()
        holder.stdout.close()
    # Windows releases a killed process's lock a moment after it ends.
    deadline = time.monotonic() + 10
    while True:
        try:
            with run_reviewer.reviewer_lock():
                break
        except run_reviewer.ReviewerBusyError:
            assert time.monotonic() < deadline, "the lock outlived the process that held it"
            time.sleep(0.05)


def test_two_runs_never_share_a_file_name(monkeypatch, tmp_path):
    """EBG-0170: names had only the second, so two quick runs overwrote each other."""

    _patch_run(monkeypatch, tmp_path, "done")
    for tool in ("copilot", "antigravity", "copilot"):
        run_reviewer.run_review(tool, "ESR-0061", "WP1c", "Review.", None)
    names = [p.name for p in run_reviewer.REVIEWS_DIR.glob("*-output.txt")]
    assert len(names) == 3 and sum("-copilot-" in name for name in names) == 2


def test_install_settings_merges_without_removing_or_denying(monkeypatch, tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"theme": "dark", "permissions": {"allow": ["mcp(x/*)"]}}), encoding="utf-8")
    monkeypatch.setattr(run_reviewer, "ANTIGRAVITY_SETTINGS", settings)

    added = run_reviewer.install_settings()

    data = json.loads(settings.read_text(encoding="utf-8"))
    assert data["theme"] == "dark" and "mcp(x/*)" in data["permissions"]["allow"]
    assert "deny" not in data["permissions"]
    assert added == len(run_reviewer.load_allowlist())
    assert run_reviewer.check_settings() == []


def test_refusal_report_ignores_a_previous_runs_refusal(tmp_path):
    """First use (ESR-0061): a resumed conversation still held the earlier
    refusal, and it was reported again instead of the new one."""

    log = tmp_path / "conv/.system_generated/logs/transcript.jsonl"
    log.parent.mkdir(parents=True)
    old = {"created_at": "2026-10-06T10:18:50Z", "status": "ERROR",
           "error": 'permission check failed for command "git log --format=%B x": user denied'}
    new_call = {"created_at": "2026-10-06T10:19:50Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "\"git show x | grep 'y' -B 2\""}}]}
    log.write_text(json.dumps(old) + "\n" + json.dumps(new_call) + "\n", encoding="utf-8")
    since = datetime(2026, 10, 6, 10, 19, 10, tzinfo=UTC)

    report = run_reviewer.last_refused_command(since=since, brain=tmp_path)

    assert "--format=%B" not in report
    assert report.startswith("git show x | grep 'y' -B 2") and "last command attempted" in report


def test_copilot_rules_name_the_accepted_command_form():
    """EBG-0178 (ESR-0062 WP2, R1): Copilot's narrow allow-list refuses compound
    or piped commands, and a run refused that way records no verdict, so its
    standing rules say which form is accepted."""

    rules = run_reviewer.TOOL_RULES["copilot"]
    flat = " ".join(rules.split())
    for phrase in ("one plain command at a time", "no global options such as -C", "Never cd, ;, &&, pipes", "takes no arguments"):
        assert phrase in flat

