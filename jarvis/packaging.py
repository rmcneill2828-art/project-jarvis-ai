"""Whether this is the installed app (ESR-0063 WP10 C8).

The installed app is the PyInstaller sidecar, which sets `sys.frozen`. Some
settings meant for development are refused or narrowed there (the Ollama
address for the safety checker, C7; the engineering-state view and the
knowledge graph, C8). Called
through this module, never copied, so a test can replace it.
"""

from __future__ import annotations

import sys


def is_installed_app() -> bool:
    return bool(getattr(sys, "frozen", False))


__all__ = ["is_installed_app"]
