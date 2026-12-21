# EIP-ESR0063-008 - Release 0.2.3

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-008 |
| Title | Engineering Implementation Package: WP8 Release 0.2.3 |
| Version | 0.5 |
| Status | Released (`v0.2.3`, run 50614217381); post-commit review Pass; page published; on-PC checks done, one defect found (EBG-0213) |
| Session | ESR-0063 |
| Work Package | WP8 (EIP-ESR0063-007 D-5: the release after WP7, as its own step) |
| Risk class | Standard (version, release workflow, public page text) |

---

# 2. Purpose

Put WP5 and WP7 into households: a first answer in about 1 s instead of 10 s, nothing left behind on closing and old leftovers removed (EBG-0202), Ollama reached by address and never through a proxy (EBG-0204), the dependency updates and two screen defects of WP5. Each was reviewed before and after commit.

---

# 3. Changes

| # | Change |
|---|--------|
| R1 | **Version 0.2.3**: `VERSION`, the five build files (`scripts/sync_product_version.py`), and the package's own entry in `package-lock.json` and `src-tauri/Cargo.lock`. |
| R2 | **The release action 3.0.4 → 3.0.6** (#59, EBG-0203), pinned to its signed **commit** `76df9a0d4636bcedaa4271df5a97749b18adabf5` (the `v3.0.6` tag is a tag object, dereferenced). Its changes: files matched twice are uploaded once, re-runs replace generated notes, dependency updates; nothing this workflow's two inputs depend on. Proven only by the release run. **Rollback:** `8a0cd651e5b2365bd640854a3fa5dfc70e4875f3` (3.0.4). |
| R3 | **The public page 1.2** (`docs/user/CHILDREN_AND_PRIVACY.md`), wording for approval in Section 4; its test looks for 0.2.3. |
| R4 | **Guides:** the parents' guide 1.4 (the same correction), the user guide 1.5 (file names; a new paragraph on updating), the data map (0.2.3 is no longer "the next release"). |
| R5 | **Records:** this file; WP7b's outcome in EIP-ESR0063-007; ESR-0063; PST-0001; EBR-0001 (EBG-0203: #59 applied); REG-0001. |

---

# 4. The page text (for approval)

1. The version line: "**JARVIS Guardian Shell 0.2.3. Version 1.2 of this page, 19 December 2026.**"
2. In "The safety checker's limits", "that stops the tricks published so far, not every trick there will be." becomes: "**that stops many of these tricks, not all of them: in the developer's own tests a few still got through.**"

The published sentence claims too much: after WP3, 3 of 20 test variants of one published trick still got past the checker (EIP-ESR0063-003; better checkers are EBG-0200). The parents' guide gets the same correction.

---

# 5. Order after approval

1. Commit through `submit-response`; the Programme Sponsor pushes; CI green, macOS included.
2. The Programme Sponsor tags **`v0.2.3`** on that commit and pushes the tag. The release run builds both installers, runs WP7's checks on the Windows one (backend, clean-up, install and uninstall) and the voice round trip, then publishes. It is watched and recorded (R2's proof), and the release checked: one release, with both installers and both checksum files, since the two jobs publish to it at the same time.
3. The page is built, its SHA-256 recorded, published by the Programme Sponsor and the served file checked.
4. **0.2.3 installed on the PC over 0.2.2**, with the checks EIP-ESR0063-007 Section 9D left for it:
   * the upgrade by the installer's own pages, with the profiles, settings and Claude key kept;
   * the old `_MEI` leftover of 0.2.2's last close gone within a start or two, once over an hour old;
   * the whole app closed while idle and during a reply: nothing left in the temporary folder, no JARVIS process left, Ollama's models unloaded;
   * voice, both ways; saving the Claude key;
   * the "still running" message, with the PIN reset command open. The command removes the PIN at once, so this is optional: a new PIN must be set afterwards.
5. Post-commit review. `v0.2.2` marked superseded if the Programme Sponsor wishes.

**If 0.2.3 misbehaves:** uninstall it, then install `v0.2.2`. The data in `~/.jarvis` stays and its format is the same. Uninstalling first matters: 0.2.2's installer does not know 0.2.3's program folder and would leave it behind (about 300 MB, harmless). Going back also brings back 0.2.2's slow first answer and the files it leaves on closing. Not tried on a real computer.

---

# 6. Review Record

**Copilot implementation review (19 December 2026): Conditional Pass** (two Medium, three Low). Versions, lock files, page wording against the measured results, order and records found right.

| Finding | Disposition |
|---|---|
| M1: could not confirm that `76df9a0d` is the v3.0.6 commit (no network there) | **Confirmed by the Engineering Implementer:** GitHub's API resolves the tag `v3.0.6` to this commit, signed and verified, 13 December 2026; Dependabot's #59 names the same one |
| M2, L3: going back to 0.2.2 would leave 0.2.3's folder, and its faults return | **Adopted:** Section 5 |
| M1 (part): the two jobs publish in parallel | **Adopted:** the finished release is checked (Section 5). The three releases since 0.2.0 were published this way |
| L1: the user guide says profiles and settings are kept on updating, before the PC check | **Kept:** a real 0.2.2 to 0.2.3 upgrade on a clean GitHub machine kept the profile (EIP-ESR0063-007 Section 9D), and no installer touches `~/.jarvis`. The PC check confirms it |
| L2: the data map was edited without a new date | **Fixed:** dated 19 December 2026 |

**Evidence:** the 0.2.3 backend built on the PC: first answer 1.0 s, closed in 1.03 s, nothing left behind, every clean-up check passed; `cargo check --locked` clean. Linux in Docker: 1,786 passed, 8 skipped; ruff, version check and validator clean.

**Outcome (20 December 2026):**

- Approved through the Sponsor Approval Service (2026-12-19T18:44:08Z on `c1a10c2`); committed `666b736`; CI run 50526737119 green (the advisory WebKit job failed on its five known microphone tests).
- **Released:** tag `v0.2.3` on `666b736`, run 50614217381, both jobs green with the installer, clean-up and voice checks. **One release with four files;** both installers downloaded and their checksums matched. This proves the release action 3.0.6 (R2).
- **Copilot post-commit review: Pass,** no High or Medium. L1 (records behind the release): updated here. L2, L3: the on-PC checks, and the way back to 0.2.2, stay as Section 5 states them.
- **Page 1.2** built from `666b736`: 11,611 bytes, SHA-256 `4f201c51d168c6bcd7ae9689c6a7d9ef003726c3010fe0de18df1d7ac569bebf`. Published by the Programme Sponsor; the served file's checksum matches.
- **0.2.3 on the PC** (installed over 0.2.2 by the Programme Sponsor):
  - the old `_MEI` folder removed at the first start (142 MB): **right**;
  - closed while idle: no process, temporary folder or loaded model left: **right**;
  - a long local answer in about 30 s (`qwen3.5:4b`): right, but it opens by talking about itself (EBG-0212);
  - closed during a reply: no process or temporary folder left, but **both AI models stayed loaded: a defect** (EBG-0213, Medium). The backend was stopped by force before it could unload them;
  - the profiles, settings and Claude key kept by the upgrade, and voice working both ways: **right** (confirmed by the Programme Sponsor, 21 December 2026). Saving the Claude key again was not repeated.

---

# 7. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.5 | 21 December 2026 | Claude Engineering Implementer | On-PC checks completed. |
| 0.4 | 20 December 2026 | Claude Engineering Implementer | Page published; first on-PC checks; EBG-0212 and EBG-0213 found. |
| 0.3 | 20 December 2026 | Claude Engineering Implementer | Released; outcome recorded. |
| 0.2 | 19 December 2026 | Claude Engineering Implementer | Copilot implementation review addressed: the way back to 0.2.2, the release check. |
| 0.1 | 19 December 2026 | Claude Engineering Implementer | First draft, built. |
