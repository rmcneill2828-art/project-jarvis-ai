"""Safety events (ESR-0061 WP6b, EIP-ESR0061-006 M5).

When moderation blocks a Child's or Guest's turn, one row is kept: the
category label, whether the message or the reply was blocked, the time and the
profile. **Never the text** (D23). A parent cannot act on "an event happened",
so the profile is kept; the audit log stays free of profile ids, which is why
these live here, in the identity database, and not in the audit log.

Pruned by the same retention days as the activity log (`prune_older_than`,
registered with the retention service) and deleted with the profile on erasure.

"Safety checker changed" (ESR-0063 WP10 C4) describes the computer, not the
conversation, and every turn would repeat it: it is kept at most once an hour
for each profile, on every path that records events.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from jarvis.identity.store import ProfileStore

# Labels kept at most once an hour per profile; equal to
# `moderation.CHECKER_CHANGED` (a test keeps the two equal).
ONCE_AN_HOUR = frozenset({"checker_changed"})


class SafetyEventStore:
    def __init__(self, store: ProfileStore, clock: Callable[[], datetime] | None = None) -> None:
        self._store = store
        self._clock = clock or (lambda: datetime.now(UTC))

    def record(self, profile_id: str | None, category: str, direction: str) -> None:
        now = self._clock()
        with self._store.transaction() as connection:
            if category in ONCE_AN_HOUR:
                since = (now - timedelta(hours=1)).isoformat()
                recent = connection.execute(
                    "SELECT 1 FROM safety_events WHERE profile_id IS ? AND category = ? AND at > ? LIMIT 1",
                    (profile_id, category, since),
                ).fetchone()
                if recent is not None:
                    return
            connection.execute(
                "INSERT INTO safety_events (profile_id, category, direction, at) VALUES (?, ?, ?, ?)",
                (profile_id, category, direction, now.isoformat()),
            )

    def list_for_profile(self, profile_id: str) -> list[dict[str, str]]:
        with self._store.transaction() as connection:
            rows = connection.execute(
                "SELECT category, direction, at FROM safety_events WHERE profile_id = ? ORDER BY id", (profile_id,)
            ).fetchall()
        return [{"category": row[0], "direction": row[1], "at": row[2]} for row in rows]

    def daily_counts(self, profile_id: str | None) -> list[dict[str, object]]:
        """How many turns were stopped, per day, category and side, newest day
        first (the Administrator's view, WP6d 6.7). `None` means turns taken
        with nobody signed in (moderated as a Guest). Counts only: there is no
        text to show, because none is kept."""

        where = "profile_id IS NULL" if profile_id is None else "profile_id = ?"
        with self._store.transaction() as connection:
            rows = connection.execute(
                "SELECT substr(at, 1, 10) AS day, category, direction, COUNT(*) FROM safety_events "
                f"WHERE {where} GROUP BY day, category, direction ORDER BY day DESC, category, direction",
                () if profile_id is None else (profile_id,),
            ).fetchall()
        return [{"day": row[0], "category": row[1], "direction": row[2], "count": int(row[3])} for row in rows]

    def count(self) -> int:
        with self._store.transaction() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM safety_events").fetchone()[0])

    def delete_for_profile(self, profile_id: str) -> int:
        with self._store.transaction() as connection:
            return connection.execute("DELETE FROM safety_events WHERE profile_id = ?", (profile_id,)).rowcount

    def prune_older_than(self, days: int) -> int:
        cutoff = (self._clock() - timedelta(days=days)).isoformat()
        with self._store.transaction() as connection:
            return connection.execute("DELETE FROM safety_events WHERE at < ?", (cutoff,)).rowcount
