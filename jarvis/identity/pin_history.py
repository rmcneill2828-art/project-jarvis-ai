"""The household's PIN history (ESR-0063 WP2, EIP-ESR0063-002 P1, EBG-0195).

A record the app cannot clear of what happened to the Administrator PIN and
the decisions that depend on it: the PIN set, changed or reset; wrong tries;
an Administrator added; a child allowed to ask Claude. The one-time sign-in
notices (`pin_notices`) are a prompt and are handed over once; this is the
record, so that a reset followed by a sign-in that clears those notices - by
anyone who can use the computer's account, perhaps a child - can no longer
hide the reset from the parent.

Rules:

* Every line is written **in the same transaction** as the event it records
  (`insert`, given the event's own connection).
* Only profile **ids** are stored, never a name: the name is looked up when
  shown, so erasing a profile leaves no name behind (`forget_profile` replaces
  the id with `ERASED`, a fixed marker that is neither an id nor a name; the
  line stays and reads "a profile since erased"). NULL means there was no
  profile at all - a reset from the command line.
* Nothing deletes lines except age: a fixed 365 days (`prune`), not the audit
  retention setting, which an Administrator - perhaps the child, after a reset
  - could shorten.
* Never the PIN, its hash or any conversation text.

What it is not: like the PIN itself, no defence against a person who edits the
database file directly (EIP-ESR0061-006 Section 7).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from jarvis.identity.store import ProfileStore

KIND_SET = "pinSet"
KIND_CHANGED = "pinChanged"
KIND_RESET = "pinReset"
KIND_WRONG_TRIES = "wrongTries"
KIND_ADMINISTRATOR_ADDED = "administratorAdded"
KIND_CHILD_CONSENT_GRANTED = "childConsentGranted"
KINDS = (KIND_SET, KIND_CHANGED, KIND_RESET, KIND_WRONG_TRIES, KIND_ADMINISTRATOR_ADDED, KIND_CHILD_CONSENT_GRANTED)

# Lines that are always shown one by one; the rest are grouped when they run
# together, so many wrong tries or changes can never bury a reset (P4).
ALWAYS_SHOWN = frozenset({KIND_SET, KIND_RESET, KIND_ADMINISTRATOR_ADDED, KIND_CHILD_CONSENT_GRANTED})

RETENTION_DAYS = 365

# What an erased profile's id becomes (P6).
ERASED = "erased"
RESET_VISIBLE_DAYS = 30


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()


def insert(
    connection: sqlite3.Connection,
    kind: str,
    at: str,
    *,
    profile_id: str | None = None,
    subject_profile_id: str | None = None,
    after_reset: bool = False,
    count: int | None = None,
) -> None:
    """Write one line on the event's own connection (its transaction)."""

    if kind not in KINDS:
        msg = f"Unknown PIN history kind {kind!r}."
        raise ValueError(msg)
    connection.execute(
        """
        INSERT INTO pin_history (kind, at, profile_id, subject_profile_id, after_reset, count)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (kind, at, profile_id, subject_profile_id, int(after_reset), count),
    )


def latest_is_reset(connection: sqlite3.Connection) -> bool:
    """Whether the most recent set-or-reset line is a reset: a PIN set now is
    'set after a reset' (review M4), whoever sets it."""

    row = connection.execute(
        "SELECT kind FROM pin_history WHERE kind IN (?, ?) ORDER BY id DESC LIMIT 1",
        (KIND_SET, KIND_RESET),
    ).fetchone()
    return row is not None and row[0] == KIND_RESET


def latest_reset_at(connection: sqlite3.Connection) -> str | None:
    row = connection.execute(
        "SELECT at FROM pin_history WHERE kind = ? ORDER BY id DESC LIMIT 1", (KIND_RESET,)
    ).fetchone()
    return None if row is None else str(row[0])


def current_set_after_reset(connection: sqlite3.Connection) -> bool:
    """Whether the PIN in use now descends from a PIN set after a reset. A
    later change does not clear it: whoever set the PIN after the reset knows
    it, so a change proves nothing about who that was (WP2 post-commit review,
    Antigravity M1 - the child could reset, set their own and change it once).
    Only a new set clears it, and a set happens only after a reset or as the
    household's first PIN. How alarming it looks is the screen's: red for 30
    days after the reset, then plain."""

    row = connection.execute(
        "SELECT after_reset FROM pin_history WHERE kind IN (?, ?) ORDER BY id DESC LIMIT 1",
        (KIND_SET, KIND_RESET),
    ).fetchone()
    return row is not None and bool(row[0])


class PinHistory:
    """Reading, pruning and erasure handling for `pin_history`."""

    def __init__(self, store: ProfileStore, clock: Callable[[], datetime] | None = None) -> None:
        self._store = store
        self._clock = clock or (lambda: datetime.now(UTC))

    def lines(self) -> list[dict[str, Any]]:
        """Every line within the retention period, newest first, with profile
        ids (not names): the caller resolves names."""

        cutoff = iso(self._clock() - timedelta(days=RETENTION_DAYS))
        with self._store.transaction() as connection:
            rows = connection.execute(
                """
                SELECT kind, at, profile_id, subject_profile_id, after_reset, count
                FROM pin_history WHERE at >= ? ORDER BY id DESC
                """,
                (cutoff,),
            ).fetchall()
        return [
            {
                "kind": kind,
                "at": at,
                "profileId": profile_id,
                "subjectProfileId": subject,
                "afterReset": bool(after_reset),
                "count": count,
            }
            for kind, at, profile_id, subject, after_reset, count in rows
        ]

    def grouped(self) -> list[dict[str, Any]]:
        """`lines`, with each run of wrong tries or changes folded into one
        entry (total count, first and last time). Sets, resets, Administrators
        added and consents granted are never folded (P4)."""

        entries: list[dict[str, Any]] = []
        for line in self.lines():
            previous = entries[-1] if entries else None
            if (
                line["kind"] not in ALWAYS_SHOWN
                and previous is not None
                and previous["kind"] == line["kind"]
            ):
                # Newest first: this line is older than the group so far.
                previous["firstAt"] = line["at"]
                previous["occurrences"] += 1
                if line["kind"] == KIND_WRONG_TRIES:
                    previous["count"] = (previous["count"] or 0) + (line["count"] or 0)
                continue
            entries.append({**line, "firstAt": line["at"], "occurrences": 1})
        return entries

    def recent_reset_at(self) -> str | None:
        """The latest reset, if within the last 30 days (P3)."""

        with self._store.transaction() as connection:
            at = latest_reset_at(connection)
        if at is None:
            return None
        try:
            moment = datetime.fromisoformat(at)
        except ValueError:
            return None
        if self._clock() - moment > timedelta(days=RESET_VISIBLE_DAYS):
            return None
        return at

    def prune(self, days: int = RETENTION_DAYS) -> int:
        """Remove lines older than the fixed retention (the argument exists for
        tests only; the backend never passes the audit setting here)."""

        cutoff = iso(self._clock() - timedelta(days=days))
        with self._store.transaction() as connection:
            removed = connection.execute("DELETE FROM pin_history WHERE at < ?", (cutoff,)).rowcount
        if removed:
            self._store.scrub()
        return removed

    def forget_profile(self, profile_id: str, display_name: str | None = None) -> int:
        """Erasure (P6): the lines stay, the erased profile's id becomes
        `ERASED`. An unread "PIN set" notice naming it - by id, or by name in
        one left from before the history - is changed the same way
        (implementation review M2). The caller's erasure then scrubs the file."""

        with self._store.transaction() as connection:
            connection.execute(
                "UPDATE pin_notices SET detail = ? WHERE kind = ? AND detail IN (?, ?)",
                (ERASED, KIND_SET, profile_id, display_name if display_name is not None else profile_id),
            )
            first = connection.execute(
                "UPDATE pin_history SET profile_id = ? WHERE profile_id = ?", (ERASED, profile_id)
            ).rowcount
            second = connection.execute(
                "UPDATE pin_history SET subject_profile_id = ? WHERE subject_profile_id = ?", (ERASED, profile_id)
            ).rowcount
        return first + second


__all__ = [
    "ALWAYS_SHOWN",
    "ERASED",
    "KINDS",
    "KIND_ADMINISTRATOR_ADDED",
    "KIND_CHANGED",
    "KIND_CHILD_CONSENT_GRANTED",
    "KIND_RESET",
    "KIND_SET",
    "KIND_WRONG_TRIES",
    "RESET_VISIBLE_DAYS",
    "RETENTION_DAYS",
    "PinHistory",
    "current_set_after_reset",
    "insert",
    "latest_is_reset",
    "latest_reset_at",
]
