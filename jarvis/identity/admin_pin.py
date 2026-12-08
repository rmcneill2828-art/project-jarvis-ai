"""The household's Administrator PIN (ESR-0061 WP6a, EIP-ESR0061-006 P1, 6.1).

One PIN per household, held only as an `hashlib.scrypt` hash with a random
salt in the identity database. It is compared in constant time and is never
logged, returned or placed in an error message.

Wrong tries are rate limited: after 5 wrong tries in a row the PIN is refused
for 30 seconds, doubling with each further batch of 5, up to 10 minutes. The
count and the lock time are stored, so restarting JARVIS does not reset them.
While locked, a PIN is not even checked, so a lock-out cannot be guessed
through.

A child can therefore delay the Administrator by guessing. The design accepts
that and makes it visible: the wrong tries are counted for the next
Administrator sign-in, which is told how many there were and when the last one
was (`take_notices`). Setting the PIN and resetting it from the command line
(`jarvis/tools/reset_admin_pin.py`) are recorded the same way.

Those sign-in notices are handed over once. Because a reset removes the PIN,
anyone who can use the computer's account - perhaps a child - could reset it,
sign in as the Administrator, clear the notices and set a PIN of their own. So
every PIN event is also written to the PIN history (`pin_history.py`), which
the app cannot clear (ESR-0063 WP2, EBG-0195); a reset is shown again at every
Administrator sign-in for 30 days; and `status` - shown on the PIN prompt to
anyone, including a parent who has been locked out - says when the PIN was last
set and last reset.

What a PIN is not: it stops someone switching up inside the app. It is not a
defence against a person who can open the computer's files (EIP-ESR0061-006
Section 7).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from jarvis.identity import pin_history
from jarvis.identity.store import ProfileStore
from jarvis.shared.errors import ClientFacingPermissionError, ClientFacingValueError

PIN_PATTERN = re.compile(r"[0-9]{6,12}")
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
HASH_BYTES = 32
TRIES_PER_BATCH = 5
FIRST_LOCK_SECONDS = 30
MAX_LOCK_SECONDS = 600

NOTICE_SET = "pinSet"
NOTICE_RESET = "pinReset"
NOTICE_WRONG_TRIES = "wrongTries"

# Fixed wording: a refusal never echoes what was typed.
PIN_SHAPE_MESSAGE = "The PIN must be 6 to 12 digits."
WRONG_PIN_MESSAGE = "That PIN is not right."


def lock_seconds_for(failed_count: int) -> int:
    """How long a lock-out lasts after `failed_count` wrong tries in a row, or
    0 when this try does not start one. 5 tries give 30 seconds, 10 give 60,
    15 give 120, and so on, never more than 10 minutes."""

    if failed_count <= 0 or failed_count % TRIES_PER_BATCH != 0:
        return 0
    batch = failed_count // TRIES_PER_BATCH
    return min(FIRST_LOCK_SECONDS * 2 ** (batch - 1), MAX_LOCK_SECONDS)


def validate_pin_shape(pin: object) -> str:
    """The PIN as given, if it is 6 to 12 ASCII digits; otherwise a fixed
    refusal that does not repeat the input."""

    if not isinstance(pin, str) or PIN_PATTERN.fullmatch(pin) is None:
        raise ClientFacingValueError(PIN_SHAPE_MESSAGE)
    return pin


def _hash(pin: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(pin.encode("ascii"), salt=salt, n=n, r=r, p=p, dklen=HASH_BYTES)


def _iso(moment: datetime) -> str:
    return moment.isoformat()


def _parse(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


LOCKED_MESSAGE_START = "Too many wrong tries."


def _locked_refusal(seconds: int) -> ClientFacingPermissionError:
    """Refused because of the lock-out; says how long to wait. A plain
    `ClientFacingPermissionError`, so the reply reads "PermissionError: ..."
    like every other refusal (`public_type_name`)."""

    refusal = ClientFacingPermissionError(f"{LOCKED_MESSAGE_START} Try again in {seconds} seconds.")
    refusal.locked_for_seconds = seconds  # type: ignore[attr-defined]
    return refusal


def _wrong_pin_refusal(locked_for_seconds: int) -> ClientFacingPermissionError:
    """Refused because the PIN did not match. The message is fixed and never
    repeats what was typed; it says when this try started a lock-out."""

    if locked_for_seconds:
        message = f"{WRONG_PIN_MESSAGE} Too many wrong tries: try again in {locked_for_seconds} seconds."
    else:
        message = f"{WRONG_PIN_MESSAGE} Try again."
    refusal = ClientFacingPermissionError(message)
    refusal.locked_for_seconds = locked_for_seconds  # type: ignore[attr-defined]
    return refusal


@dataclass(frozen=True)
class PinStatus:
    is_set: bool
    locked_for_seconds: int
    # Shown on the PIN prompt to anyone (EIP-ESR0063-002 P2): times only, never
    # the PIN, a hash or a name.
    last_set_at: str | None = None
    last_reset_at: str | None = None
    set_after_reset: bool = False

    def to_payload(self) -> dict[str, Any]:
        return {
            "set": self.is_set,
            "locked": self.locked_for_seconds > 0,
            "lockedForSeconds": self.locked_for_seconds,
            "lastSetAt": self.last_set_at,
            "lastResetAt": self.last_reset_at,
            "setAfterReset": self.set_after_reset,
        }


class AdminPin:
    """The household PIN over the identity database's `admin_pin` table."""

    def __init__(self, store: ProfileStore, clock: Callable[[], datetime] | None = None) -> None:
        self._store = store
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def clock(self) -> Callable[[], datetime]:
        """The clock PIN events are timed by; the PIN history shares it."""

        return self._clock

    def _locked_for(self, locked_until: str | None, now: datetime) -> int:
        until = _parse(locked_until)
        if until is None or until <= now:
            return 0
        # Round up, so "0 seconds" is never shown while still locked.
        return max(1, int((until - now).total_seconds() + 0.999))

    def status(self) -> PinStatus:
        with self._store.transaction() as connection:
            row = connection.execute("SELECT locked_until, set_at FROM admin_pin WHERE id = 1").fetchone()
            reset_at = pin_history.latest_reset_at(connection)
            after_reset = pin_history.current_set_after_reset(connection)
        if row is None:
            return PinStatus(is_set=False, locked_for_seconds=0, last_reset_at=reset_at)
        return PinStatus(
            is_set=True,
            locked_for_seconds=self._locked_for(row[0], self._clock()),
            last_set_at=row[1],
            last_reset_at=reset_at,
            set_after_reset=after_reset,
        )

    def is_set(self) -> bool:
        return self.status().is_set

    def set_first(self, pin: object, set_by_name: str, set_by_profile_id: str | None = None) -> None:
        """Set the household's first PIN. Refused if one is already set (it is
        then changed with `change`, which needs the current PIN). Recorded in
        the PIN history, marked if it follows a reset.

        The one-time "PIN set" notice holds the setter's profile id (its name
        is looked up when shown, so erasure leaves no name), or - for a PIN set
        after a reset - nothing at all: after a reset anyone could have been
        signed in as the Administrator, so such a set is never credited to a
        profile (implementation review M1, M2)."""

        validated = validate_pin_shape(pin)
        salt = secrets.token_bytes(SALT_BYTES)
        digest = _hash(validated, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
        now = self._clock()
        with self._store.write_transaction() as connection:
            if connection.execute("SELECT 1 FROM admin_pin WHERE id = 1").fetchone() is not None:
                msg = "A PIN is already set. Change it with the current PIN."
                raise ClientFacingValueError(msg)
            connection.execute(
                """
                INSERT INTO admin_pin (id, salt, pin_hash, scrypt_n, scrypt_r, scrypt_p, set_at)
                VALUES (1, ?, ?, ?, ?, ?, ?)
                """,
                (salt, digest, SCRYPT_N, SCRYPT_R, SCRYPT_P, _iso(now)),
            )
            after_reset = pin_history.latest_is_reset(connection)
            connection.execute(
                "INSERT INTO pin_notices (kind, at, detail) VALUES (?, ?, ?)",
                (NOTICE_SET, _iso(now), None if after_reset else (set_by_profile_id or set_by_name)),
            )
            pin_history.insert(
                connection,
                pin_history.KIND_SET,
                _iso(now),
                profile_id=set_by_profile_id,
                after_reset=after_reset,
            )

    def verify(self, pin: object) -> None:
        """Return quietly if `pin` is the household PIN; otherwise refuse and
        count the try. Refused without checking while a lock-out runs. Assumes
        a PIN is set (callers check `is_set` first); with none set every PIN
        is refused."""

        now = self._clock()
        with self._store.write_transaction() as connection:
            row = connection.execute(
                """
                SELECT salt, pin_hash, scrypt_n, scrypt_r, scrypt_p, failed_count, locked_until
                FROM admin_pin WHERE id = 1
                """
            ).fetchone()
            if row is None:
                raise _wrong_pin_refusal(0)
            salt, stored, n, r, p, failed_count, locked_until = row
            waiting = self._locked_for(locked_until, now)
            if waiting:
                raise _locked_refusal(waiting)
            matches = (
                isinstance(pin, str)
                and PIN_PATTERN.fullmatch(pin) is not None
                and hmac.compare_digest(_hash(pin, salt, n, r, p), stored)
            )
            if matches:
                connection.execute("UPDATE admin_pin SET failed_count = 0, locked_until = NULL WHERE id = 1")
                return
            failed_count += 1
            lock = lock_seconds_for(failed_count)
            connection.execute(
                """
                UPDATE admin_pin
                SET failed_count = ?, locked_until = ?, wrong_since_signin = wrong_since_signin + 1,
                    last_wrong_at = ?
                WHERE id = 1
                """,
                (failed_count, _iso(now + timedelta(seconds=lock)) if lock else None, _iso(now)),
            )
        # Raised after the transaction commits, so the count is kept.
        raise _wrong_pin_refusal(lock)

    def change(self, current_pin: object, new_pin: object, changed_by_profile_id: str | None = None) -> None:
        """Replace the PIN. The current PIN is checked (and counted) first; only
        a change that happens is recorded in the PIN history."""

        validated = validate_pin_shape(new_pin)
        self.verify(current_pin)
        salt = secrets.token_bytes(SALT_BYTES)
        digest = _hash(validated, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
        now = _iso(self._clock())
        with self._store.write_transaction() as connection:
            changed = connection.execute(
                """
                UPDATE admin_pin
                SET salt = ?, pin_hash = ?, scrypt_n = ?, scrypt_r = ?, scrypt_p = ?, set_at = ?
                WHERE id = 1
                """,
                (salt, digest, SCRYPT_N, SCRYPT_R, SCRYPT_P, now),
            ).rowcount
            if changed:
                # A change of a PIN set after a reset is marked the same way, and
                # is never credited to a profile on screen (WP2 post-commit M1).
                pin_history.insert(
                    connection,
                    pin_history.KIND_CHANGED,
                    now,
                    profile_id=changed_by_profile_id,
                    after_reset=pin_history.current_set_after_reset(connection),
                )

    def reset(self) -> bool:
        """Remove the PIN (the command-line reset, P5) and leave a notice for
        the next Administrator sign-in. Returns whether a PIN was removed."""

        now = _iso(self._clock())
        with self._store.write_transaction() as connection:
            # Wrong tries not yet reported live in the row about to go: keep
            # them, for the notices and the history (review, Antigravity L2).
            wrong = connection.execute("SELECT wrong_since_signin, last_wrong_at FROM admin_pin WHERE id = 1").fetchone()
            removed = connection.execute("DELETE FROM admin_pin WHERE id = 1").rowcount > 0
            if removed:
                if wrong is not None and wrong[0] > 0:
                    connection.execute(
                        "INSERT INTO pin_notices (kind, at, detail) VALUES (?, ?, ?)",
                        (NOTICE_WRONG_TRIES, wrong[1] or now, str(wrong[0])),
                    )
                    pin_history.insert(
                        connection, pin_history.KIND_WRONG_TRIES, wrong[1] or now, count=int(wrong[0])
                    )
                connection.execute(
                    "INSERT INTO pin_notices (kind, at, detail) VALUES (?, ?, NULL)",
                    (NOTICE_RESET, now),
                )
                pin_history.insert(connection, pin_history.KIND_RESET, now)
                # Every child's consent to ask Claude ends with the PIN, so a new
                # PIN never revives an old consent unasked (WP6c review, Low L1).
                connection.execute(
                    "UPDATE child_consents SET revoked_at = ? WHERE revoked_at IS NULL",
                    (_iso(self._clock()),),
                )
        return removed

    def take_notices(self) -> list[dict[str, Any]]:
        """What the Administrator signing in must be told, oldest first: the PIN
        was set (and from which profile), the PIN was reset, and how many wrong
        tries there were since the last such sign-in. These are then forgotten -
        except a reset, which is told again at every Administrator sign-in for
        30 days (EIP-ESR0063-002 P3), from the PIN history, so a sign-in by
        whoever reset it cannot clear it. Wrong tries handed over here are
        written to the PIN history."""

        now = self._clock()
        with self._store.write_transaction() as connection:
            rows = connection.execute("SELECT kind, at, detail FROM pin_notices ORDER BY id").fetchall()
            connection.execute("DELETE FROM pin_notices")
            wrong = connection.execute("SELECT wrong_since_signin, last_wrong_at FROM admin_pin WHERE id = 1").fetchone()
            connection.execute("UPDATE admin_pin SET wrong_since_signin = 0, last_wrong_at = NULL WHERE id = 1")
            if wrong is not None and wrong[0] > 0:
                pin_history.insert(
                    connection, pin_history.KIND_WRONG_TRIES, wrong[1] or _iso(now), count=int(wrong[0])
                )
            # A reset notice left unread from before the PIN history existed
            # (a household upgraded from schema 6) is moved into the history,
            # so it is told now and for 30 days, not dropped (WP2 post-commit L1).
            recorded = pin_history.latest_reset_at(connection)
            for kind, at, _detail in rows:
                if kind == NOTICE_RESET and (recorded is None or at > recorded):
                    pin_history.insert(connection, pin_history.KIND_RESET, at)
                    recorded = at
            reset_at = pin_history.latest_reset_at(connection)
            set_after_reset = pin_history.current_set_after_reset(connection)
            pin_row = connection.execute("SELECT set_at FROM admin_pin WHERE id = 1").fetchone()
        notices: list[dict[str, Any]] = []
        for kind, at, detail in rows:
            if kind == NOTICE_RESET:
                continue  # told once below, from the history (no duplicate)
            notice: dict[str, Any] = {"kind": kind, "at": at}
            if kind == NOTICE_SET:
                if detail is None:
                    notice["afterReset"] = True  # never credited to a profile (M1)
                else:
                    notice["byProfile"] = detail  # a profile id; the service names it
            elif kind == NOTICE_WRONG_TRIES:
                notice["count"] = int(detail) if detail and detail.isdigit() else None
            notices.append(notice)
        if wrong is not None and wrong[0] > 0:
            notices.append({"kind": NOTICE_WRONG_TRIES, "count": wrong[0], "at": wrong[1]})
        recent = _parse(reset_at)
        if recent is not None and now - recent <= timedelta(days=pin_history.RESET_VISIBLE_DAYS):
            # The reset notice already says when a PIN was set after it.
            notices = [notice for notice in notices if not notice.get("afterReset")]
            notices.append(
                {
                    "kind": NOTICE_RESET,
                    "at": reset_at,
                    "pinSetAt": pin_row[0] if pin_row is not None else None,
                    "setAfterReset": set_after_reset,
                }
            )
        return notices
