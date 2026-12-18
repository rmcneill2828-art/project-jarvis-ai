"""Package the JARVIS backend as a Tauri sidecar executable (EIP-ESR0032-001).

Runs PyInstaller against ``scripts/jarvis_backend_entry.py`` (the
headless stdio-RPC-only entry point - see that file's own docstring
for why it is separate from ``jarvis.app.main()``) and places the
result at the path Tauri's ``bundle.externalBin`` sidecar convention
expects: ``src-tauri/binaries/<name>-<target-triple>.exe``.

On Windows the backend is a PyInstaller *folder* build (ESR-0063 WP7,
EBG-0202): the program plus a folder of its files named for the version,
``src-tauri/binaries/_internal-<version>/``, which
``src-tauri/tauri.windows.conf.json`` installs beside it. A one-file build
unpacks about 305 MB to the temporary folder at every start and could not
clean it up within the app's 3-second closing limit. macOS and Linux stay
one-file (EIP-ESR0063-007 D-2).

The target triple is read from ``rustc -vV`` by default (this
machine's host triple) rather than hardcoded, since a build produced
for one triple will not run as a sidecar on another.

This is a build-time tool, not part of the shipped application -
its own output (``src-tauri/binaries/``) is gitignored and
regenerated from source on demand, never committed.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ENTRY_SCRIPT = REPO_ROOT / "scripts" / "jarvis_backend_entry.py"
SIDECAR_NAME = "jarvis-backend"
OUTPUT_DIR = REPO_ROOT / "src-tauri" / "binaries"
VERSION_FILE = REPO_ROOT / "VERSION"
CONTENTS_PREFIX = "_internal"


class BuildError(Exception):
    """Raised when the sidecar cannot be built - never guessed past."""


def detect_target_triple() -> str:
    """Return this machine's Rust host target triple via ``rustc -vV``."""

    try:
        result = subprocess.run(
            ["rustc", "-vV"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise BuildError(f"Could not run 'rustc -vV' to detect the target triple: {exc}") from exc

    for line in result.stdout.splitlines():
        if line.startswith("host:"):
            return line.split(":", 1)[1].strip()

    raise BuildError("'rustc -vV' output did not contain a 'host:' line.")


# Voice (ESR-0062 WP3, EIP-ESR0062-003 V9). Each of these reads data files or
# native libraries that sit beside its own code - kokoro_onnx's config.json,
# espeak-ng's library and data, Whisper's voice-activity model, PyAV's codecs,
# CTranslate2's and ONNX Runtime's libraries - which a one-file build leaves
# out unless asked. Without them the packaged voice fails only on the
# household's computer; `--voice-self-check` (V10) proves they are present.
VOICE_PACKAGING = (
    "--collect-data",
    "kokoro_onnx",
    "--collect-data",
    "faster_whisper",
    *(
        option
        for package in (
            "espeakng_loader",
            "phonemizer",
            "language_tags",
            "segments",
            "csvw",
            "av",
            "ctranslate2",
            "onnxruntime",
            "tokenizers",
        )
        for option in ("--collect-all", package)
    ),
)

def is_windows_target(target_triple: str) -> bool:
    return "windows" in target_triple


def contents_directory_name() -> str:
    """The Windows build's folder name, ``_internal-<version>`` (EIP-ESR0063-007 F1).

    Named for the version so that two installed versions never share files:
    an upgrade interrupted part way leaves the old program and its own folder
    working, and the installer removes other versions' folders afterwards.
    """

    try:
        version = VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise BuildError(f"Could not read {VERSION_FILE}: {exc}") from exc
    if not version:
        raise BuildError(f"{VERSION_FILE} is empty.")
    return f"{CONTENTS_PREFIX}-{version}"


def _clear_previous_output(target_path: Path) -> None:
    """Remove this script's earlier output, so nothing stale is bundled."""

    if target_path.exists():
        target_path.unlink()
    if OUTPUT_DIR.is_dir():
        for entry in OUTPUT_DIR.iterdir():
            if entry.name.startswith(CONTENTS_PREFIX) and entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)


def build_sidecar(target_triple: str, work_dir: Path) -> Path:
    """Run PyInstaller, returning the path to the produced sidecar executable.

    Tauri's own `externalBin` naming convention only appends `.exe` for
    Windows targets (`-windows-` in the triple) - Linux/macOS sidecars are
    extension-less. PyInstaller follows the same host-platform convention
    for its own output, so both the located build artefact and the copied,
    Tauri-facing sidecar name must branch on this - hardcoding `.exe`
    unconditionally breaks on any non-Windows host (found via a real WSL
    Ubuntu build, EIP-ESR0032-002).
    """

    if not ENTRY_SCRIPT.exists():
        raise BuildError(f"Entry script not found: {ENTRY_SCRIPT}")

    windows = is_windows_target(target_triple)
    exe_suffix = ".exe" if windows else ""
    contents_dir = contents_directory_name() if windows else None

    dist_dir = work_dir / "dist"
    build_dir = work_dir / "build"
    spec_dir = work_dir

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        *(("--onedir", "--contents-directory", contents_dir) if windows else ("--onefile",)),
        "--name",
        SIDECAR_NAME,
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(build_dir),
        "--specpath",
        str(spec_dir),
        "--noconfirm",
        # keyring (ESR-0061 WP5a): its backends are plug-ins found through package
        # metadata, which a one-file build does not carry unless asked, and the
        # Windows backend's ctypes shim is imported by name.
        "--copy-metadata",
        "keyring",
        "--collect-submodules",
        "keyring.backends",
        *VOICE_PACKAGING,
        str(ENTRY_SCRIPT),
    ]
    if windows:
        # Imported by name by keyring's Windows backend; absent on macOS.
        command[-1:-1] = ["--hidden-import", "win32ctypes.core"]

    result = subprocess.run(command, cwd=REPO_ROOT, check=False)
    if result.returncode != 0:
        raise BuildError(f"PyInstaller exited with code {result.returncode}.")

    built_root = dist_dir / SIDECAR_NAME if windows else dist_dir
    built_exe = built_root / f"{SIDECAR_NAME}{exe_suffix}"
    if not built_exe.exists():
        raise BuildError(f"PyInstaller reported success but {built_exe} does not exist.")
    built_contents = built_root / contents_dir if contents_dir else None
    if built_contents is not None and not built_contents.is_dir():
        raise BuildError(f"PyInstaller reported success but {built_contents} does not exist.")

    target_path = OUTPUT_DIR / f"{SIDECAR_NAME}-{target_triple}{exe_suffix}"
    _clear_previous_output(target_path)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if built_contents is not None:
        shutil.copytree(built_contents, OUTPUT_DIR / contents_dir)
    # shutil.copy (not copyfile) preserves the source file's permission bits -
    # PyInstaller's own output is already executable, and copyfile alone
    # would silently drop that bit on Linux/macOS, breaking Tauri's sidecar
    # spawn with a permission error rather than a clear "not found" one.
    shutil.copy(built_exe, target_path)
    return target_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target-triple",
        default=None,
        help="Override the detected Rust target triple (default: this machine's host triple).",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=REPO_ROOT / ".sidecar-build",
        help="Scratch directory for PyInstaller's own build/dist/spec output.",
    )
    args = parser.parse_args()

    try:
        target_triple = args.target_triple or detect_target_triple()
        sidecar_path = build_sidecar(target_triple, args.work_dir)
    except BuildError as exc:
        print(f"ERROR: {exc}")
        return 1

    print(f"Sidecar built: {sidecar_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
