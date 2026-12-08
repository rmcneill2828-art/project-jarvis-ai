"""User identity/profile storage layer (GAM-0001 Section 8.1, EIP-ESR0046-001).

SQLite-backed, mirroring `jarvis/memory/store.py`'s proven `_transaction()`
pattern (commit/rollback via the connection's own context manager, explicit
close in `finally` - `jarvis/memory/store.py`'s own docstring records a real
Windows file-lock `PermissionError` this exact pattern was written to fix).

Deliberately does not implement authentication, memory scoping or role
enforcement - see EIP-ESR0046-001 Section 8. A profile here is a named,
role-tagged identity a household member selects, not a secured login.
"""

from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from jarvis.shared.errors import ClientFacingValueError
from jarvis.shared.schema_migrations import apply_migrations, connect, scrub

# Schema history (EBG-0147, ESR-0059 WP12) - see PERSONAL_MEMORY_MIGRATIONS
# in jarvis/memory/store.py for the rules. Migration 1 is the original
# ESR-0046 schema.
PROFILE_MIGRATIONS: tuple[tuple[str, ...], ...] = (
    (
        """
        CREATE TABLE IF NOT EXISTS profiles (
            id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS active_profile (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            profile_id TEXT NOT NULL
        )
        """,
    ),
    # Migration 2 (ESR-0061 WP3b, EBG-0110 backend): whether a profile's
    # retained memory notes may accompany a question escalated to the cloud.
    # Off for every profile, existing ones included.
    ("ALTER TABLE profiles ADD COLUMN share_memory_with_cloud INTEGER NOT NULL DEFAULT 0",),
    # Migration 3 (ESR-0061 WP6a, EIP-ESR0061-006 6.1): the household's one
    # Administrator PIN, held only as a scrypt hash, with its persisted
    # lock-out; and the notices the next Administrator sign-in shows (the PIN
    # was set, the PIN was reset). Never the PIN itself.
    (
        """
        CREATE TABLE IF NOT EXISTS admin_pin (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            salt BLOB NOT NULL,
            pin_hash BLOB NOT NULL,
            scrypt_n INTEGER NOT NULL,
            scrypt_r INTEGER NOT NULL,
            scrypt_p INTEGER NOT NULL,
            set_at TEXT NOT NULL,
            failed_count INTEGER NOT NULL DEFAULT 0,
            locked_until TEXT,
            wrong_since_signin INTEGER NOT NULL DEFAULT 0,
            last_wrong_at TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS pin_notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            at TEXT NOT NULL,
            detail TEXT
        )
        """,
    ),
    # Migration 4 (ESR-0061 WP6b, EIP-ESR0061-006 M5): safety events - a
    # category label, input or output, the time and the profile. Never any
    # text. Pruned with the audit retention setting, deleted with the profile.
    (
        """
        CREATE TABLE IF NOT EXISTS safety_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT,
            category TEXT NOT NULL,
            direction TEXT NOT NULL,
            at TEXT NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS safety_events_at ON safety_events (at)",
    ),
    # Migration 5 (ESR-0061 WP6c, EIP-ESR0061-006 C1, C2, 6.6): an
    # Administrator's consent for a Child profile to ask Claude, and the
    # child's own acknowledgement. Revoked rows are kept (who allowed what,
    # when), deleted with the child's profile.
    (
        """
        CREATE TABLE IF NOT EXISTS child_consents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL,
            consented_by TEXT NOT NULL,
            scope TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            acknowledged_at TEXT,
            revoked_at TEXT
        )
        """,
        "CREATE INDEX IF NOT EXISTS child_consents_profile ON child_consents (profile_id)",
    ),
    # Migration 6 (ESR-0061 WP6d, EIP-ESR0061-006 D1, 6.7): when a Child
    # profile said it understood the first-use explanation. One row per
    # profile, deleted with it.
    (
        """
        CREATE TABLE IF NOT EXISTS child_disclosures (
            profile_id TEXT PRIMARY KEY,
            acknowledged_at TEXT NOT NULL
        )
        """,
    ),
    # Migration 7 (ESR-0063 WP2, EIP-ESR0063-002 P1, EBG-0195): the PIN
    # history the app cannot clear - PIN set, changed or reset, wrong tries,
    # an Administrator added, a child allowed to ask Claude. Profile ids only,
    # never a name (replaced with the marker "erased" when that profile is
    # erased; NULL means no profile, a command-line reset); pruned at a fixed
    # 365 days. Never the PIN or any text.
    (
        """
        CREATE TABLE IF NOT EXISTS pin_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            at TEXT NOT NULL,
            profile_id TEXT,
            subject_profile_id TEXT,
            after_reset INTEGER NOT NULL DEFAULT 0,
            count INTEGER
        )
        """,
        "CREATE INDEX IF NOT EXISTS pin_history_at ON pin_history (at)",
    ),
)

HOUSEHOLD_ROLES = ("Administrator", "Adult", "Child", "Guest")

_ACTIVE_PROFILE_ROW_ID = 1
_PROFILE_COLUMNS = "id, display_name, role, created_at, share_memory_with_cloud"


def _profile_from_row(row: tuple) -> ProfileRecord:
    return ProfileRecord(
        id=row[0],
        display_name=row[1],
        role=row[2],
        created_at=datetime.fromisoformat(row[3]),
        share_memory_with_cloud=bool(row[4]),
    )


@dataclass(frozen=True)
class ProfileRecord:
    """A single local Guardian profile: a display name and a household role.

    `role` must be one of GAM-0001 Section 8.1's four Household Role Model
    values. No credential field exists here by design (EIP-ESR0046-001
    Section 8 exclusion 2).
    """

    id: str
    display_name: str
    role: str
    created_at: datetime
    # Whether this profile's retained memory notes may be sent to the cloud
    # provider with an escalated question (EBG-0110). False unless an
    # Administrator turned it on.
    share_memory_with_cloud: bool = False

    def __post_init__(self) -> None:
        if self.role not in HOUSEHOLD_ROLES:
            msg = f"Profile role must be one of {HOUSEHOLD_ROLES}, got {self.role!r}."
            raise ClientFacingValueError(msg)


class ProfileStore:
    """SQLite-backed store for local Guardian profiles and the active selection.

    `profiles` holds every created profile. `active_profile` is a single-row
    table recording the currently selected profile id, persisted so the
    selection survives a process restart.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        apply_migrations(db_path, PROFILE_MIGRATIONS, "profile")

    def _connect(self) -> sqlite3.Connection:
        return connect(self._db_path)

    def scrub(self) -> bool:
        """Leave no copy of deleted data in the files (ESR-0062 WP5, see
        `jarvis.shared.schema_migrations.scrub`)."""

        return scrub(self._db_path)

    @contextlib.contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Open a connection, commit/rollback via its own context manager, and
        always close it afterward.

        `sqlite3.Connection.__exit__` only commits or rolls back the
        transaction - it never closes the connection. Using `with
        self._connect() as connection:` alone leaks a file handle on every
        call, which on Windows manifests as the database file staying locked
        even after the operation returns (the same issue documented and
        fixed for the Personal Memory store, `jarvis/memory/store.py`).
        """

        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def transaction(self) -> contextlib.AbstractContextManager[sqlite3.Connection]:
        """`_transaction` for the identity database's other tables (the
        Administrator PIN), which share this file and its migrations."""

        return self._transaction()

    @contextlib.contextmanager
    def write_transaction(self) -> Iterator[sqlite3.Connection]:
        """A transaction that takes the write lock before its first read
        (`BEGIN IMMEDIATE`), for read-check-update sequences that must not
        interleave with another writer: the Administrator PIN's lock-out
        (`jarvis/identity/admin_pin.py`)."""

        connection = self._connect()
        try:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                yield connection
        finally:
            connection.close()

    def create(
        self,
        record: ProfileRecord,
        also: Callable[[sqlite3.Connection], None] | None = None,
    ) -> ProfileRecord:
        """Create a new profile. `also`, if given, runs on the same connection,
        inside the same transaction (the PIN history line for a new
        Administrator, ESR-0063 WP2)."""

        with self._transaction() as connection:
            if also is not None:
                also(connection)
            connection.execute(
                """
                INSERT INTO profiles (id, display_name, role, created_at, share_memory_with_cloud)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.display_name,
                    record.role,
                    record.created_at.isoformat(),
                    int(record.share_memory_with_cloud),
                ),
            )
        return record

    def list_all(self) -> tuple[ProfileRecord, ...]:
        """Return every stored profile, oldest first."""

        with self._transaction() as connection:
            rows = connection.execute(
                f"SELECT {_PROFILE_COLUMNS} FROM profiles ORDER BY created_at"
            ).fetchall()
        return tuple(_profile_from_row(row) for row in rows)

    def get(self, profile_id: str) -> ProfileRecord | None:
        """Return a single profile by id, or None if not found."""

        with self._transaction() as connection:
            row = connection.execute(
                f"SELECT {_PROFILE_COLUMNS} FROM profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
        return None if row is None else _profile_from_row(row)

    def delete(self, profile_id: str) -> bool:
        """Delete one profile (ESR-0061 WP5c, EIP-ESR0061-005 6.6); return whether
        one was deleted. If it was the stored active profile, that pointer is
        removed in the same transaction, so nothing is left pointing at it."""

        with self._transaction() as connection:
            connection.execute("DELETE FROM active_profile WHERE profile_id = ?", (profile_id,))
            cursor = connection.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
            return cursor.rowcount > 0

    def set_share_memory_with_cloud(self, profile_id: str, enabled: bool) -> bool:
        """Set the cloud memory-sharing flag; return False if no such profile."""

        with self._transaction() as connection:
            cursor = connection.execute(
                "UPDATE profiles SET share_memory_with_cloud = ? WHERE id = ?",
                (int(enabled), profile_id),
            )
        return cursor.rowcount > 0

    def set_active(self, profile_id: str) -> None:
        """Persist `profile_id` as the currently active profile.

        Does not itself validate that `profile_id` refers to an existing
        profile - callers (`ProfileService`) are responsible for that check,
        matching `PersonalMemoryStore.add()`'s existing division of
        responsibility between store-level referential-integrity checks and
        service-level business rules.
        """

        with self._transaction() as connection:
            connection.execute(
                """
                INSERT INTO active_profile (id, profile_id) VALUES (?, ?)
                ON CONFLICT(id) DO UPDATE SET profile_id = excluded.profile_id
                """,
                (_ACTIVE_PROFILE_ROW_ID, profile_id),
            )

    def clear_active(self) -> None:
        """Forget the active profile, so the next start has none selected."""

        with self._transaction() as connection:
            connection.execute("DELETE FROM active_profile WHERE id = ?", (_ACTIVE_PROFILE_ROW_ID,))

    def get_active(self) -> ProfileRecord | None:
        """Return the currently active profile, or None if none has ever been
        selected, or the previously-active profile has since been deleted.

        Deletion is not authorised by this package (EIP-ESR0046-001 Section 8
        exclusion 5), so the latter case is defensive only.
        """

        with self._transaction() as connection:
            row = connection.execute(
                "SELECT profile_id FROM active_profile WHERE id = ?",
                (_ACTIVE_PROFILE_ROW_ID,),
            ).fetchone()
        if row is None:
            return None
        return self.get(row[0])


def utc_now() -> datetime:
    """Return the current UTC time, timezone-aware."""

    return datetime.now(UTC)
