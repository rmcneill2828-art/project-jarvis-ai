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

Closing (ESR-0063 WP12, EBG-0213): every local model request runs inside
`KeepAlive`, which records each model JARVIS has asked Ollama to keep and counts
the requests still running. As soon as JARVIS starts closing, every later
request asks for 0 instead, every recorded model is let go, and the unload is
repeated while a request is still running and once after the last one ends:
Ollama lets a busy model go when its request ends or is cut off, so a reply in
progress when the app is closed no longer leaves gigabytes loaded.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager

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
# While a request is still running after closing began, the unload is sent again
# this often, so a model whose load finishes after closing began is let go too
# (EIP-ESR0063-012 C2; probe C).
REPEAT_UNLOAD_SECONDS = 0.5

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


Target = tuple[str, str]


def _target(endpoint: str, model: str) -> Target:
    return (endpoint.rstrip("/"), model)


def _post_generate(transport: Transport, endpoint: str, body: dict[str, object], timeout: float) -> bool:
    try:
        raw = transport(f"{endpoint}/api/generate", json.dumps(body).encode("utf-8"), timeout)
        payload = json.loads(raw)
    except (OSError, urllib.error.URLError, TimeoutError, ValueError, http.client.HTTPException) as error:
        logger.info("A local model could not be loaded or let go (%s).", type(error).__name__)
        return False
    return isinstance(payload, dict) and not payload.get("error")


class KeepAlive:
    """What JARVIS has asked Ollama to keep loaded, and letting it all go on
    closing (EIP-ESR0063-012 C1-C3).

    `scope(endpoint, model)` wraps one request: it gives the `keep_alive` value
    to send (-1 while JARVIS runs, 0 once closing has begun), records the model
    when it sends -1, and counts the request as running until the block ends,
    however it ends. The lock is never held across a network call.
    """

    def __init__(
        self,
        transport: Transport | None = None,
        start_thread: Callable[[Callable[[], None]], None] | None = None,
        repeat_seconds: float = REPEAT_UNLOAD_SECONDS,
    ) -> None:
        self._transport = transport or _default_transport
        self._start_thread = start_thread or self._daemon_thread
        self._repeat_seconds = repeat_seconds
        self._lock = threading.Lock()
        self._changed = threading.Condition(self._lock)
        self._pinned: dict[Target, None] = {}  # every model ever sent -1, in order
        self._running = 0
        self._closing = False
        # A request was running when closing began, or started after it (C3).
        self._busy_after_close = False
        self._finished = False

    @staticmethod
    def _daemon_thread(target: Callable[[], None]) -> None:
        threading.Thread(target=target, name="jarvis-model-let-go", daemon=True).start()

    @property
    def closing(self) -> bool:
        with self._lock:
            return self._closing

    @property
    def pinned(self) -> tuple[Target, ...]:
        with self._lock:
            return tuple(self._pinned)

    @property
    def running(self) -> int:
        with self._lock:
            return self._running

    @contextmanager
    def scope(self, endpoint: str, model: str) -> Iterator[int]:
        with self._lock:
            closing = self._closing
            if closing:
                self._busy_after_close = True
            else:
                self._pinned.setdefault(_target(endpoint, model), None)
            self._running += 1
        try:
            yield 0 if closing else KEEP_ALIVE_WHILE_RUNNING
        finally:
            with self._lock:
                self._running -= 1
                self._changed.notify_all()

    def __call__(self, endpoint: str, model: str) -> contextlib.AbstractContextManager[int]:
        return self.scope(endpoint, model)

    def _unload(self, targets: Iterable[Target]) -> None:
        """Every target at once, within `UNLOAD_TIMEOUT_SECONDS` in all
        (ESR-0063 WP7, EIP-ESR0063-007 F5)."""

        threads = [
            threading.Thread(
                target=_post_generate,
                args=(self._transport, endpoint, {"model": model, "keep_alive": 0}, UNLOAD_TIMEOUT_SECONDS),
                name="jarvis-model-unload",
                daemon=True,
            )
            for endpoint, model in dict.fromkeys(targets)
        ]
        for thread in threads:
            thread.start()
        deadline = time.monotonic() + UNLOAD_TIMEOUT_SECONDS
        for thread in threads:
            thread.join(max(0.0, deadline - time.monotonic()))

    def close(self, extra: Iterable[Target] = ()) -> None:
        """Closing has begun (C2): every later request sends 0, everything
        recorded (and `extra`) is let go now, and again every
        `REPEAT_UNLOAD_SECONDS` while a request is still running, and once more
        when the last one ends. A second call does nothing."""

        extra = tuple(_target(endpoint, model) for endpoint, model in extra)
        with self._lock:
            if self._closing:
                return
            self._closing = True
            busy = self._running > 0
            self._busy_after_close = busy
            targets = (*self._pinned, *extra)
        self._unload(targets)
        if busy:
            try:
                self._start_thread(lambda: self._follow(extra))
            except Exception as error:  # noqa: BLE001 - closing must not fail; the exit unload still runs (C3)
                logger.info("The repeated unload could not start (%s).", type(error).__name__)

    def _follow(self, extra: tuple[Target, ...]) -> None:
        while True:
            with self._lock:
                if self._running > 0:
                    self._changed.wait(self._repeat_seconds)
                done = self._running == 0
                targets = (*self._pinned, *extra)
            self._unload(targets)
            if done:
                return

    def finish(self, extra: Iterable[Target] = ()) -> None:
        """The last unload, as the backend exits (C3): only if closing never
        began here, or a request was running when it began or started after,
        so an idle close sends one unload, not two."""

        extra = tuple(_target(endpoint, model) for endpoint, model in extra)
        with self._lock:
            if self._finished or (self._closing and not self._busy_after_close):
                self._finished = True
                return
            self._finished = True
            self._closing = True
            targets = (*self._pinned, *extra)
        self._unload(targets)


class ModelWarmup:
    """Loads the chat model and the checker in the background, once at a time."""

    def __init__(
        self,
        endpoint: str,
        current_model: Callable[[], str],
        moderation: ModerationService | None = None,
        transport: Transport | None = None,
        start_thread: Callable[[Callable[[], None]], None] | None = None,
        keep_alive: KeepAlive | None = None,
    ) -> None:
        self._endpoint = checked_http_url(endpoint).rstrip("/")
        self._current_model = current_model
        self._moderation = moderation
        self._transport = transport or _default_transport
        self._start_thread = start_thread or self._daemon_thread
        # The runtime's, shared with the conversation and the checker (C1); a
        # test without one gets its own.
        self._keep_alive = keep_alive or KeepAlive(self._transport)
        self._lock = threading.Lock()
        self._state = IDLE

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

    @property
    def keep_alive(self) -> KeepAlive:
        return self._keep_alive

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
        with self._keep_alive.scope(self._endpoint, model) as keep_alive:
            chat_ok = _post_generate(
                self._transport,
                self._endpoint,
                {"model": model, "prompt": "", "keep_alive": keep_alive, "options": {"num_ctx": DEFAULT_NUM_CTX}},
                LOAD_TIMEOUT_SECONDS,
            )
        if self._keep_alive.closing:
            # JARVIS began closing during the load: never start the checker's
            # (EIP-ESR0063-012 C2, Antigravity M2a).
            with self._lock:
                self._state = FAILED
            return
        checker_ok = self._moderation.prewarm() if self._moderation is not None else True
        with self._lock:
            self._state = READY if chat_ok and checker_ok else FAILED

    def _also_let_go(self) -> list[Target]:
        """The checker and the chosen model, let go on closing even if never
        recorded: an unload of a model that is not loaded does nothing."""

        # The checker at moderation's own address, which can differ from the
        # conversation model's (ESR-0063 WP10 C7).
        extra: list[Target] = []
        if self._moderation is not None:
            extra.append((self._moderation.endpoint, self._moderation.model))
        try:
            model = self._current_model()
        except Exception as error:  # noqa: BLE001 - closing must not fail
            logger.info("The chosen model could not be read on closing (%s).", type(error).__name__)
        else:
            if model:
                extra.append((self._endpoint, model))
        return extra

    def close(self) -> None:
        """JARVIS has begun closing (EIP-ESR0063-012 C2): let every model go now
        and keep doing so until the last request ends."""

        self._keep_alive.close(self._also_let_go())

    def unload(self) -> None:
        """The last unload as the backend exits (C3; best effort, quick)."""

        self._keep_alive.finish(self._also_let_go())


__all__ = ["FAILED", "IDLE", "LOADING", "READY", "KeepAlive", "ModelWarmup"]
