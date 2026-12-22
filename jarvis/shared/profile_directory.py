"""The computer account's own profile folder, as the operating system records
it (ESR-0063 WP10 C9).

JARVIS keeps its data under the home folder, which Python reads from
environment settings (USERPROFILE on Windows, HOME elsewhere). Those can be
changed for one program without the user knowing, so the screen warns when the
home folder is not the account's real profile folder. This module asks the
operating system directly: on Windows the profile folder of this process's
token (GetUserProfileDirectoryW); elsewhere the account's entry in the
password database.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _windows_profile_directory() -> str | None:
    import ctypes
    from ctypes import wintypes

    token_query = 0x0008
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    userenv.GetUserProfileDirectoryW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    userenv.GetUserProfileDirectoryW.restype = wintypes.BOOL

    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), token_query, ctypes.byref(token)):
        return None
    try:
        size = wintypes.DWORD(0)
        userenv.GetUserProfileDirectoryW(token, None, ctypes.byref(size))
        if size.value == 0:
            return None
        buffer = ctypes.create_unicode_buffer(size.value)
        if not userenv.GetUserProfileDirectoryW(token, buffer, ctypes.byref(size)):
            return None
        return buffer.value or None
    finally:
        kernel32.CloseHandle(token)


def _posix_profile_directory() -> str | None:
    import pwd

    try:
        return pwd.getpwuid(os.getuid()).pw_dir or None
    except KeyError:
        return None


def profile_directory() -> str | None:
    """The account's profile folder, or None when it cannot be read."""

    try:
        return _windows_profile_directory() if sys.platform == "win32" else _posix_profile_directory()
    except (OSError, AttributeError, ImportError):
        return None


def same_folder(first: str | Path, second: str | Path) -> bool:
    def normal(path: str | Path) -> str:
        return os.path.normcase(os.path.realpath(path))

    return normal(first) == normal(second)


def home_is_profile(home: Path | None = None, profile: str | None = None) -> bool:
    """True when the home folder is the account's profile folder - or when the
    profile folder cannot be read, so an unreadable answer never alarms."""

    found = profile if profile is not None else profile_directory()
    if not found:
        return True
    return same_folder(home if home is not None else Path.home(), found)


__all__ = ["home_is_profile", "profile_directory", "same_folder"]
