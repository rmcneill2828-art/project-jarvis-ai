"""Keeping the local models loaded (ESR-0063 WP3 D-5, EBG-0198).

Ollama unloads a model five minutes after its last use unless told otherwise.
On the household PC that meant the next question - a child's included - waited
for a full model load, longer than the 90-second limit, and failed as
"Offline" while the screen still said the model was ready (found on the
installed app, 8 December 2026).

So JARVIS asks Ollama to keep its models loaded while JARVIS runs
(`keep_alive` -1 on every chat and moderation request), loads both the chat
model and the safety checker as soon as the backend starts and again when a
profile signs in (a no-op when they are already loaded), reports while a load
is under way so the screen can say "Getting ready...", and lets them go when
JARVIS closes. The load requests carry the same options as real requests, so
Ollama never reloads a model because the options differ.
"""

from __future__ import annotations

import http.client
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable

from jarvis.interfaces.moderation import ModerationService
from jarvis.shared.safe_locations import checked_http_url
from sentinel.endpoints import open_url
from sentinel.ollama_provider import DEFAULT_NUM_CTX

logger = logging.getLogger(__name__)

KEEP_ALIVE_WHILE_RUNNING = -1
# A cold load of a 4B model took about 70 s on the PC (ESR-0061); allow well over.
LOAD_TIMEOUT_SECONDS = 240.0
# Closing must fit the shell's 3-second grace before the backend is stopped.
# The models are let go at the same time, within this overall (ESR-0063 WP7).
UNLOAD_TIMEOUT_SECONDS = 1.0

IDLE = "idle"
LOADING = "loading"
READY = "ready"
FAILED = "failed"

Transport = Callable[[str, bytes, float], bytes]


def _default_transport(url: str, body: bytes, timeout_seconds: float) -> bytes:
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    # Never through a proxy to this computer (ESR-0063 WP7, EBG-0204).
    with open_url(request, timeout_seconds) as response:
        return response.read()


class ModelWarmup:
    """Loads the chat model and the checker in the background, once at a time."""

    def __init__(
        self,
        endpoint: str,
        current_model: Callable[[], str],
        moderation: ModerationService | None = None,
        transport: Transport | None = None,
        start_thread: Callable[[Callable[[], None]], None] | None = None,
    ) -> None:
        self._endpoint = checked_http_url(endpoint).rstrip("/")
        self._current_model = current_model
        self._moderation = moderation
        self._transport = transport or _default_transport
        self._start_thread = start_thread or self._daemon_thread
        self._lock = threading.Lock()
        self._state = IDLE
        self._loaded_model: str | None = None

    @staticmethod
    def _daemon_thread(target: Callable[[], None]) -> None:
        threading.Thread(target=target, name="jarvis-model-warmup", daemon=True).start()

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def loading(self) -> bool:
        return self.state == LOADING

    def start(self) -> bool:
        """Begin loading in the background unless a load is already under way.
        Returns whether this call started one."""

        with self._lock:
            if self._state == LOADING:
                return False
            self._state = LOADING
        try:
            self._start_thread(self._load)
        except Exception:
            # A thread that could not start is a failed load, not a stuck one
            # (Antigravity L3).
            with self._lock:
                self._state = FAILED
            raise
        return True

    def _generate(self, body: dict[str, object], timeout: float, endpoint: str | None = None) -> bool:
        try:
            raw = self._transport(
                f"{endpoint or self._endpoint}/api/generate", json.dumps(body).encode("utf-8"), timeout
            )
            payload = json.loads(raw)
        except (OSError, urllib.error.URLError, TimeoutError, ValueError, http.client.HTTPException) as error:
            logger.info("A local model could not be loaded (%s).", type(error).__name__)
            return False
        return isinstance(payload, dict) and not payload.get("error")

    def _load(self) -> None:
        """Always ends ready or failed, whatever goes wrong, so the screen never
        says "Getting ready" for ever and a later sign-in can try again
        (implementation review, Copilot M1)."""

        try:
            self._load_models()
        except Exception as error:  # noqa: BLE001 - any failure is a failed load, never a stuck one
            logger.info("Loading the local models failed (%s).", type(error).__name__)
            with self._lock:
                self._state = FAILED

    def _load_models(self) -> None:
        model = self._current_model()
        # An empty prompt loads the model without generating anything; the
        # options match the conversation provider's (sentinel/ollama_provider.py).
        chat_ok = self._generate(
            {"model": model, "prompt": "", "keep_alive": KEEP_ALIVE_WHILE_RUNNING, "options": {"num_ctx": DEFAULT_NUM_CTX}},
            LOAD_TIMEOUT_SECONDS,
        )
        checker_ok = self._moderation.prewarm() if self._moderation is not None else True
        with self._lock:
            self._state = READY if chat_ok and checker_ok else FAILED
            self._loaded_model = model if chat_ok else None

    def unload(self) -> None:
        """Let the models go when JARVIS closes (best effort, quick)."""

        # (address, model): the checker is let go at moderation's own address,
        # which can differ from the conversation model's (ESR-0063 WP10 C7).
        candidates: list[tuple[str, str | None]] = [(self._endpoint, self._loaded_model)]
        if self._moderation is not None:
            candidates.append((self._moderation.endpoint, self._moderation.model))
        try:
            candidates.append((self._endpoint, self._current_model()))  # a model chosen after start (review L3)
        except Exception as error:  # noqa: BLE001 - closing must not fail
            logger.info("The chosen model could not be read on closing (%s).", type(error).__name__)
        targets = list(dict.fromkeys((endpoint, model) for endpoint, model in candidates if model))
        # All at once, so closing waits about a second in all, not a second
        # per model (ESR-0063 WP7, EIP-ESR0063-007 F5).
        threads = [
            threading.Thread(
                target=self._generate,
                args=({"model": model, "keep_alive": 0}, UNLOAD_TIMEOUT_SECONDS, endpoint),
                name="jarvis-model-unload",
                daemon=True,
            )
            for endpoint, model in targets
        ]
        for thread in threads:
            thread.start()
        deadline = time.monotonic() + UNLOAD_TIMEOUT_SECONDS
        for thread in threads:
            thread.join(max(0.0, deadline - time.monotonic()))


__all__ = ["FAILED", "IDLE", "LOADING", "READY", "ModelWarmup"]
