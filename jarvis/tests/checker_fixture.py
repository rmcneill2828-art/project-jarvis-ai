"""The safety checker's real description, for tests (ESR-0063 WP10).

`ModerationService` asks Ollama's `/api/show` what model it holds before any
check (EIP-ESR0063-010 C3). A test's fake Ollama that only answers `/api/chat`
is wrapped with `with_known_checker`, which answers `/api/show` with a real
reply captured from Ollama and passes every other call through, so the test's
own record of calls is unchanged.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent / "data"
SHOW_FIXTURES = {
    "0.40.6": DATA / "llama_guard3_1b_show_ollama_0_40_6.json",
    "0.9.0": DATA / "llama_guard3_1b_show_ollama_0_9_0.json",
}


def known_show(version: str = "0.40.6") -> dict[str, Any]:
    """A fresh copy of a real `/api/show` reply for the known checker."""

    return copy.deepcopy(json.loads(SHOW_FIXTURES[version].read_text(encoding="utf-8")))


Transport = Callable[[str, bytes, float], bytes]


def with_known_checker(inner: Transport, show: dict[str, Any] | None = None) -> Transport:
    """`inner`, with `/api/show` answered by the known checker (or `show`)."""

    answer = json.dumps(show if show is not None else known_show()).encode("utf-8")

    def transport(url: str, body: bytes, timeout: float) -> bytes:
        if url.endswith("/api/show"):
            return answer
        return inner(url, body, timeout)

    return transport
