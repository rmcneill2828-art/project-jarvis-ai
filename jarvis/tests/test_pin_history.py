"""The PIN history and a reset that cannot be hidden (ESR-0063 WP2,
EIP-ESR0063-002, EBG-0195).

The threat: anyone who can use the computer's account - a child on a shared
family computer - resets the PIN from the command line, signs in as the
Administrator (open while no PIN is set), clears the sign-in notices and sets
a PIN of their own. These tests walk that path and check what the parent can
still see, and the rules that keep the record honest.
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from jarvis.identity import pin_history
from jarvis.identity.admin_pin import AdminPin
from jarvis.identity.service import ProfileService
from jarvis.identity.store import PROFILE_MIGRATIONS, ProfileStore
from jarvis.interfaces.retention import RetentionService
from jarvis.interfaces.stdio_rpc import StdioRpcServer, build_default_runtime
from jarvis.shared.schema_migrations import apply_migrations, schema_version
from jarvis.tests.household import TEST_PIN, rpc
from jarvis.tools import add_administrator, reset_admin_pin

CHILD_PIN = "135792468"
PARENT_PIN = TEST_PIN


class Clock:
    def __init__(self) -> None:
        # Starts at the real time: profile creation and the command-line tool
        # stamp the real time, and the two must agree.
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


@pytest.fixture
def clock():
    return Clock()


def _service(path, clock):
    store = ProfileStore(path)
    return ProfileService(store, AdminPin(store, clock))


def _household(path, clock):
    """The parent (Administrator, PIN set) and a Child, the parent signed in."""

    service = _service(path, clock)
    parent = service.create_profile("Robert", "Administrator")
    service.select_profile(parent.id)
    service.set_first_pin(PARENT_PIN)
    child = service.create_profile("Sam", "Child")
    service.take = service.signin_notices(parent)  # the parent sees the set notice
    return service, parent, child


def _rows(path):
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT kind, profile_id, subject_profile_id, after_reset, count FROM pin_history ORDER BY id"
        ).fetchall()


def _raw(path: pathlib.Path) -> bytes:
    data = b""
    for candidate in (path, path.with_name(path.name + "-wal")):
        if candidate.exists():
            data += candidate.read_bytes()
    return data


def _child_takes_over(path, clock):
    """The attack, done the real way: reset from the command line, the child
    switches to the Administrator with no PIN asked, sees and clears the
    notices, and sets a PIN of their own."""

    service, parent, child = _household(path, clock)
    service.select_profile(child.id, PARENT_PIN)
    clock.advance(hours=1)
    assert service.pin.reset() is True  # what `reset_admin_pin` runs, on the test clock
    clock.advance(minutes=5)
    service.select_profile(parent.id)  # no PIN is set, so no PIN is asked
    service.signin_notices(parent)
    service.set_first_pin(CHILD_PIN)
    service.select_profile(child.id)
    return service, parent, child


# --- P2: what the PIN prompt shows anyone ------------------------------------------------------------


def test_the_pin_prompt_status_says_when_the_pin_was_set_and_reset_to_anyone(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, _parent, _child = _child_takes_over(path, clock)

    status = service.pin.status().to_payload()
    assert status["set"] is True
    assert status["lastResetAt"] is not None
    assert status["lastSetAt"] is not None and status["lastSetAt"] > status["lastResetAt"]
    assert status["setAfterReset"] is True
    # Times and a flag only: never the PIN, a hash or a name.
    text = json.dumps(status)
    assert CHILD_PIN not in text and PARENT_PIN not in text and "Robert" not in text and "Sam" not in text


def test_the_parent_locked_out_still_sees_the_reset_on_the_prompt_over_rpc(tmp_path, monkeypatch):
    del monkeypatch
    runtime = build_default_runtime(
        environ={"JARVIS_OLLAMA_ENDPOINT": "http://127.0.0.1:1", "JARVIS_MEMORY_DB_PATH": str(tmp_path / "personal.db")}
    )
    server = StdioRpcServer(runtime, identity_service=ProfileService(ProfileStore(tmp_path / "profiles.db")))
    parent = rpc(server, "profile.create", displayName="Robert", role="Administrator")["id"]
    rpc(server, "profile.select", profileId=parent)
    rpc(server, "pin.set", pin=PARENT_PIN)
    child = rpc(server, "profile.create", displayName="Sam", role="Child")["id"]
    rpc(server, "profile.select", profileId=child)
    reset_admin_pin.reset(tmp_path / "profiles.db")
    rpc(server, "profile.select", profileId=parent)
    rpc(server, "pin.takeNotices")
    rpc(server, "pin.set", pin=CHILD_PIN)
    rpc(server, "profile.select", profileId=child)

    # The parent's PIN is now "not right" ...
    refused = server.handle_line(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "profile.select", "params": {"profileId": parent, "pin": PARENT_PIN}})
    )
    assert "error" in refused
    # ... but the prompt, which needs no sign-in, says what happened.
    status = rpc(server, "pin.status")
    assert status["lastResetAt"] is not None and status["setAfterReset"] is True


# --- P1 / P4: the history the app cannot clear -------------------------------------------------------


def test_after_the_child_takes_over_and_the_parent_recovers_the_history_shows_both_resets_and_the_childs_set(
    tmp_path, clock
):
    path = tmp_path / "profiles.db"
    service, parent, _child = _child_takes_over(path, clock)
    clock.advance(days=2)
    service.pin.reset()  # the parent, locked out, resets again (the command-line tool's call)
    service.select_profile(parent.id)
    service.signin_notices(parent)
    service.set_first_pin(PARENT_PIN)

    entries = service.pin_history_entries()["entries"]
    kinds = [entry["kind"] for entry in entries]
    assert kinds.count("pinReset") == 2
    sets = [entry for entry in entries if entry["kind"] == "pinSet"]
    assert len(sets) == 3  # the parent's first, the child's, the parent's again
    assert [entry["afterReset"] for entry in sets] == [True, True, False]  # newest first
    assert kinds[0] == "pinSet" and kinds[1] == "pinReset"


def test_the_sign_in_that_clears_the_notices_does_not_clear_the_history(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, parent, _child = _household(path, clock)
    reset_admin_pin.reset(path)
    service.select_profile(parent.id)
    for _ in range(3):
        service.signin_notices(parent)
    assert [row[0] for row in _rows(path)].count("pinReset") == 1


def test_every_kind_is_recorded_with_ids_never_names(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, parent, child = _household(path, clock)
    service.record_child_consent(parent, child.id)
    second = service.create_profile("Jo", "Administrator")
    service.change_pin(PARENT_PIN, "86420864")
    rows = _rows(path)
    kinds = [row[0] for row in rows]
    assert kinds == ["administratorAdded", "pinSet", "childConsentGranted", "administratorAdded", "pinChanged"]
    assert rows[2][1:3] == (parent.id, child.id)
    assert rows[3][1:3] == (parent.id, second.id)
    with sqlite3.connect(path) as connection:
        dump = "\n".join(connection.iterdump())
    history_lines = [line for line in dump.splitlines() if "pin_history" in line and "INSERT" in line]
    assert history_lines and not any("Robert" in line or "Sam" in line or "Jo" in line for line in history_lines)


def test_a_refused_change_or_set_writes_nothing(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, _parent, _child = _household(path, clock)
    before = _rows(path)
    with pytest.raises(PermissionError):
        service.change_pin("000000", "86420864")
    with pytest.raises(ValueError):
        service.set_first_pin("13579135")
    with pytest.raises(ValueError):
        service.change_pin(PARENT_PIN, "12")
    assert _rows(path) == before


def test_wrong_tries_are_kept_across_a_reset_and_none_are_recorded_as_zero(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, parent, child = _household(path, clock)
    service.select_profile(child.id, PARENT_PIN)
    for _ in range(3):
        with pytest.raises(PermissionError):
            service.select_profile(parent.id, "000000")
    reset_admin_pin.reset(path)
    rows = _rows(path)
    assert ("wrongTries", None, None, 0, 3) in rows
    assert all(row[4] != 0 for row in rows if row[0] == "wrongTries")
    service.select_profile(parent.id)
    notices = service.signin_notices(parent)
    assert {"kind": "wrongTries", "count": 3} == {k: notices[0][k] for k in ("kind", "count")}


def test_many_wrong_tries_and_changes_are_grouped_and_never_hide_a_reset(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, parent, child = _household(path, clock)
    reset_admin_pin.reset(path)
    service.select_profile(parent.id)
    service.set_first_pin(PARENT_PIN)
    for _ in range(40):
        service.select_profile(child.id)
        with pytest.raises(PermissionError):
            service.select_profile(parent.id, "000000")
        clock.advance(minutes=11)  # past any lock-out
        service.select_profile(parent.id, PARENT_PIN)
        service.signin_notices(parent)
    for _ in range(10):
        service.change_pin(PARENT_PIN, PARENT_PIN)
    entries = service.pin_history_entries()["entries"]
    assert [entry["kind"] for entry in entries].count("pinReset") == 1
    assert len(entries) <= 6
    wrong = next(entry for entry in entries if entry["kind"] == "wrongTries")
    assert wrong["count"] == 40 and wrong["occurrences"] == 40
    changed = next(entry for entry in entries if entry["kind"] == "pinChanged")
    assert changed["occurrences"] == 10


# --- P3: a reset stays in front of the Administrator for 30 days -------------------------------------


def test_a_reset_is_told_at_every_administrator_sign_in_for_thirty_days_then_stops(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, parent, _child = _child_takes_over(path, clock)
    service.select_profile(parent.id, CHILD_PIN)
    first = [notice for notice in service.signin_notices(parent) if notice["kind"] == "pinReset"]
    assert len(first) == 1 and first[0]["setAfterReset"] is True and first[0]["pinSetAt"] is not None
    clock.advance(days=29)
    service.change_pin(CHILD_PIN, PARENT_PIN)
    assert [notice["kind"] for notice in service.signin_notices(parent)] == ["pinReset"]
    clock.advance(days=2)
    assert service.signin_notices(parent) == []
    assert service.pin_history_entries()["recentResetAt"] is None


def test_the_first_sign_in_after_a_reset_shows_it_once_not_twice(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, parent, _child = _household(path, clock)
    reset_admin_pin.reset(path)
    service.select_profile(parent.id)
    notices = service.signin_notices(parent)
    assert [notice["kind"] for notice in notices] == ["pinReset"]


def test_nobody_but_an_administrator_gets_the_notices(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, _parent, child = _household(path, clock)
    reset_admin_pin.reset(path)
    assert service.signin_notices(child) == []


# --- P4 over RPC: Administrator only -----------------------------------------------------------------


def test_the_history_is_for_an_administrator_only_over_rpc(tmp_path):
    runtime = build_default_runtime(
        environ={"JARVIS_OLLAMA_ENDPOINT": "http://127.0.0.1:1", "JARVIS_MEMORY_DB_PATH": str(tmp_path / "personal.db")}
    )
    server = StdioRpcServer(runtime, identity_service=ProfileService(ProfileStore(tmp_path / "profiles.db")))
    parent = rpc(server, "profile.create", displayName="Robert", role="Administrator")["id"]
    rpc(server, "profile.select", profileId=parent)
    rpc(server, "pin.set", pin=PARENT_PIN)
    others = {role: rpc(server, "profile.create", displayName=role, role=role)["id"] for role in ("Adult", "Child", "Guest")}
    history = rpc(server, "pin.history")
    assert [entry["kind"] for entry in history["entries"]] == ["pinSet", "administratorAdded"]
    assert history["entries"][0]["byProfile"] == "Robert"
    for role, profile_id in others.items():
        rpc(server, "profile.select", profileId=profile_id, pin=PARENT_PIN)
        reply = server.handle_line(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "pin.history", "params": {}}))
        assert "Only an Administrator" in reply["error"]["message"], role


# --- P5: a fixed 12 months, whatever the activity-log setting ----------------------------------------


def test_the_history_keeps_a_fixed_year_and_is_scrubbed(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, _parent, _child = _household(path, clock)
    clock.advance(days=364)
    assert service.pin_history.prune() == 0
    clock.advance(days=2)
    assert service.pin_history.prune() == 2  # the first Administrator and the first PIN
    assert service.pin_history.lines() == []


class _FailingRecorder:
    def prune_older_than(self, days):
        raise OSError("disk")


class _Settings:
    def retention_days(self):
        return 30


def test_the_fixed_pruner_ignores_the_setting_and_runs_even_when_the_audit_prune_fails():
    """Also EBG-0181: a failed audit prune no longer skips the other pruners."""

    calls = []
    service = RetentionService(_FailingRecorder(), _Settings())  # type: ignore[arg-type]
    service.add_pruner(lambda days: calls.append(("setting", days)))
    service.add_fixed_pruner(lambda: calls.append(("fixed",)))
    assert service.run_once() is None
    assert calls == [("setting", 30), ("fixed",)]


# --- P6 / P7: erasure and export ---------------------------------------------------------------------


def test_erasing_an_administrator_keeps_the_lines_and_leaves_no_name(tmp_path):
    runtime = build_default_runtime(
        environ={"JARVIS_OLLAMA_ENDPOINT": "http://127.0.0.1:1", "JARVIS_MEMORY_DB_PATH": str(tmp_path / "personal.db")}
    )
    path = tmp_path / "profiles.db"
    server = StdioRpcServer(runtime, identity_service=ProfileService(ProfileStore(path)))
    parent = rpc(server, "profile.create", displayName="Robert", role="Administrator")["id"]
    rpc(server, "profile.select", profileId=parent)
    rpc(server, "pin.set", pin=PARENT_PIN)
    second = rpc(server, "profile.create", displayName="Quillon", role="Administrator")["id"]
    rpc(server, "profile.select", profileId=second, pin=PARENT_PIN)
    rpc(server, "pin.change", currentPin=PARENT_PIN, newPin="86420864")
    rpc(server, "profile.select", profileId=parent)
    rpc(server, "pin.takeNotices")
    rpc(server, "profile.erase", profileId=second, confirmName="Quillon")

    rows = _rows(path)
    assert ("pinChanged", pin_history.ERASED, None, 0, None) in rows
    assert ("administratorAdded", parent, pin_history.ERASED, 0, None) in rows
    assert b"Quillon" not in _raw(path)
    entries = rpc(server, "pin.history")["entries"]
    changed = next(entry for entry in entries if entry["kind"] == "pinChanged")
    assert changed["byProfile"] == "a profile since erased"


def test_the_history_is_never_in_a_profile_export(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, parent, child = _household(path, clock)
    service.record_child_consent(parent, child.id)
    for profile in (parent, child):
        record = json.dumps(service.household_safety_record(profile.id))
        assert "pin" not in record.lower() and "administratorAdded" not in record


# --- The record cannot be deleted from the app -------------------------------------------------------


def test_only_the_age_rule_deletes_from_the_history():
    root = pathlib.Path(__file__).resolve().parents[2]
    offenders = []
    for source in list((root / "jarvis").rglob("*.py")) + list((root / "sentinel").rglob("*.py")):
        if "tests" in source.parts:
            continue
        text = source.read_text(encoding="utf-8")
        if "DELETE FROM pin_history" in text and source.name != "pin_history.py":
            offenders.append(str(source))
    assert offenders == []
    module = (root / "jarvis" / "identity" / "pin_history.py").read_text(encoding="utf-8")
    assert module.count("DELETE FROM pin_history") == 1


# --- The command-line tools record too ---------------------------------------------------------------


def test_the_add_administrator_tool_records_the_new_administrator(tmp_path):
    path = tmp_path / "profiles.db"
    ProfileStore(path)
    record = add_administrator.add_administrator(path, "Robert")
    assert _rows(path) == [("administratorAdded", None, record.id, 0, None)]


def test_a_reset_with_no_pin_set_records_nothing(tmp_path):
    path = tmp_path / "profiles.db"
    ProfileStore(path)
    assert reset_admin_pin.reset(path) is False
    assert _rows(path) == []


# --- Migration 7 -------------------------------------------------------------------------------------


def test_a_household_from_before_the_history_upgrades_keeping_its_notices(tmp_path):
    path = tmp_path / "profiles.db"
    apply_migrations(path, PROFILE_MIGRATIONS[:6], "profile")
    with sqlite3.connect(path) as connection:
        connection.execute("INSERT INTO pin_notices (kind, at, detail) VALUES ('pinReset', '2026-11-30T10:00:00+00:00', NULL)")
    assert schema_version(path) == 6

    ProfileStore(path)
    ProfileStore(path)  # a second start changes nothing

    assert schema_version(path) == 7
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM pin_notices").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM pin_history").fetchone()[0] == 0


# --- Implementation review (Copilot): M1, M2, L1 -----------------------------------------------------


def test_a_pin_set_after_a_reset_is_never_credited_to_a_profile_in_the_notices(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service, parent, _child = _child_takes_over(path, clock)
    with sqlite3.connect(path) as connection:
        details = [row[0] for row in connection.execute("SELECT detail FROM pin_notices WHERE kind = 'pinSet'")]
    assert details == [None]
    service.select_profile(parent.id, CHILD_PIN)
    notices = service.signin_notices(parent)
    assert [notice["kind"] for notice in notices] == ["pinReset"]  # the reset notice gives the set time
    assert "Robert" not in json.dumps(notices)
    clock.advance(days=31)  # after the 30 days, a later set after a reset is still nameless
    service.pin.reset()
    service.set_first_pin(PARENT_PIN)
    clock.advance(days=31)
    late = service.signin_notices(parent)
    assert [notice.get("afterReset") for notice in late if notice["kind"] == "pinSet"] == [True]
    assert "Robert" not in json.dumps(late)


def test_an_ordinary_pin_set_notice_names_the_profile_by_looking_it_up(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service = _service(path, clock)
    parent = service.create_profile("Robert", "Administrator")
    service.select_profile(parent.id)
    service.set_first_pin(PARENT_PIN)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT detail FROM pin_notices WHERE kind = 'pinSet'").fetchone()[0] == parent.id
    notices = service.signin_notices(parent)
    assert notices[0]["byProfile"] == "Robert"


def test_erasure_takes_the_name_out_of_an_unread_pin_set_notice(tmp_path):
    runtime = build_default_runtime(
        environ={"JARVIS_OLLAMA_ENDPOINT": "http://127.0.0.1:1", "JARVIS_MEMORY_DB_PATH": str(tmp_path / "personal.db")}
    )
    path = tmp_path / "profiles.db"
    store = ProfileStore(path)
    # A notice from before the history, holding a name, and one holding an id.
    first = ProfileService(store)
    parent = first.create_profile("Robert", "Administrator")
    first.select_profile(parent.id)
    first.set_first_pin(PARENT_PIN)
    second = first.create_profile("Quillon", "Administrator")
    with sqlite3.connect(path) as connection:
        connection.execute("DELETE FROM pin_notices")
        connection.execute("INSERT INTO pin_notices (kind, at, detail) VALUES ('pinSet', '2026-11-01T10:00:00+00:00', 'Quillon')")
        connection.execute("INSERT INTO pin_notices (kind, at, detail) VALUES ('pinSet', '2026-11-02T10:00:00+00:00', ?)", (second.id,))
    server = StdioRpcServer(runtime, identity_service=ProfileService(ProfileStore(path)))
    rpc(server, "profile.erase", profileId=second.id, confirmName="Quillon")
    with sqlite3.connect(path) as connection:
        details = [row[0] for row in connection.execute("SELECT detail FROM pin_notices ORDER BY id")]
    assert details == [pin_history.ERASED, pin_history.ERASED]
    assert b"Quillon" not in _raw(path)
    notices = rpc(server, "pin.takeNotices")["pinNotices"]
    assert {notice["byProfile"] for notice in notices if notice["kind"] == "pinSet"} == {"a profile since erased"}


def test_a_pin_change_does_not_clear_set_after_a_reset(tmp_path, clock):
    """WP2 post-commit review (Antigravity M1): the child who reset the PIN and
    set their own knows it, so changing it once must not hide the takeover."""

    path = tmp_path / "profiles.db"
    service, parent, _child = _child_takes_over(path, clock)
    assert service.pin.status().set_after_reset is True
    service.select_profile(parent.id, CHILD_PIN)
    service.change_pin(CHILD_PIN, "97531975")
    status = service.pin.status()
    assert status.set_after_reset is True
    assert status.last_reset_at is not None
    rows = _rows(path)
    assert rows[-1][0] == "pinChanged" and rows[-1][3] == 1  # the change is marked after a reset
    changed = next(entry for entry in service.pin_history_entries()["entries"] if entry["kind"] == "pinChanged")
    assert changed["afterReset"] is True


def test_only_a_new_set_after_an_ordinary_set_clears_it(tmp_path, clock):
    path = tmp_path / "profiles.db"
    service = _service(path, clock)
    parent = service.create_profile("Robert", "Administrator")
    service.select_profile(parent.id)
    service.set_first_pin(PARENT_PIN)
    service.change_pin(PARENT_PIN, "97531975")
    assert service.pin.status().set_after_reset is False  # never reset: an ordinary change
    assert _rows(path)[-1][3] == 0


def test_an_unread_reset_notice_from_before_the_history_is_told_and_kept(tmp_path, clock):
    """WP2 post-commit review (Antigravity L1): a household upgraded from schema
    6 with a reset notice not yet read must still be told, for 30 days."""

    path = tmp_path / "profiles.db"
    apply_migrations(path, PROFILE_MIGRATIONS[:6], "profile")
    at = pin_history.iso(clock.now - timedelta(hours=2))
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO profiles (id, display_name, role, created_at, share_memory_with_cloud) VALUES ('p1', 'Robert', 'Administrator', ?, 0)",
            (at,),
        )
        connection.execute("INSERT INTO pin_notices (kind, at, detail) VALUES ('pinReset', ?, NULL)", (at,))
    service = _service(path, clock)
    parent = service.get_profile("p1")
    first = service.signin_notices(parent)
    assert [notice["kind"] for notice in first] == ["pinReset"] and first[0]["at"] == at
    again = service.signin_notices(parent)
    assert [notice["kind"] for notice in again] == ["pinReset"]
    assert ("pinReset", None, None, 0, None) in _rows(path)
