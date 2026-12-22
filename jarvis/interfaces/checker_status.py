"""What the screens say about the safety checker (ESR-0063 WP10 C5-C7,
EIP-ESR0063-010, EBG-0205).

Built from the checker's identity, never its name, and asked afresh each time:

* **match** - "installed and ready";
* **different** - not the checker JARVIS knows: Child and Guest turns are
  refused, and an Administrator is offered **Download again**;
* **unknown** - with the reason: Ollama not running, the checker not
  downloaded (an Administrator is offered **Download**), its details
  unreadable, or a setting JARVIS does not know ("JARVIS needs an update").

**After a download (C6).** Only a *completed* download of the checker is
checked again. If the checker still differs, the publisher has changed it:
"JARVIS needs an update to use this safety checker", and Download again is no
longer offered, so it cannot loop. A failed or cancelled download changes
nothing. The flag clears as soon as the checker matches again.

**The address (C7).** `address_ignored` is True when the installed app ignored
a configured Ollama address that is not this computer, so the screen can say
so.
"""

from __future__ import annotations

import threading
from typing import Any

from jarvis.interfaces.checker_identity import (
    DIFFERENT,
    MATCH,
    NEEDS_UPDATE,
    NOT_DOWNLOADED,
    UNKNOWN,
)
from jarvis.interfaces.moderation import ModerationService

OFFER_DOWNLOAD = "download"
OFFER_DOWNLOAD_AGAIN = "download_again"


class CheckerStatus:
    def __init__(self, moderation: ModerationService, *, address_ignored: bool = False) -> None:
        self._moderation = moderation
        self._address_ignored = address_ignored
        self._lock = threading.Lock()
        self._needs_update = False

    @property
    def model(self) -> str:
        return self._moderation.model

    def snapshot(self) -> dict[str, Any]:
        found = self._moderation.identity()
        with self._lock:
            if found.state == MATCH:
                self._needs_update = False
            needs_update = (found.state == DIFFERENT and self._needs_update) or found.reason == NEEDS_UPDATE
        offer: str | None = None
        if found.state == DIFFERENT and not needs_update:
            offer = OFFER_DOWNLOAD_AGAIN
        elif found.state == UNKNOWN and found.reason == NOT_DOWNLOADED:
            offer = OFFER_DOWNLOAD
        return {
            "model": self._moderation.model,
            # "installed" keeps its old meaning for older screens: ready to use.
            "installed": found.state == MATCH,
            "state": found.state,
            "reason": found.reason,
            "needsUpdate": needs_update,
            "offer": offer,
            "addressIgnored": self._address_ignored,
        }

    def after_download(self, model: object, outcome: object) -> None:
        """C6: check again after a completed download of the checker only."""

        if model != self._moderation.model or outcome != "completed":
            return
        found = self._moderation.identity()
        with self._lock:
            self._needs_update = found.state == DIFFERENT


__all__ = ["OFFER_DOWNLOAD", "OFFER_DOWNLOAD_AGAIN", "CheckerStatus"]
