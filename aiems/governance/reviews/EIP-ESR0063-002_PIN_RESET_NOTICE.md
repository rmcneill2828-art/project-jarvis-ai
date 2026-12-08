# EIP-ESR0063-002 - A PIN Reset the Next Sign-in Cannot Hide

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-002 |
| Title | Engineering Implementation Package: WP2 A PIN Reset the Next Sign-in Cannot Hide (EBG-0195) |
| Version | 0.6 |
| Status | Committed `b84bb63` (CI green; post-commit review Copilot Pass, Antigravity Conditional Pass); follow-up fix WP2b built, reviewed (Copilot Pass) and approved (2026-12-08T15:58:17Z on `b84bb63`, under the name WP2) |
| Session | ESR-0063 |
| Work Package | WP2 |
| Risk class | High (household safety for a 15-year-old using the Child role; identity store schema change). Both reviewers at design, implementation and post-commit. |

---

# 2. Purpose

EBG-0195, registered at ESR-0062 closure from the session-wide review's Medium M5. The Administrator PIN is the household's only in-app safety control over the Child role. It can be reset from the command line by anyone who can use the computer's account (documented in the public user guide). The reset is meant to be noticed: it leaves a "PIN was reset" notice for the next Administrator sign-in. But with the PIN removed anyone can sign in as the Administrator, and that sign-in **shows the notice and deletes it**. A child on a shared, unlocked computer account can therefore reset the PIN, sign in as the Administrator, clear the notice, and **set a new PIN of their own** (confirmed against the code by both design reviewers). The parent is then **locked out of the Administrator**: their PIN is "not right", and every screen that could tell them why sits behind that PIN.

The guides were corrected at ESR-0062 closure to stop promising that the notice always tells the parent. This WP changes the behaviour so that a reset cannot be hidden from inside the app - and is shown where a locked-out parent will see it: on the PIN prompt.

This is **detection, not prevention**: between the reset and the parent noticing, the child has Administrator access (unmoderated conversation, Claude). Prevention is weighed in EBG-0190 (D-2).

---

# 3. Repository Context Investigated

| Item | Finding |
|------|---------|
| `jarvis/identity/admin_pin.py` `reset()` | Deletes the `admin_pin` row (losing `wrong_since_signin` and `last_wrong_at`), inserts `pinReset` into `pin_notices`, revokes every child's Claude consent. With no PIN set it writes nothing. |
| `admin_pin.py` `take_notices()` | Reads **and deletes** every `pin_notices` row and zeroes the wrong-try count, in one transaction. |
| `jarvis/identity/service.py` `signin_notices()` | Calls `take_notices()` for any Administrator sign-in; `src/App.jsx` also calls `pin.takeNotices` at start-up when an Administrator is already active. |
| `select_profile()` | With no PIN set the elevation rule is not applied: anyone can switch to the Administrator (EIP-ESR0061-006 P3). Administrator-to-Administrator switching needs no PIN. |
| `set_first_pin()` | Needs only an Administrator signed in; the `pinSet` notice records the profile's display name - after a reset, the parent's own profile name. |
| `admin_pin.py` `status()` / `pin.status` | Unauthenticated: whether a PIN is set and any lock-out. `admin_pin.set_at` exists. |
| `src/AdminPin.jsx` | `noticeText`, `PinNotices` ("shown once"), and the PIN prompt. `src/SettingsView.jsx` mounts the PIN section with the other cards. |
| Retention | `jarvis/interfaces/retention.py` `RetentionService.add_pruner` passes the **configurable** audit retention (30, 90 or 365 days) and skips extra pruners if audit pruning raises. |
| Erasure | `docs/user/DATA_MAP.md` Section 5 promises an erased profile's name is found nowhere in `profiles.db` or `personal.db`; `jarvis/tests/test_erasure_scrub.py` enforces it. `child_consents` stores a profile id, not a name. |
| Export, backup | `jarvis/memory/profile_export.py` is per profile (an Adult may export their own); backup and restore touch only `personal.db`. |
| `jarvis/tools/add_administrator.py` | Works only when no Administrator exists. |
| RPC conventions | `jarvis/interfaces/stdio_rpc.py` methods `pin.status`, `pin.set`, `pin.change`, `pin.takeNotices`; `jarvis/interfaces/activity_tracker.py` must map every RPC method (a test enforces it). |
| Threat boundary (unchanged) | The PIN is "not a defence against a person who can open the computer's files" (EIP-ESR0061-006 Section 7). This WP closes the **in-app** route: reset, sign in, clear, set one's own PIN. |

---

# 4. Scope

## 4.1 Changes

| # | Change |
|---|--------|
| P1 | **A PIN history the app cannot clear.** Profile migration 7 adds `pin_history (id, kind, at, profile_id, after_reset, count)`. Kinds: `pinSet`, `pinChanged`, `pinReset`, `wrongTries`, `administratorAdded`, `childConsentGranted`. Each is written in the same transaction as its event. `profile_id` is stored, never a name (the name is looked up when shown). `after_reset` marks a `pinSet` that follows a reset with no PIN-checked sign-in in between - shown as "PIN set after a reset", never "set by <name>" (review M4). `reset()` first writes any wrong tries not yet reported, so guesses before a reset are kept (Antigravity L2). No RPC or code path deletes from it except P5's age rule; a test asserts it. |
| P2 | **On the PIN prompt, for anyone (review H1).** `pin.status` (already unauthenticated) also returns when the PIN was last set or changed and when it was last reset, from `admin_pin.set_at` and `pin_history`. The PIN prompt shows: "PIN set on <date>." and, if there was a reset: "The PIN was reset from the command line on <date>. If you did not set the PIN after that, someone may have reset it and set their own: see the user guide, Section 4." No PIN, hash or name is ever included. This is what a locked-out parent sees. |
| P3 | **A reset stays visible for 30 days (review M1; replaces v0.1's "until set and opened").** For 30 days after the latest reset, every Administrator sign-in shows the reset notice and the Settings PIN section shows it highlighted - whoever set a PIN or opened anything. Computed from `pin_history`, so no acknowledgement state exists to be cleared (review M2). The first sign-in after a reset shows it once, not twice; the wording changes once a PIN is set again ("…and a PIN has since been set on <date>"). |
| P4 | **PIN history card (Administrator only).** Settings shows the history newest first. Every reset and every set in the last 12 months is always shown and highlighted; wrong tries and changes are grouped ("12 wrong tries between <date> and <date>") so they cannot bury a reset (Copilot L1, Antigravity M1). Over RPC `pin.history` (Tauri `pin_history`) refuses Child, Guest and Adult. |
| P5 | **Retention: a fixed 12 months** (review M3, Antigravity L1), its own pruner - not the audit setting, which an Administrator can shorten - run at start-up and daily, run even if audit pruning fails, followed by the store's scrub. |
| P6 | **Erasure keeps the promise (Antigravity M3).** Erasing a profile sets `profile_id` to null in its history rows (before the scrub); the rows stay and show "an Administrator profile since erased". No erased name remains in `profiles.db`. |
| P7 | **Export**: `pin_history` is household data, never in a per-profile export (Copilot L3); stated in the data map and tested. |
| P8 | **Guides and data map (1.2)**: `DATA_MAP.md` gains `pin_history` (what, why, 12 months fixed, Administrator only, not exported, erasure handling) and the `pin_notices` row loses "shown once" where P3 changes it. Both guides gain the full recovery path for a parent whose PIN is suddenly "not right": read the PIN prompt; run the reset; sign in; set a new PIN; open the PIN history for resets and sets you did not make (Antigravity M1). They keep stressing the preventive steps: a separate computer account for the child, locking the computer, and not leaving the reset instructions beside it (Copilot Q3). `reset_admin_pin.py`'s console text and docstring, and the `admin_pin.py` docstring, are updated. |
| P9 | **Tests**: P2's status fields to any caller with no secret; reset, child signs in and sets a PIN, parent sees reset and "set after a reset" on the prompt and, after a recovery reset, both resets and the set in the history; P3 shown at every Administrator sign-in for 30 days, after a PIN change too, gone after; every kind recorded atomically (a refused change writes nothing; no zero-count wrong-try rows; rollback leaves neither event nor history); wrong tries kept across a reset; no PIN digits in history rows, raw database bytes, logs or replies; many wrong tries never hide a reset; retention fixed at 365 days whatever the audit setting, and scrubbed; migration 7 from schema 6 (with existing notices) and idempotent; history refused to Child, Guest and Adult; not in any export; erasing an Administrator who set the PIN leaves the rows and no name bytes; no handler deletes from it; the start-up notice path shows no duplicates; Playwright for the prompt and the card. |

## 4.2 Programme Sponsor decisions

| ID | Decision | Recommendation |
|----|----------|----------------|
| D-1 | The design | **P1 to P9** as above. |
| D-2 | Also require a **recovery code** for the command-line reset | **Not in this WP; put to EBG-0190** (the host review, WP4 of this session). Both reviewers agree, on conditions this EIP adopts: this WP's detection first (P2 especially), and EBG-0190 **allowed to lead to a build before go-live**, not only a review - a copy-paste command in a public guide is a far lower bar for a 15-year-old than editing a database. |
| D-3 | Reset visibility period | **30 days** (P3); the history itself 12 months (P5). |
| D-4 | `childConsentGranted` in the history (Copilot Info: after a reset a child signed in as the Administrator could re-grant their own Claude consent) | **Yes**, as in P1: it is the decision the parent most needs to see was not theirs. |

---

# 4A. Commit Contents (expected)

| Path | Change |
|------|--------|
| `jarvis/identity/store.py` | Migration 7 |
| `jarvis/identity/admin_pin.py` | P1, P2, P3; docstring |
| `jarvis/identity/service.py` | History writes for sets, consents, `administratorAdded`; P6 on erasure |
| `jarvis/identity/child_consent.py` | `childConsentGranted` line (if the grant lives here) |
| `jarvis/tools/reset_admin_pin.py`, `jarvis/tools/add_administrator.py` | Console text; history lines |
| `jarvis/interfaces/stdio_rpc.py`, `jarvis/interfaces/activity_tracker.py` | `pin.history`; `pin.status` fields |
| `jarvis/interfaces/retention.py` | P5 |
| `src-tauri/src/lib.rs` (and capability lists if needed) | `pin_history` command |
| `src/AdminPin.jsx`, `src/SettingsView.jsx`, `src/App.jsx`, `src/panels.css` | P2, P3, P4 |
| `docs/user/DATA_MAP.md`, `USER_GUIDE.md`, `PARENTS_GUIDE.md` | P8 |
| `docs/user/CHILDREN_AND_PRIVACY.md` | Only if what JARVIS keeps changes its text; republishing is the Programme Sponsor's |
| Tests: `jarvis/tests/` (identity, retention, erasure scrub, data map, schema migrations - version 6 assertions move to 7), `tests/e2e/` and the Tauri mocks | P9 |
| Records | this EIP, ESR-0063, PST-0001, EBR-0001 (EBG-0195), REG-0001 |

The exact file list is fixed at build and checked against this table in review.

---

# 5. Evidence Pack

No new dependency, operating-system feature or CI change. One new profile migration (7). One new RPC method and Tauri command. Backup and restore touch only `personal.db`, so the history is unaffected by them (Copilot Info).

---

# 6. Explicitly Out of Scope

- Stopping a reset (D-2, EBG-0190).
- Defending against direct edits of the identity database (the accepted boundary).
- Telling the parent outside the app (email, phone): no messaging exists.

---

# 7. Validation Requirements

Full pytest (Windows; Linux in Docker), Playwright, ruff, validator; a live check on the real backend: reset from the command line; switch to the Administrator; set a PIN as "the child"; confirm the PIN prompt shows the reset and the set; run the reset again as "the parent"; confirm the history shows both resets and the set after a reset, and the 30-day notice.

---

# 8. Questions for the Engineering Reviewer

1. Does P1 to P4 now put a hidden reset in front of the parent, including when the child has set a PIN of their own?
2. Is anything shown on the unauthenticated PIN prompt (P2) more than it should be?
3. Does P6 keep the erasure promise without losing the safety record?
4. Anything missing from the tests.

---

# 9. Review Record

**Design review v0.1** (bridge `ESR-0063`/`WP2`, 8 December 2026): **Copilot Conditional Pass** (one High, four Medium, five Low, Info); **Antigravity (Gemini 4 Carbon) Conditional Pass** (three Medium, three Low, one Info). Both confirmed Section 2 against the code, including the child setting a PIN of their own; both agreed the recovery code belongs in EBG-0190 on conditions.

| Finding | Summary | Disposition |
|---|---|---|
| Copilot High H1 | Once the child sets a PIN, the parent cannot sign in as the Administrator, so a Settings card and sign-in notices never reach them | **Accepted**: P2 - the facts on the PIN prompt, for anyone |
| Copilot M1; Antigravity Q2 | "Until set and history opened" is satisfied by the child in the very attack, and is click-through noise | **Accepted**: P3 - a 30-day rule from the history |
| Copilot M2; Antigravity M2 | P3 needed stored acknowledgement state (itself a route to hide); mount race in Settings; duplicate and stale notice text | **Accepted**: no state (P3); duplicates and wording handled in P3 |
| Copilot M3; Antigravity L1 | Retention must not follow the shortenable audit setting; scrub; run even if audit pruning fails | **Accepted**: P5 |
| Copilot M4 | A set after a reset is indistinguishable from the parent's | **Accepted**: `after_reset` and `profile_id` (P1) |
| Antigravity M1 | Locked-out parent's recovery path missing; a parent's own recovery reset would replace the single highlighted reset; spam could bury it | **Accepted**: P4 (every reset and set highlighted, the rest grouped), P8 (the full recovery path) |
| Antigravity M3 | A name kept 12 months breaks the data map's erasure promise | **Accepted**: P1 (id, not name), P6 |
| Copilot L1-L5 | Wrong-try flooding; erasure disclosure; export; `administratorAdded`; reset with no PIN writes nothing | P4; P6 and P8; P7; P1; stated in Section 3 |
| Antigravity L2 | Wrong tries lost when the PIN is reset | **Accepted**: P1 |
| Antigravity L3 | RPC naming (`pin.history`); commit-table gaps (activity tracker, schema tests, tools, concrete paths) | **Accepted**: Section 4A |
| Copilot Info | A child Administrator can re-grant their own Claude consent after a reset | **D-4**: a history line |
| Antigravity Q1 note | v0.1 said P5's guide sentence was "restored"; it was never in a committed guide | Corrected: P8 adds it |
| Infos | Backup and restore unaffected; `add_administrator` cannot bypass; export rightly excluded | Recorded (Sections 3, 5) |

**Design approved** by the Programme Sponsor, 8 December 2026 (direct chat, "Approve as recommended"), on v0.2: **D-1** P1 to P9; **D-2** the recovery code to EBG-0190, which may lead to a build before go-live; **D-3** 30 days and 12 months; **D-4** consent grants in the history.

---

# 11. Implementation (v0.4)

Built 8 December 2026. Files as Section 4A, plus `jarvis/identity/pin_history.py` (the history's reads, writes, grouping, pruning and erasure in one place). `docs/user/CHILDREN_AND_PRIVACY.md` is unchanged: it does not mention the PIN.

## 11.1 Deviations and clarifications (for explicit approval)

| # | What | Why |
|---|------|-----|
| 1 | **EBG-0181 folded in**: `RetentionService.run_once` no longer returns when the audit prune fails; every other pruner still runs | P5 requires the history's pruner to run even if audit pruning fails, and the early return was exactly EBG-0181 (it also skipped the safety events). Fixing one fixes both; EBG-0181 can close with this WP |
| 2 | `pin_history` has a sixth data column, `subject_profile_id` | The design's columns could record who acted but not on whom: whose consent was granted, which Administrator was added |
| 3 | Erasure writes a fixed marker, `erased`, in place of the id, not NULL (P6 said null) | NULL already means "no profile" - a reset from the command line. The marker is neither an id nor a name, so the erasure promise holds and the screen can still say "a profile since erased" |
| 4 | Every new Administrator is recorded, including the household's first and any added in the app, not only the command-line tool's | The review's concern (Antigravity Info) was a child, once holding a PIN, adding a second Administrator in the app |
| 5 | The sign-in notices' heading is now "About the Administrator PIN" (was "Since an Administrator last signed in") | A reset is now told again for 30 days, so the old heading would be untrue |
| 6 | The guides (1.2) describe the PIN history, which is not in `0.2.1`, and say so at the top | They are the guides in the repository; parents get the protection only with the next release, which is the Programme Sponsor's call (Section 11.3) |

## 11.2 Evidence

* **New tests** `jarvis/tests/test_pin_history.py`, 24 (20 at build, 4 for the implementation review's M1, M2 and L1): the prompt facts to anyone with no secret; the locked-out parent seeing them over RPC; the child's take-over and the parent's recovery, both resets and the set-after-reset kept; a clearing sign-in leaves the history; every kind with ids, never names (checked in a database dump); refused changes and sets write nothing; wrong tries kept across a reset, never zero; 40 wrong tries and 10 changes grouped without hiding a reset; the reset told at every Administrator sign-in for 30 days, after a PIN change too, then not; shown once, not twice, at the first sign-in; never to a Child; the history refused to Adult, Child and Guest over RPC; 365 days fixed, scrubbed; the fixed pruner ignoring the setting and running after an audit failure (EBG-0181); erasing an Administrator who changed the PIN leaves the lines with `erased` and no name bytes in the file; never in an export; only the age rule deletes (source scan); both command-line tools; migration 7 from schema 6, with notices kept, run twice. Existing tests updated for the new status fields, the 30-day repeat and schema version 7.
* **Playwright (Chromium)**: 207 passed, 5 skipped, including five new tests (prompt facts with and without a reset; the reset notice after a new PIN; the history card with a set after a reset, a reset, grouped wrong tries and a consent; Administrator only).
* **Live check on the real backend** (a separate backend process over stdio and the real `jarvis.tools.reset_admin_pin` in its own process, on a throwaway database): reset as "the child"; the child signs in as the Administrator with no PIN asked and sets their own; the parent's PIN is refused; `profile.switchRequirements` - no sign-in - returns the reset time, the set time and `setAfterReset: true`; the parent resets again, signs in, sets a new PIN; the reset is told at that sign-in and the next; the history lists both resets, both sets after a reset, the parent's refused try and the first set; the child is refused the history; neither PIN appears in the database file.
* **Windows pytest: 1634 passed, 6 skipped** (1610 before WP2, plus 24 new: 20, then 4 for the review fixes). **Linux (`python:3.12-slim` Docker): ruff clean, version check agrees, pytest 1634 passed, 6 skipped, validator 0 errors.** Both re-run after the review fixes.
* ruff clean; `cargo check --locked` clean; `npm run build` clean.

## 11.2A Implementation reviews

**Copilot (bridge `ESR-0063`/`WP2`): Conditional Pass.** P1 to P9 as designed; deviations 1 to 6 disclosed and sound (EBG-0181's fold correct; the `erased` marker sound - ids are UUIDs, so no collision); no in-app route found to clear or shorten the history; every line in its event's transaction; reset and the notices serialised by `BEGIN IMMEDIATE`; the unauthenticated facts show no PIN, hash or name; the guides' recovery steps work as written.

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | The one-time "PIN set" notice still credited a set after a reset to a profile name ("from the Robert profile") | **Fixed**: such a notice holds nothing and is never credited; while the reset notice shows (30 days) it is dropped, since the reset notice gives the set time; tested |
| Medium M2 | Erasure left the profile's name in an unread "PIN set" notice in `profiles.db` | **Fixed**: the notice now holds a profile id (named when shown); erasure replaces the id - or a name in a notice from before this change - with `erased`; tested on the raw file bytes; data map updated |
| Low L1 | "Set after that reset" shown in red for up to 12 months, even after the parent's own forgotten-PIN reset, and not cleared by a later change | **Fixed**: a PIN change clears it (a change needs the current PIN); red for 30 days, then plain; tested |
| Low L2 | Erasure's history update and the profile delete are separate transactions | Accepted: the history is updated first, so a failure between leaves no id behind, and the erasure can be repeated |
| Low L3 | The migration comment said NULL on erasure | **Fixed** |
| Low L4 | Wrong tries reach the history only at the next Administrator sign-in or reset | Accepted and stated: until then they sit in the PIN row, which only those two read |

**Antigravity**: the first run (`gemini-4-carbon-high`) hit Antigravity's quota ("Individual quota reached", resets in about 3.5 hours). `run_reviewer.py` reported it as exit 5, "no verdict", not as a quota failure - the very defect EBG-0196 records. Per D-1 of EIP-ESR0063-001 the fallback is `gemini-4-neon-high`: rather than change `run_reviewer.py` outside a gated commit, the same headless command the script builds was run by hand with only the model changed, on the same prompt file plus a note of Copilot's fixes, under the same read-only allow-list (`--check-settings` passed first). It hit the same quota (exit 3): the quota is the account's, not the model's.

**Copilot re-check (bridge `ESR-0063`/`WP2`): Pass.** M1, M2 and L1 resolved; the four new tests fail without the fixes; nothing broken. Low: after a later change, the reset notice said "a new PIN was set on" the change's date - **fixed** ("most recently set or changed on").

**Programme Sponsor decision, 8 December 2026** (direct chat, "Commit on Copilot, Antigravity post-commit"): WP2 is committed on Copilot's implementation review and re-check; **Antigravity reviews the committed diff when its quota resets**, and anything it finds is fixed in a gated follow-up commit **before the next release** (`0.2.2`), so no household receives WP2 without both reviews. This departs from Section 1's "both reviewers at implementation" for this WP only.

**Approved** by the Programme Sponsor through the Sponsor Approval Service (`ESR-0063`/`WP2`, 2026-12-08T11:08:28Z on `6ef08c9`, no note), after deviations 1 to 6 were put to the Programme Sponsor with the approval request: the built result is approved as presented, the deviations included.

## 11.4 Commit, post-commit reviews and the follow-up fix (WP2b)

**Committed `b84bb63`** (approval 2026-12-08T11:08:28Z on `6ef08c9`; `submit-response` 11:14:03Z). **CI run 48063545984 green**; the informational WebKit job fails the same five microphone tests, 202 passed there (the five new PIN tests among them).

**Post-commit review - Copilot: Pass** (exactly the 28 files, records agree, 114 targeted tests passed). **Antigravity (`gemini-4-carbon-high`, after its quota reset): Conditional Pass**, one Medium, two Low, two Info:

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | The implementation-review L1 fix let a PIN change clear "set after a reset": a child who reset the PIN, set their own and changed it once would hide the takeover from the prompt; and that change was credited to a profile name | **Fixed in WP2b**: only a new set clears it; a change of a post-reset PIN is marked and never credited to a name; red for 30 days, plain after |
| Low L1 | An unread reset notice from a schema-6 household was dropped at the first sign-in after the upgrade | **Fixed in WP2b**: moved into the history in `take_notices`, told now and for 30 days, never duplicated |
| Low L2 | The consent store did not share the PIN's clock | **Fixed in WP2b** |
| Info I1 | `CHILDREN_AND_PRIVACY.md` could note the anonymised 12-month PIN-history lines at the next publication | For the `0.2.2` page refresh |
| Info I2 | PST-0001's Section 8 wording trailed the commit | Refreshed with the WP2b records |

**WP2b** (bridge `ESR-0063`/`WP2b`): `jarvis/identity/pin_history.py`, `admin_pin.py`, `service.py`, `src/AdminPin.jsx`, `jarvis/tests/test_pin_history.py` (the old L1 test reversed; three new tests). 137 targeted tests, ruff and the build clean; **Linux (`python:3.12-slim` Docker): pytest 1636 passed, 6 skipped, validator 0 errors.** **Copilot implementation review: Pass**, two Lows - the moved reset line is ordered by insertion, so a PIN set after the reset but before the old notice was first read would rank before it; **accepted**: an Administrator sign-in always reads the notices first (`profile.select` and, at start-up, `pin.takeNotices`), so a set cannot come first in practice. **Approved** by the Programme Sponsor through the Sponsor Approval Service at 2026-12-08T15:58:17Z on `b84bb63` - recorded under the parent work package's name `WP2` rather than `WP2b` (the request named WP2b; the approval came straight after it, on exactly the state built), so `submit-response` ran under `WP2`. Antigravity reviews WP2b with its next quota, before `0.2.2`.

## 11.3 For the Programme Sponsor with the approval

The protection reaches a household only in a release. Recommendation: release `0.2.2` once WP3 (EBG-0185, moderation hardening, also a Child-safety fix) is committed, so both arrive together, rather than one release per WP.

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.6 | 8 December 2026 | Claude Engineering Implementer | Committed b84bb63; CI green; post-commit Copilot Pass, Antigravity Conditional Pass (M1: a change hid a post-reset set). Follow-up fix WP2b built and reviewed (Copilot Pass). |
| 0.5 | 8 December 2026 | Claude Engineering Implementer | Implementation review: Copilot Conditional Pass (M1, M2 fixed; Lows fixed or accepted), re-check Pass; Antigravity out of quota, to review after commit (Programme Sponsor decision). Windows and Linux 1634 passed. |
| 0.4 | 8 December 2026 | Claude Engineering Implementer | Built (Section 11): six deviations and clarifications, notably EBG-0181 folded in; 20 new tests, Playwright 207 passed, a live check on the real backend. |
| 0.3 | 8 December 2026 | Claude Engineering Implementer | Design approved, D-1 to D-4 as recommended. |
| 0.2 | 8 December 2026 | Claude Engineering Implementer | Design review: Copilot Conditional Pass (High H1: a locked-out parent never reaches Settings) and Antigravity Conditional Pass. Redesigned: the reset and set shown on the PIN prompt for anyone (P2); a 30-day rule replaces "until set and opened" (P3); ids not names, erasure kept honest (P6); fixed 12-month retention (P5); consent grants in the history (D-4); fuller tests and commit table. |
| 0.1 | 8 December 2026 | Claude Engineering Implementer | Drafted at ESR-0063 WP2 while WP1 awaited post-commit review (D22): a PIN history the app cannot clear, shown to every Administrator; the reset kept in front of the Administrator until a PIN is set and the history seen; recovery code deferred to EBG-0190. Found while drafting: after a reset the child can also set a PIN of their own. |
