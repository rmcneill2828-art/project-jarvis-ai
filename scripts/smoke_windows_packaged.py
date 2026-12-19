"""Smoke test of the packaged Windows backend, its clean-up of old leftovers,
and the installer (ESR-0063 WP7, EIP-ESR0063-007 F6, EBG-0202, EBG-0133).

Run on Windows after ``python scripts/build_backend_sidecar.py`` (and, for the
installer part, ``npm run tauri build``):

    python scripts/smoke_windows_packaged.py [--part backend|cleanup|installer|all]

* **backend**: the built backend is one process (a folder build, not a
  one-file program), answers ``platform.status``, closes within the app's
  3-second limit with exit code 0, and leaves nothing in its temporary folder.
* **cleanup**: with ``TEMP`` and ``TMP`` set to its own folder, plants an old
  JARVIS-shaped ``_MEI`` folder, a new one, another program's, one with a
  program running from it, a junction, and a half-finished one; after the
  backend starts, only the old JARVIS one and the half-finished one may go.
* **installer**: installs the built installer silently, checks the installed
  backend, installs again over an older version's folder, checks that an
  install is refused while the backend runs, then uninstalls and checks that
  nothing is left. **It refuses to run where JARVIS is already installed**, so
  it never touches a real household's install; on a developer's PC it is meant
  for Windows Sandbox or the CI runner.

Every backend started here uses its own throwaway data, logs and temporary
folder, and an Ollama address where nothing listens. Exit code 0 only if every
check passes.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BINARIES = REPO_ROOT / "src-tauri" / "binaries"
NSIS_DIR = REPO_ROOT / "src-tauri" / "target" / "release" / "bundle" / "nsis"
PRODUCT_NAME = "JARVIS Guardian Shell"
MAIN_BINARY = "jarvis-guardian-shell.exe"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{PRODUCT_NAME}"
STARTUP_TIMEOUT = 90.0
# The app's `BACKEND_SHUTDOWN_GRACE` (src-tauri/src/lib.rs).
GRACEFUL_LIMIT = 3.0
HOUR = 60 * 60
JARVIS_MARKERS = ("kokoro_onnx", "faster_whisper", "espeakng_loader")


class SmokeError(Exception):
    pass


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""), flush=True)
    if not ok:
        raise SmokeError(name)


def version() -> str:
    return (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()


def find_sidecar() -> Path:
    found = sorted(BINARIES.glob("jarvis-backend-*.exe"))
    if len(found) != 1:
        raise SmokeError(f"expected exactly one sidecar in {BINARIES}, found {[p.name for p in found]}")
    return found[0]


# --- a backend started as the app starts it ---------------------------------


class Backend:
    def __init__(self, program: Path, state: Path, temp: Path | None = None) -> None:
        self.temp = temp or state / "temp"
        self.temp.mkdir(parents=True, exist_ok=True)
        env = {
            **os.environ,
            "TEMP": str(self.temp),
            "TMP": str(self.temp),
            "JARVIS_MEMORY_DB_PATH": str(state / "memory.db"),
            "JARVIS_IDENTITY_DB_PATH": str(state / "identity.db"),
            "JARVIS_MEMORY_BACKUP_DIR": str(state / "backups"),
            "JARVIS_LOG_DIR": str(state / "logs"),
            # Nothing listens here: no model is loaded into a real Ollama.
            "JARVIS_OLLAMA_ENDPOINT": "http://127.0.0.1:9",
        }
        for name in ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
            env.pop(name, None)
        self.proc = subprocess.Popen(
            [str(program)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            text=True,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )

    def request(self, method: str) -> dict:
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": {}}) + "\n")
        self.proc.stdin.flush()
        reply: list[dict] = []

        def read() -> None:
            assert self.proc.stdout is not None
            for line in self.proc.stdout:
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if message.get("id") == 1:
                    reply.append(message)
                    return

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        reader.join(STARTUP_TIMEOUT)
        if not reply:
            raise SmokeError(f"no answer to {method} within {STARTUP_TIMEOUT:.0f}s")
        return reply[0]

    def process_count(self) -> int:
        import psutil

        return 1 + len(psutil.Process(self.proc.pid).children(recursive=True))

    def close(self) -> tuple[int | None, float]:
        """Close stdin as the app does; return the exit code and the time taken."""

        assert self.proc.stdin is not None
        started = time.monotonic()
        self.proc.stdin.close()
        try:
            code = self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            code = None
        return code, time.monotonic() - started

    def kill(self) -> None:
        if self.proc.poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True, check=False)
            self.proc.wait(timeout=10)


def check_backend(program: Path, root: Path, label: str) -> None:
    backend = Backend(program, root)
    try:
        started = time.monotonic()
        reply = backend.request("platform.status")
        check(f"{label}: platform.status answered", "result" in reply, f"{time.monotonic() - started:.1f}s")
        count = backend.process_count()
        check(f"{label}: one process, not a one-file bootloader and child", count == 1, str(count))
        code, elapsed = backend.close()
        check(f"{label}: closes with exit code 0", code == 0, str(code))
        check(f"{label}: closes within the app's {GRACEFUL_LIMIT:.0f}s limit", elapsed <= GRACEFUL_LIMIT, f"{elapsed:.2f}s")
        left = sorted(p.name for p in backend.temp.iterdir())
        check(f"{label}: nothing left in its temporary folder", not left, str(left))
    finally:
        backend.kill()


# --- the clean-up of old one-file leftovers ---------------------------------


def set_folder_times(path: Path, when: float) -> None:
    """Set a folder's creation and last-change times (Windows only)."""

    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel32.SetFileTime.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    file_write_attributes, share_all, open_existing, backup_semantics = 0x100, 0x7, 3, 0x02000000
    handle = kernel32.CreateFileW(str(path), file_write_attributes, share_all, None, open_existing, backup_semantics, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        raise SmokeError(f"could not open {path} to set its times: {ctypes.get_last_error()}")
    try:
        ticks = int(when * 10_000_000) + 116_444_736_000_000_000
        stamp = wintypes.FILETIME(ticks & 0xFFFFFFFF, ticks >> 32)
        if not kernel32.SetFileTime(handle, ctypes.byref(stamp), None, ctypes.byref(stamp)):
            raise SmokeError(f"could not set the times of {path}: {ctypes.get_last_error()}")
    finally:
        kernel32.CloseHandle(handle)


def short_name(path: Path) -> Path:
    """The 8.3 short form of ``path``, as Windows often puts in TEMP (for
    example ``C:\\Users\\RUNNER~1``), or ``path`` if the drive has none."""

    import ctypes

    buffer = ctypes.create_unicode_buffer(1024)
    length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
    return Path(buffer.value) if 0 < length < len(buffer) else path


def plant(root: Path, name: str, markers: tuple[str, ...], age: float) -> Path:
    folder = root / name
    folder.mkdir()
    for marker in markers:
        (folder / marker).mkdir()
        (folder / marker / "data.bin").write_bytes(b"x" * 1024)
    (folder / "base_library.zip").write_bytes(b"y" * 1024)
    set_folder_times(folder, time.time() - age)
    return folder


def check_cleanup(program: Path, root: Path) -> None:
    import _winapi

    temp = root / "temp"
    temp.mkdir(parents=True)
    old = plant(temp, "_MEI100001", JARVIS_MARKERS, 3 * HOUR)
    new = plant(temp, "_MEI100002", JARVIS_MARKERS, 60)
    other = plant(temp, "_MEI100003", ("kokoro_onnx", "espeakng_loader"), 3 * HOUR)
    in_use = plant(temp, "_MEI100004", JARVIS_MARKERS, 3 * HOUR)
    elsewhere = root / "elsewhere"
    elsewhere.mkdir()
    target = plant(elsewhere, "precious", JARVIS_MARKERS, 3 * HOUR)
    _winapi.CreateJunction(str(target), str(temp / "_MEI100005"))
    half_done = temp / "jarvis-old-_MEI100006"
    half_done.mkdir()
    (half_done / "rest.bin").write_bytes(b"z" * 1024)

    # A program running from a folder, as a one-file program runs from its own.
    shutil.copy(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "PING.EXE", in_use / "ping.exe")
    set_folder_times(in_use, time.time() - 3 * HOUR)
    running = subprocess.Popen([str(in_use / "ping.exe"), "-n", "120", "127.0.0.1"], stdout=subprocess.DEVNULL)

    # The backend gets TEMP in short form where the drive has one, as on
    # GitHub's runner, while Windows lists programs by their long names.
    short = short_name(temp)
    print(f"[info] temporary folder given as {'a short name' if short != temp else 'its long name'}", flush=True)
    backend = Backend(program, root / "state", temp=short)
    try:
        backend.request("platform.status")
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and (old.exists() or half_done.exists()):
            time.sleep(0.25)
        check("clean-up: an old JARVIS leftover is removed", not old.exists())
        check("clean-up: a half-finished removal is finished", not half_done.exists())
        check("clean-up: a JARVIS leftover under an hour old stays", new.exists())
        check("clean-up: another program's folder stays", other.exists())
        check("clean-up: a folder a program is running from stays", in_use.exists() and running.poll() is None)
        check("clean-up: a junction is not followed", (temp / "_MEI100005").exists() and (target / "kokoro_onnx" / "data.bin").exists())
        renamed = sorted(p.name for p in temp.glob("jarvis-old-*"))
        check("clean-up: nothing is left half-removed", not renamed, str(renamed))
        code, elapsed = backend.close()
        check("clean-up: the backend still closes normally", code == 0 and elapsed <= GRACEFUL_LIMIT, f"{code}, {elapsed:.2f}s")
    finally:
        backend.kill()
        running.kill()
        running.wait()
        junction = temp / "_MEI100005"
        if os.path.lexists(junction):  # else a check above has already failed
            os.rmdir(junction)  # the junction itself, not its target


# --- the installer -----------------------------------------------------------


def installed_location() -> Path | None:
    import winreg

    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, UNINSTALL_KEY) as key:
                value, _ = winreg.QueryValueEx(key, "InstallLocation")
                return Path(str(value).strip('"'))
        except OSError:
            continue
    return None


def default_location() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / PRODUCT_NAME


def find_installer() -> Path:
    found = sorted(NSIS_DIR.glob("*.exe"))
    if len(found) != 1:
        raise SmokeError(f"expected exactly one installer in {NSIS_DIR}, found {[p.name for p in found]}")
    return found[0]


def run_installer(installer: Path) -> int:
    return subprocess.run([str(installer), "/S"], check=False, timeout=600).returncode


def uninstall(location: Path) -> None:
    """The uninstaller copies itself elsewhere and returns at once, so wait
    until both its registry entry and the install folder have gone, not just
    the first file it deletes (implementation review, both reviewers)."""

    subprocess.run([str(location / "uninstall.exe"), "/S"], check=False, timeout=120)
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline and (location.exists() or installed_location() is not None):
        time.sleep(0.5)


def check_installer(root: Path) -> None:
    if installed_location() is not None or default_location().exists():
        raise SmokeError(
            f"{PRODUCT_NAME} is already installed here. This part installs and uninstalls JARVIS, "
            "so it runs only on a clean machine (CI or Windows Sandbox)."
        )
    installer = find_installer()
    current = f"_internal-{version()}"

    code = run_installer(installer)
    location = installed_location()
    check("installer: a fresh install succeeds", code == 0 and location is not None, f"exit {code}, {location}")
    assert location is not None
    check("installer: the app is installed", (location / MAIN_BINARY).is_file())
    check("installer: the backend is installed beside it", (location / "jarvis-backend.exe").is_file())
    check(f"installer: its folder {current} is installed", (location / current / "base_library.zip").is_file())
    check_backend(location / "jarvis-backend.exe", root / "installed", "installed backend")
    self_check = subprocess.run(
        [str(location / "jarvis-backend.exe"), "--voice-self-check"], capture_output=True, text=True, check=False, timeout=300
    )
    check("installer: the installed voice self-check passes", self_check.returncode == 0, self_check.stdout.strip()[-200:])

    # An older version's folder, and a junction named like one, then install again.
    older = location / "_internal-0.0.1"
    older.mkdir()
    (older / "base_library.zip").write_bytes(b"old")
    (older / "removed-later.pyd").write_bytes(b"old")
    unrelated = location / "_internal-notes"
    unrelated.mkdir()
    (unrelated / "keep.txt").write_text("not a PyInstaller folder", encoding="utf-8")
    outside = root / "outside"
    outside.mkdir(parents=True)
    (outside / "base_library.zip").write_bytes(b"keep")
    import _winapi

    _winapi.CreateJunction(str(outside), str(location / "_internal-0.0.2"))
    code = run_installer(installer)
    check("installer: installing again succeeds", code == 0, f"exit {code}")
    check("installer: an older version's folder is removed", not older.exists())
    check("installer: the current folder stays", (location / current / "base_library.zip").is_file())
    check("installer: a folder without base_library.zip stays", (unrelated / "keep.txt").exists())
    check(
        "installer: a junction is not followed",
        (location / "_internal-0.0.2").exists() and (outside / "base_library.zip").exists(),
    )
    os.rmdir(location / "_internal-0.0.2")
    shutil.rmtree(unrelated)

    # The backend running on its own, as the PIN reset command runs it.
    exe = location / "jarvis-backend.exe"
    before = exe.stat().st_mtime_ns
    backend = Backend(exe, root / "busy")
    try:
        backend.request("platform.status")
        started = time.monotonic()
        code = run_installer(installer)
        waited = time.monotonic() - started
        check("installer: refused while the backend runs", code != 0, f"exit {code} after {waited:.0f}s")
        check("installer: nothing changed when refused", exe.stat().st_mtime_ns == before and (location / current).is_dir())
        check("installer: the running backend was left running", backend.proc.poll() is None)
    finally:
        backend.kill()

    uninstall(location)
    check("uninstall: the uninstall entry is removed", installed_location() is None)
    left = sorted(p.name for p in location.iterdir()) if location.exists() else []
    check("uninstall: nothing is left in the install folder", not left, str(left))


@contextmanager
def scratch() -> Iterator[Path]:
    path = Path(tempfile.mkdtemp(prefix="jarvis-smoke-"))
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--part", choices=("backend", "cleanup", "installer", "all"), default="all")
    parser.add_argument("--sidecar", type=Path, help="the built backend (default: the one in src-tauri/binaries)")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        print("Windows only.", file=sys.stderr)
        return 2
    try:
        with scratch() as root:
            if args.part in ("backend", "all"):
                check_backend(args.sidecar or find_sidecar(), root / "backend", "built backend")
            if args.part in ("cleanup", "all"):
                check_cleanup(args.sidecar or find_sidecar(), root / "cleanup")
            if args.part in ("installer", "all"):
                check_installer(root / "installer")
    except SmokeError as exc:
        print(f"SMOKE FAILED: {exc}", file=sys.stderr)
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
