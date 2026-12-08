"""Applying the audit retention setting (ESR-0061 WP5b, EIP-ESR0061-005 6.4).

Runs once at start and once a day while the backend runs, and immediately when
an Administrator changes the setting. Counts only; never any content.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from jarvis.shared.settings import SettingsStore
from sentinel.audit import JsonAuditRecorder, PruneResult

logger = logging.getLogger(__name__)

PRUNE_INTERVAL_SECONDS = 24 * 60 * 60


class RetentionService:
    def __init__(self, recorder: JsonAuditRecorder, settings: SettingsStore) -> None:
        self._recorder = recorder
        self._settings = settings
        self._last: PruneResult | None = None
        self._lock = threading.Lock()
        # Other records kept for the same number of days (ESR-0061 WP6b: the
        # safety events in the identity database). Each takes the days.
        self._extra_pruners: list[Callable[[int], object]] = []
        # Records with their own fixed retention, never the setting (ESR-0063
        # WP2: the PIN history, 365 days - an Administrator, perhaps a child
        # after a reset, must not be able to shorten it).
        self._fixed_pruners: list[Callable[[], object]] = []

    def add_pruner(self, prune: Callable[[int], object]) -> None:
        """Prune another record by the same retention setting."""

        self._extra_pruners.append(prune)

    def add_fixed_pruner(self, prune: Callable[[], object]) -> None:
        """Prune a record that keeps its own fixed retention (no days passed)."""

        self._fixed_pruners.append(prune)

    @property
    def settings(self) -> SettingsStore:
        return self._settings

    def run_once(self) -> PruneResult | None:
        """Prune now. A failure is logged by type and does not stop the backend,
        and one record failing never stops the others being pruned (EBG-0181:
        a failed audit prune used to skip the safety events)."""

        result: PruneResult | None
        try:
            result = self._recorder.prune_older_than(self._settings.retention_days())
        except Exception as exc:  # noqa: BLE001 - retention must never take the backend down
            logger.warning("Audit retention could not run (%s).", type(exc).__name__)
            result = None
        for prune in list(self._extra_pruners):
            try:
                prune(self._settings.retention_days())
            except Exception as exc:  # noqa: BLE001 - retention must never take the backend down
                logger.warning("A retention pruner could not run (%s).", type(exc).__name__)
        for fixed in list(self._fixed_pruners):
            try:
                fixed()
            except Exception as exc:  # noqa: BLE001 - retention must never take the backend down
                logger.warning("A fixed retention pruner could not run (%s).", type(exc).__name__)
        if result is not None:
            with self._lock:
                self._last = result
        return result

    def last_result(self) -> PruneResult | None:
        with self._lock:
            return self._last

    def run_forever(self, stop_event: threading.Event, interval_seconds: float = PRUNE_INTERVAL_SECONDS) -> None:
        """Prune at start, then every `interval_seconds`, until `stop_event` is set."""

        self.run_once()
        while not stop_event.wait(interval_seconds):
            self.run_once()


__all__ = ["PRUNE_INTERVAL_SECONDS", "RetentionService"]
