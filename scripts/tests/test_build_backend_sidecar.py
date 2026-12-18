"""Tests for scripts/build_backend_sidecar.py naming (ESR-0061 WP2b, EBG-0162).

PyInstaller itself is replaced by a stand-in that writes the file it would
produce, so these check only what the script decides: the Tauri-facing name per
target triple, and that the executable bit survives the copy.
"""

from __future__ import annotations

import os
import stat
import subprocess

import pytest

from scripts import build_backend_sidecar as bbs


def _fake_pyinstaller(monkeypatch, tmp_path, suffix: str, make_contents: bool = True):
    """Stand in for PyInstaller, writing what it would produce.

    On Windows (``suffix == ".exe"``) that is a folder build: the program and
    its version-named folder inside ``dist/jarvis-backend/``.
    """

    output = tmp_path / "binaries"
    monkeypatch.setattr(bbs, "OUTPUT_DIR", output)
    version_file = tmp_path / "VERSION"
    version_file.write_text("9.8.7\n", encoding="utf-8")
    monkeypatch.setattr(bbs, "VERSION_FILE", version_file)
    commands = []

    def fake_run(command, cwd=None, check=False):
        commands.append(command)
        dist = tmp_path / "work" / "dist"
        if suffix == ".exe":
            dist = dist / bbs.SIDECAR_NAME
            if make_contents:
                contents = dist / "_internal-9.8.7"
                contents.mkdir(parents=True, exist_ok=True)
                (contents / "base_library.zip").write_bytes(b"lib")
        dist.mkdir(parents=True, exist_ok=True)
        built = dist / f"{bbs.SIDECAR_NAME}{suffix}"
        built.write_bytes(b"binary")
        built.chmod(0o755)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(bbs.subprocess, "run", fake_run)
    return output, commands


def test_apple_silicon_sidecar_is_named_for_its_triple_without_a_suffix(monkeypatch, tmp_path):
    output, _commands = _fake_pyinstaller(monkeypatch, tmp_path, suffix="")

    path = bbs.build_sidecar("aarch64-apple-darwin", tmp_path / "work")

    assert path == output / "jarvis-backend-aarch64-apple-darwin"
    assert path.read_bytes() == b"binary"


@pytest.mark.skipif(os.name != "posix", reason="permission bits are POSIX")
def test_the_executable_bit_survives_the_copy(monkeypatch, tmp_path):
    _, _ = _fake_pyinstaller(monkeypatch, tmp_path, suffix="")

    path = bbs.build_sidecar("aarch64-apple-darwin", tmp_path / "work")

    assert path.stat().st_mode & stat.S_IXUSR


def test_windows_sidecar_keeps_its_exe_suffix(monkeypatch, tmp_path):
    output, _commands = _fake_pyinstaller(monkeypatch, tmp_path, suffix=".exe")

    path = bbs.build_sidecar("x86_64-pc-windows-msvc", tmp_path / "work")

    assert path == output / "jarvis-backend-x86_64-pc-windows-msvc.exe"


def test_windows_is_a_folder_build_named_for_the_version(monkeypatch, tmp_path):
    """ESR-0063 WP7, EIP-ESR0063-007 F1: no unpacking to the temporary folder."""

    output, commands = _fake_pyinstaller(monkeypatch, tmp_path, suffix=".exe")

    bbs.build_sidecar("x86_64-pc-windows-msvc", tmp_path / "work")

    command = commands[0]
    assert "--onedir" in command and "--onefile" not in command
    assert command[command.index("--contents-directory") + 1] == "_internal-9.8.7"
    assert (output / "_internal-9.8.7" / "base_library.zip").read_bytes() == b"lib"


def test_macos_stays_a_one_file_build(monkeypatch, tmp_path):
    output, commands = _fake_pyinstaller(monkeypatch, tmp_path, suffix="")

    bbs.build_sidecar("aarch64-apple-darwin", tmp_path / "work")

    command = commands[0]
    assert "--onefile" in command
    assert "--onedir" not in command and "--contents-directory" not in command
    assert not any(entry.name.startswith("_internal") for entry in output.iterdir())


def test_earlier_output_is_cleared_so_nothing_stale_is_installed(monkeypatch, tmp_path):
    output, _commands = _fake_pyinstaller(monkeypatch, tmp_path, suffix=".exe")
    stale = output / "_internal-9.8.6"
    stale.mkdir(parents=True)
    (stale / "old.pyd").write_bytes(b"old")
    leftover = output / "_internal-9.8.7"
    leftover.mkdir()
    (leftover / "removed-in-this-version.pyd").write_bytes(b"old")
    unrelated = output / "notes.txt"
    unrelated.write_text("keep", encoding="utf-8")

    bbs.build_sidecar("x86_64-pc-windows-msvc", tmp_path / "work")

    assert not stale.exists()
    assert sorted(p.name for p in leftover.iterdir()) == ["base_library.zip"]
    assert unrelated.exists()


def test_a_missing_windows_folder_is_an_error_not_a_guess(monkeypatch, tmp_path):
    _, _ = _fake_pyinstaller(monkeypatch, tmp_path, suffix=".exe", make_contents=False)

    with pytest.raises(bbs.BuildError, match="_internal-9.8.7"):
        bbs.build_sidecar("x86_64-pc-windows-msvc", tmp_path / "work")


def test_an_empty_version_file_is_an_error(monkeypatch, tmp_path):
    _, _ = _fake_pyinstaller(monkeypatch, tmp_path, suffix=".exe")
    bbs.VERSION_FILE.write_text("\n", encoding="utf-8")

    with pytest.raises(bbs.BuildError, match="empty"):
        bbs.build_sidecar("x86_64-pc-windows-msvc", tmp_path / "work")


def test_a_missing_build_artefact_is_an_error_not_a_guess(monkeypatch, tmp_path):
    monkeypatch.setattr(bbs, "OUTPUT_DIR", tmp_path / "binaries")
    monkeypatch.setattr(bbs.subprocess, "run", lambda command, cwd=None, check=False: subprocess.CompletedProcess(command, 0))

    with pytest.raises(bbs.BuildError):
        bbs.build_sidecar("aarch64-apple-darwin", tmp_path / "work")
