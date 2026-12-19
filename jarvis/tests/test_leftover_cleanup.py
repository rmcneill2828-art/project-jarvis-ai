"""Tests for jarvis/interfaces/leftover_cleanup.py (ESR-0063 WP7,
EIP-ESR0063-007 F4 and Section 4.2, EBG-0202).

The rules that depend on Windows itself - a running program's folder cannot
be renamed, junctions, the real packaged backend - are also proven on a
Windows runner by scripts/smoke_windows_packaged.py (F6).
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

from jarvis.interfaces import leftover_cleanup as lc

LATER = time.time() + 2 * lc.MIN_AGE_SECONDS


@pytest.fixture(autouse=True)
def _no_program_running_from_test_folders(monkeypatch, request):
    """The process scan is tested on its own below; elsewhere it is quick and false."""

    if "process_scan" not in request.node.name:
        monkeypatch.setattr(lc, "in_use_by_a_program", lambda _path, _running=None: False)


def _leftover(root: Path, name: str = "_MEI123456", markers=lc.JARVIS_MARKERS) -> Path:
    folder = root / name
    folder.mkdir()
    for marker in markers:
        (folder / marker).mkdir()
        (folder / marker / "data.bin").write_bytes(b"x" * 1000)
    (folder / "base_library.zip").write_bytes(b"y" * 500)
    return folder


def test_an_old_jarvis_leftover_is_removed_and_counted(tmp_path):
    _leftover(tmp_path)

    result = lc.clean_leftovers(tmp_path, now=LATER)

    assert result == lc.CleanupResult(removed=1, bytes_freed=3500)
    assert list(tmp_path.iterdir()) == []


def test_another_voice_programs_folder_is_left_alone(tmp_path):
    """Copilot H1, Antigravity M1: one or two of the three is not JARVIS."""

    _leftover(tmp_path, "_MEI111", markers=("kokoro_onnx", "espeakng_loader"))
    _leftover(tmp_path, "_MEI222", markers=("faster_whisper",))
    _leftover(tmp_path, "_MEI333", markers=())

    assert lc.clean_leftovers(tmp_path, now=LATER).removed == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["_MEI111", "_MEI222", "_MEI333"]


def test_a_marker_that_is_a_file_not_a_folder_does_not_count(tmp_path):
    folder = _leftover(tmp_path, markers=("kokoro_onnx", "faster_whisper"))
    (folder / "espeakng_loader").write_text("not a folder", encoding="utf-8")

    assert lc.clean_leftovers(tmp_path, now=LATER).removed == 0


def test_a_folder_under_an_hour_old_is_left_alone(tmp_path):
    _leftover(tmp_path)

    assert lc.clean_leftovers(tmp_path, now=time.time()).removed == 0
    assert (tmp_path / "_MEI123456").exists()


def test_a_folder_created_recently_is_left_alone_even_if_changed_long_ago(tmp_path, monkeypatch):
    _leftover(tmp_path)
    now = time.time()
    monkeypatch.setattr(lc, "_created_and_modified", lambda _path: (now - 60, now - 3 * 3600))

    assert lc.clean_leftovers(tmp_path, now=now).removed == 0


def test_a_folder_changed_recently_is_left_alone_even_if_created_long_ago(tmp_path, monkeypatch):
    _leftover(tmp_path)
    now = time.time()
    monkeypatch.setattr(lc, "_created_and_modified", lambda _path: (now - 3 * 3600, now - 60))

    assert lc.clean_leftovers(tmp_path, now=now).removed == 0


@pytest.mark.parametrize(
    "name",
    ["_MEI", "_MEI12.34", "_MEI12 34", "x_MEI1234", "_MEI1234-old", "_MEI١٢٣", "_mei1234"],
)
def test_only_the_exact_name_pattern_is_considered(tmp_path, name):
    _leftover(tmp_path, name)

    assert lc.clean_leftovers(tmp_path, now=LATER).removed == 0
    assert (tmp_path / name).exists()


def test_folders_below_the_top_level_are_not_considered(tmp_path):
    nested = tmp_path / "SomeApp"
    nested.mkdir()
    _leftover(nested)

    assert lc.clean_leftovers(tmp_path, now=LATER).removed == 0
    assert (nested / "_MEI123456").exists()


def test_the_backends_own_folder_is_never_touched(tmp_path):
    own = _leftover(tmp_path)

    assert lc.clean_leftovers(tmp_path, now=LATER, own_dir=own).removed == 0
    assert own.exists()


def test_a_clean_up_interrupted_after_the_rename_is_finished_next_time(tmp_path):
    """Copilot H1: only the clean-up itself makes this name, so it is trusted."""

    half_done = tmp_path / "jarvis-old-_MEI98765"
    half_done.mkdir()
    (half_done / "rest.bin").write_bytes(b"z" * 10)

    result = lc.clean_leftovers(tmp_path, now=time.time())

    assert result == lc.CleanupResult(removed=1, bytes_freed=10)
    assert not half_done.exists()


@pytest.mark.parametrize("name", ["jarvis-old-", "jarvis-old-_MEI", "jarvis-old-other", "Jarvis-old-_MEI1"])
def test_other_renamed_looking_names_are_left_alone(tmp_path, name):
    (tmp_path / name).mkdir()

    assert lc.clean_leftovers(tmp_path, now=LATER).removed == 0
    assert (tmp_path / name).exists()


def test_an_existing_renamed_name_blocks_the_rename(tmp_path, monkeypatch):
    _leftover(tmp_path)
    renames = []
    monkeypatch.setattr(lc.os, "rename", lambda *args: renames.append(args))
    monkeypatch.setattr(lc.os.path, "lexists", lambda _path: True)

    lc.clean_leftovers(tmp_path, now=LATER)

    assert renames == []
    assert (tmp_path / "_MEI123456").exists()


def test_a_refused_rename_skips_the_folder(tmp_path, monkeypatch):
    """Rule 4: Windows refuses while a program still runs from the folder."""

    _leftover(tmp_path)

    def refuse(*_args):
        raise PermissionError("in use")

    monkeypatch.setattr(lc.os, "rename", refuse)

    assert lc.clean_leftovers(tmp_path, now=LATER).removed == 0
    assert (tmp_path / "_MEI123456").exists()


def test_a_failed_delete_is_skipped_and_finished_next_start(tmp_path, monkeypatch):
    _leftover(tmp_path)
    original = lc.shutil.rmtree

    def fail(_path, *args, **kwargs):
        raise PermissionError("locked file")

    monkeypatch.setattr(lc.shutil, "rmtree", fail)
    assert lc.clean_leftovers(tmp_path, now=LATER).removed == 0
    assert (tmp_path / "jarvis-old-_MEI123456").exists()

    monkeypatch.setattr(lc.shutil, "rmtree", original)
    assert lc.clean_leftovers(tmp_path, now=time.time()).removed == 1
    assert list(tmp_path.iterdir()) == []


def test_a_missing_temporary_folder_is_not_an_error(tmp_path):
    assert lc.clean_leftovers(tmp_path / "absent", now=LATER) == lc.CleanupResult()


def _make_dir_link(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def test_a_link_named_like_a_leftover_is_not_followed(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    target = _leftover(elsewhere, "precious")
    root = tmp_path / "temp"
    root.mkdir()
    _make_dir_link(root / "_MEI123456", target)
    _make_dir_link(root / "jarvis-old-_MEI777", target)

    assert lc.clean_leftovers(root, now=LATER).removed == 0
    assert (target / "kokoro_onnx" / "data.bin").exists()


def test_a_link_inside_a_leftover_is_removed_without_following_it(tmp_path):
    root = tmp_path / "temp"
    root.mkdir()
    folder = _leftover(root)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep", encoding="utf-8")
    _make_dir_link(folder / "link", outside)

    assert lc.clean_leftovers(root, now=LATER).removed == 1
    assert (outside / "keep.txt").exists()


def test_markers_that_are_links_do_not_count(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    root = tmp_path / "temp"
    root.mkdir()
    folder = _leftover(root, markers=("kokoro_onnx", "faster_whisper"))
    _make_dir_link(folder / "espeakng_loader", real)

    assert lc.clean_leftovers(root, now=LATER).removed == 0


@pytest.mark.skipif(sys.platform != "win32", reason="Windows refuses to rename a folder with an open file")
def test_a_folder_with_a_file_open_is_left_alone_on_windows(tmp_path, monkeypatch):
    folder = _leftover(tmp_path)
    monkeypatch.setattr(lc, "_created_and_modified", lambda _path: (0.0, 0.0))

    with open(folder / "kokoro_onnx" / "data.bin", "rb"):
        assert lc.clean_leftovers(tmp_path).removed == 0
    assert folder.exists()


def test_nothing_runs_from_source(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)

    assert lc.start_in_background() is None


def test_nothing_runs_on_macos_or_linux(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(lc.sys, "platform", "darwin")

    assert lc.start_in_background() is None


def test_the_temporary_folder_is_found_as_the_bootloader_finds_it(monkeypatch, tmp_path):
    monkeypatch.setenv("TMP", str(tmp_path / "tmp"))
    monkeypatch.setenv("TEMP", str(tmp_path / "temp"))
    assert lc.temp_root() == tmp_path / "tmp"

    monkeypatch.delenv("TMP")
    assert lc.temp_root() == tmp_path / "temp"


def test_the_log_names_a_count_and_size_never_a_path(tmp_path, caplog, monkeypatch):
    _leftover(tmp_path)
    monkeypatch.setattr(lc, "_created_and_modified", lambda _path: (0.0, 0.0))
    caplog.set_level("INFO", logger=lc.LOGGER.name)

    lc._run(tmp_path, None)

    assert "Removed 1 old JARVIS temporary folder(s)" in caplog.text
    assert str(tmp_path) not in caplog.text and "_MEI" not in caplog.text


def test_a_folder_a_program_runs_from_is_left_alone(tmp_path, monkeypatch):
    """Found building WP7: Windows lets a running program's folder be renamed."""

    _leftover(tmp_path)
    (tmp_path / "jarvis-old-_MEI42").mkdir()
    monkeypatch.setattr(lc, "in_use_by_a_program", lambda _path, _running=None: True)

    assert lc.clean_leftovers(tmp_path, now=LATER).removed == 0
    assert (tmp_path / "_MEI123456").exists() and (tmp_path / "jarvis-old-_MEI42").exists()


@pytest.mark.skipif(sys.platform == "darwin", reason="macOS does not list loaded libraries")
def test_the_process_scan_finds_this_python_and_not_an_empty_folder(tmp_path):
    python_folder = Path(sys.executable).resolve().parent

    assert lc.in_use_by_a_program(python_folder)
    assert not lc.in_use_by_a_program(tmp_path)


def test_a_system_that_cannot_list_libraries_counts_as_in_use_process_scan(tmp_path, monkeypatch):
    import psutil

    monkeypatch.delattr(psutil.Process, "memory_maps", raising=False)

    assert lc.in_use_by_a_program(tmp_path)


def test_every_program_refusing_to_answer_counts_as_in_use_process_scan(tmp_path, monkeypatch):
    import psutil

    def refused(_process, *_args, **_kwargs):
        raise psutil.AccessDenied()

    monkeypatch.setattr(psutil.Process, "exe", refused)
    monkeypatch.setattr(psutil.Process, "memory_maps", refused, raising=False)

    assert lc.in_use_by_a_program(tmp_path)


def test_an_unreadable_process_list_counts_as_in_use_process_scan(tmp_path, monkeypatch):
    import psutil

    def broken():
        raise psutil.Error("no")

    monkeypatch.setattr(psutil, "process_iter", broken)

    assert lc.in_use_by_a_program(tmp_path)


def test_the_programs_are_listed_once_per_clean_up_process_scan(tmp_path, monkeypatch):
    for number in range(3):
        _leftover(tmp_path, f"_MEI{number}")
    reads = []
    monkeypatch.setattr(lc, "_read_running_program_paths", lambda: reads.append(1) or [])

    assert lc.clean_leftovers(tmp_path, now=LATER).removed == 3
    assert reads == [1]


def test_no_programs_are_listed_when_nothing_is_a_candidate_process_scan(tmp_path, monkeypatch):
    (tmp_path / "unrelated").mkdir()
    reads = []
    monkeypatch.setattr(lc, "_read_running_program_paths", lambda: reads.append(1) or [])

    lc.clean_leftovers(tmp_path, now=LATER)

    assert reads == []


def test_a_folder_is_matched_through_another_name_for_it_process_scan(tmp_path, monkeypatch):
    """Implementation review (Antigravity H1, Copilot M1): TEMP often holds a
    short 8.3 name or a link, while Windows lists programs by real names."""

    real = tmp_path / "real"
    real.mkdir()
    folder = _leftover(real)
    alias = tmp_path / "alias"
    _make_dir_link(alias, real)
    program = str(folder / "kokoro_onnx" / "program.exe")
    monkeypatch.setattr(lc, "_read_running_program_paths", lambda: [lc._canonical(program)])

    assert lc.in_use_by_a_program(alias / "_MEI123456")
    assert lc.clean_leftovers(alias, now=LATER).removed == 0
    assert folder.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="a real program running from a folder, on Windows")
def test_a_real_program_running_from_a_folder_is_found_through_a_junction_process_scan(tmp_path):
    import shutil
    import subprocess

    real = tmp_path / "real"
    real.mkdir()
    folder = _leftover(real)
    shutil.copy(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "PING.EXE", folder / "ping.exe")
    alias = tmp_path / "alias"
    _make_dir_link(alias, real)
    running = subprocess.Popen([str(folder / "ping.exe"), "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL)
    try:
        time.sleep(0.5)
        assert lc.in_use_by_a_program(alias / "_MEI123456")
    finally:
        running.kill()
        running.wait()


def test_sizing_never_enters_a_link_or_junction(tmp_path):
    root = tmp_path / "temp"
    root.mkdir()
    folder = _leftover(root)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "big.bin").write_bytes(b"b" * 50_000)
    _make_dir_link(folder / "link", outside)

    assert lc._size(folder) == 3500
