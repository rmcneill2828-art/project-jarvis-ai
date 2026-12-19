"""Remove JARVIS's own old unpacked folders from the temporary folder
(ESR-0063 WP7, EIP-ESR0063-007 F4 and Section 4.2, EBG-0202).

Up to 0.2.2 the Windows backend was a PyInstaller one-file program. It
unpacked about 305 MB into a ``_MEI...`` folder in the temporary folder at
every start and could not remove it within the app's 3-second closing
limit, so each close left 71 to 232 MB behind. From 0.2.3 the backend is a
folder build and unpacks nothing, but the old leftovers stay until removed.

This deletes folders on a household's computer, so it is deliberately
narrow. It runs only in the packaged Windows backend, in the background,
and a folder is removed only if **all** of these hold:

1. It is directly inside the temporary folder, its name is ``_MEI`` and
   ASCII letters and digits, and it is a real folder, not a link or
   junction.
2. It holds ``kokoro_onnx``, ``faster_whisper`` and ``espeakng_loader``
   as real folders: JARVIS's voice, hearing and speech data together.
   Other PyInstaller programs use the same ``_MEI`` name.
3. It was both created and last changed more than an hour ago.
4. No running program has its program file or a loaded library inside it,
   as Windows reports them (ESR-0063 WP7 build: Windows does allow renaming
   a folder a program runs from, unless the program also holds a file in it
   open, so the rename alone does not prove the folder is idle).
5. Windows allows it to be renamed to ``jarvis-old-<name>``, where nothing
   of that name exists.

Then it is deleted. A folder named exactly ``jarvis-old-_MEI...`` is one
that step 5 made and a close interrupted, so it is finished at the next
start without asking rules 2 and 3 again; rule 4 is still asked. Any error skips that folder. The
log gets a count and a size, never paths.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import stat
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

LOGGER = logging.getLogger(__name__)

LEFTOVER_NAME = re.compile(r"_MEI[A-Za-z0-9]+", re.ASCII)
RENAMED_PREFIX = "jarvis-old-"
RENAMED_NAME = re.compile(r"jarvis-old-_MEI[A-Za-z0-9]+", re.ASCII)
JARVIS_MARKERS = ("kokoro_onnx", "faster_whisper", "espeakng_loader")
MIN_AGE_SECONDS = 60 * 60


@dataclass(frozen=True)
class CleanupResult:
    removed: int = 0
    bytes_freed: int = 0


def is_packaged_windows() -> bool:
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def temp_root() -> Path:
    """The folder a PyInstaller one-file program unpacks into.

    Its bootloader uses Windows' GetTempPathW, which reads TMP, then TEMP,
    then the user's profile folder.
    """

    for name in ("TMP", "TEMP", "USERPROFILE"):
        value = os.environ.get(name)
        if value:
            return Path(value)
    return Path(tempfile.gettempdir())


def _is_link(path: Path) -> bool:
    return os.path.islink(path) or os.path.isjunction(path)


def _is_real_dir(path: Path) -> bool:
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return False
    return stat.S_ISDIR(mode) and not _is_link(path)


def _created_and_modified(path: Path) -> tuple[float, float]:
    info = os.stat(path, follow_symlinks=False)
    created = getattr(info, "st_birthtime", None)
    if created is None:
        # Before Python 3.12 Windows reported creation time as st_ctime;
        # elsewhere st_ctime is the last metadata change, a later and so
        # safer time to measure the age from.
        created = info.st_ctime
    return created, info.st_mtime


def _size(path: Path) -> int:
    """Total size of the files under ``path``, never entering a link or a
    junction (``os.walk`` treats a junction as a folder)."""

    total = 0
    pending = [path]
    while pending:
        folder = pending.pop()
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            child = Path(entry.path)
            try:
                if _is_link(child):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(child)
                else:
                    total += entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue
    return total


def _canonical(path: str | os.PathLike[str]) -> str:
    """The real, long-form path, for comparing with what Windows reports.

    ``realpath`` turns an 8.3 short name (``C:\\Users\\LONGNA~1``), as TEMP
    often holds, and a moved, linked temporary folder into the form the
    process list uses (implementation review: Antigravity H1, Copilot M1).
    """

    return os.path.normcase(os.path.realpath(path))


class RunningPrograms:
    """Every running program's file and loaded libraries that this user may
    inspect, read once per clean-up and only if a candidate is found
    (implementation review, Copilot Low: one scan, not one per folder)."""

    def __init__(self) -> None:
        self._paths: list[str] | None = None
        self._read = False

    def paths(self) -> list[str] | None:
        """The canonical paths, or None if the list cannot be read at all."""

        if not self._read:
            self._read = True
            self._paths = _read_running_program_paths()
        return self._paths


def _read_running_program_paths() -> list[str] | None:
    try:
        import psutil
    except ImportError:
        return None
    if not hasattr(psutil.Process, "memory_maps"):
        # macOS: loaded libraries cannot be listed, so nothing can be ruled
        # out. The clean-up itself runs only on Windows.
        return None
    try:
        processes = list(psutil.process_iter())
    except (psutil.Error, OSError):
        return None
    found: set[str] = set()
    for process in processes:
        # A process this user may not inspect (another user's, or elevated)
        # is skipped: treating it as "in use everywhere" would stop every
        # clean-up for good, and the rename in rule 5 still fails while a
        # program holds a file in the folder open.
        try:
            exe = process.exe()
            if exe:
                found.add(_canonical(exe))
            for mapping in process.memory_maps(grouped=True):
                if mapping.path:
                    found.add(_canonical(mapping.path))
        except (psutil.Error, OSError, ValueError):
            continue
    # This program is always running, so an empty list means Windows refused
    # every question, not that nothing runs (post-commit review, Antigravity L1).
    return sorted(found) or None


def in_use_by_a_program(path: Path, running: RunningPrograms | None = None) -> bool:
    """Whether any running program that this user may inspect has its
    program file or a loaded library inside ``path`` (rule 4). If the list of
    programs cannot be read at all, the folder counts as in use."""

    paths = (running or RunningPrograms()).paths()
    if paths is None:
        return True
    try:
        folder = _canonical(path) + os.sep
    except (OSError, ValueError):
        return True
    return any(candidate.startswith(folder) for candidate in paths)


def _delete(path: Path) -> int | None:
    """Delete a folder this module has already claimed; return its size."""

    size = _size(path)
    try:
        shutil.rmtree(path)
    except OSError:
        return None
    return size


def is_jarvis_leftover(path: Path, *, now: float) -> bool:
    """Rules 1 to 3 of the module docstring (4 and 5 are checked when claiming)."""

    if LEFTOVER_NAME.fullmatch(path.name) is None or not _is_real_dir(path):
        return False
    if not all(_is_real_dir(path / marker) for marker in JARVIS_MARKERS):
        return False
    try:
        created, modified = _created_and_modified(path)
    except OSError:
        return False
    return now - created > MIN_AGE_SECONDS and now - modified > MIN_AGE_SECONDS


def clean_leftovers(
    root: Path, *, now: float | None = None, own_dir: Path | None = None
) -> CleanupResult:
    """Remove JARVIS's old unpacked folders directly inside ``root``."""

    now = time.time() if now is None else now
    removed = 0
    freed = 0
    try:
        entries = sorted(os.scandir(root), key=lambda entry: entry.name)
    except OSError:
        return CleanupResult()

    running = RunningPrograms()
    own = _canonical(own_dir) if own_dir is not None else None
    for entry in entries:
        path = Path(entry.path)
        try:
            if own is not None and _canonical(path) == own:
                continue
            if RENAMED_NAME.fullmatch(entry.name) is not None:
                if not _is_real_dir(path) or in_use_by_a_program(path, running):
                    continue
                claimed = path
            elif is_jarvis_leftover(path, now=now):
                claimed = path.with_name(RENAMED_PREFIX + path.name)
                if os.path.lexists(claimed) or in_use_by_a_program(path, running):
                    continue
                os.rename(path, claimed)
            else:
                continue
            size = _delete(claimed)
        except OSError:
            continue
        if size is not None:
            removed += 1
            freed += size

    return CleanupResult(removed=removed, bytes_freed=freed)


def _run(root: Path, own_dir: Path | None) -> None:
    try:
        result = clean_leftovers(root, own_dir=own_dir)
    except Exception:  # noqa: BLE001 - never let the clean-up affect JARVIS
        LOGGER.warning("Removing old temporary folders failed.", exc_info=False)
        return
    if result.removed:
        LOGGER.info(
            "Removed %d old JARVIS temporary folder(s), %.0f MB.",
            result.removed,
            result.bytes_freed / 1_000_000,
        )


def start_in_background() -> threading.Thread | None:
    """Start the clean-up on a background thread in the packaged Windows
    backend; do nothing anywhere else (running from source, macOS, Linux)."""

    if not is_packaged_windows():
        return None
    own = getattr(sys, "_MEIPASS", None)
    thread = threading.Thread(
        target=_run,
        args=(temp_root(), Path(own) if own else None),
        name="jarvis-leftover-cleanup",
        daemon=True,
    )
    thread.start()
    return thread
