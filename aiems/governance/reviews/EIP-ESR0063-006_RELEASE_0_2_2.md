# EIP-ESR0063-006 - Release 0.2.2

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-006 |
| Title | Engineering Implementation Package: WP6 Release 0.2.2 |
| Version | 0.3 |
| Status | Released (`v0.2.2`, run 48831362353); page 1.1 published |
| Session | ESR-0063 |
| Work Package | WP6 (added to the plan at the Programme Sponsor's direction) |
| Risk class | Standard (version, release workflow, public page text). Copilot before and after commit; Antigravity when its weekly quota allows (see Section 6). |

---

# 2. Purpose

Put ESR-0063's Child-safety work into households: WP2 and WP2b (a PIN reset the next sign-in cannot hide, EBG-0195) and WP3 (moderation hardened against the published bypass, EBG-0185 part a; the models kept loaded, EBG-0198). Each passed both reviewers before and after commit. Release `0.2.2`, refresh the public "Children and privacy" page for what changed, and make the page's build reproducible from the repository.

---

# 3. Changes

| # | Change |
|---|--------|
| R1 | **Version 0.2.2**: `VERSION` and the four build files (`scripts/sync_product_version.py`), plus the package's own entry in `package-lock.json` and `src-tauri/Cargo.lock` (the tool does not touch lock files, EIP-ESR0062-004); `--check` agrees. |
| R2 | **The release action (#41, from EBG-0184)**: `softprops/action-gh-release` 3.0.2 → **3.0.4**, pinned to its **commit** `8a0cd651e5b2365bd640854a3fa5dfc70e4875f3` (the `v3.0.4` tag ref points to a tag object, `28ab305d...`, dereferenced as at ESR-0062 WP1). Proven only by the release run; **rollback**: back to `3d0d9888cb7fd7b750713d6e236d1fcb99157228` (3.0.2) if that run fails on it. Moved here from WP5 (EIP-ESR0063-005 D-3). |
| R3 | **The public page source** `docs/user/CHILDREN_AND_PRIVACY.md` **1.1** (wording for the Programme Sponsor's approval, Section 4). |
| R4 | **The page build in the repository**: `scripts/build_children_privacy_page.py`, recovered from the ESR-0062 WP5 session record; `scripts/tests/test_build_children_privacy_page.py` rebuilds the **published 1.0 page byte for byte** (11,001 bytes, SHA-256 `86c51bd9...331c`) from a fixture copy of its source at `db0f9ef` (CI checks out one commit only), and checks the current page is self-contained; `markdown-it-py==4.2.0` pinned in the dev extras. Closes the carried item "the page's build script is not in the repository" (ESR-0062 Section 6A). |
| R5 | **Post-commit Lows folded in**: WP3 L1 - the warm-up started at backend start goes through the same guard as a sign-in, so a thread that cannot start never stops the backend; WP2b L1 - grouped post-reset PIN changes also say "after a reset". |
| R6 | **Guides**: the user guide, parents' guide and data map now say "for JARVIS Guardian Shell 0.2.2" (the PIN history, the Guest instructions and the checker's hardening "arrived in 0.2.2"). |
| R7 | Records: this EIP; ESR-0063; EBR-0001 (EBG-0184 #41 applied); PST-0001; REG-0001. |

---

# 4. The page text (for approval)

1. Version line: "**JARVIS Guardian Shell 0.2.2. Version 1.1 of this page, 11 December 2026.**"
2. In "The safety checker's limits", after "These are small tests: they do not show that it catches everything.": "Checkers like this can also be fooled on purpose, by adding harmless text to a harmful request or text that copies the checker's own instructions. Since version 0.2.2 JARVIS checks each part of a message as well as the whole, and refuses a message or answer that copies the checker's instructions; that stops the tricks published so far, not every trick there will be."
3. In "Erasing does not remove", before "and anything already sent to Anthropic": "a line in the household's PIN history that a child was allowed to use Claude, which holds no name and is deleted after 12 months, so that, for 12 months, a parent can see which decisions were really theirs;" (Antigravity's WP2 post-commit Info I1.)

---

# 5. Order after approval

1. Commit through `submit-response`; CI on the commit.
2. The Programme Sponsor pushes, then tags **`v0.2.2`** on the commit and pushes the tag (the release workflow refuses a tag that does not match `VERSION`).
3. The release run builds both installers and runs the real voice round trip on Windows and Apple Silicon; it is watched and recorded (R2's proof).
4. Only then, the page: `python scripts/build_children_privacy_page.py OUT` builds 1.1; its SHA-256 is recorded; the Programme Sponsor copies `index.html` into the page repository (`rmcneill2828-art/AI-Project`), commits and pushes; the served file is checked against the recorded hash.
5. Post-commit review; installing 0.2.2 on the PC (the open half of L4, with the Windows PIN reset from the real install folder).

---

# 6. Review note

Antigravity's Gemini allowance has a weekly limit (about 41% left on 11 December, then largely used by that day's reviews). The Programme Sponsor is asked whether this release, whose product changes were all reviewed by both reviewers already, proceeds on Copilot's review with Antigravity's after the weekly reset.


---

# 6A. Review Record

**Evidence:** Windows pytest 1692 passed, 6 skipped; Linux (`python:3.12-slim` Docker): ruff clean, version check agrees at 0.2.2, pytest 1692 passed, 6 skipped, validator 0 errors; `cargo check --locked` clean; the page test rebuilds the published 1.0 page byte for byte.


**Copilot implementation review (bridge `ESR-0063`/`WP6`): Pass.** R1-R7 checked (versions agree, lock files only the package's own entries, the action pinned in both places with its rollback, the page text accurate to the code and the data map, the build script self-contained and the byte-for-byte test passing, the two Low fixes right). Low L1: "a parent can always see" overclaimed against the 12-month limit - **fixed** ("for 12 months"). Infos: the `markdown-it-py` pin matters (kept); the WP4/WP5 drafts stay out of this commit.

---

**Approved** by the Programme Sponsor through the Sponsor Approval Service (`ESR-0063`/`WP6`, 2026-12-11T16:27:42Z on `f12ef22`, no note), with the page 1.1 text (Section 4, item 3 as corrected) and proceeding on Copilot's review, Antigravity's to follow after its weekly reset, put to the Programme Sponsor with the request.

---

# 7. Outcome

- **Commit:** `66e6ccf`, approved 2026-12-11T16:27:42Z, `submit-response` accepted 16:33:18Z. Copilot post-commit review: **Pass**, no findings.
- **CI** on `66e6ccf`: run 48827075628 **success** (the allowed-to-fail WebKit job: the known five microphone tests only).
- **Release:** tag `v0.2.2` pushed by the Programme Sponsor; release run 48831362353 **success** (`release`, `release-macos`), the voice round trip included. Published: `JARVIS.Guardian.Shell_0.2.2_x64-setup.exe` and `JARVIS.Guardian.Shell_0.2.2_aarch64.dmg`, each with its `.sha256`. R2 proven: the 3.0.4 pin works, no rollback needed.
- **Page 1.1:** built from `66e6ccf` (11,578 bytes, SHA-256 `5fe50c8ca50041576c87f68b405c682756a3f3c7d5e25b18a7b532c5cadac094`); committed to the page repository as `30ccd44` and pushed by the Programme Sponsor; the served page checked identical to that hash, 11 December 2026.
- **L4 done, 16 December 2026:** the Programme Sponsor installed 0.2.2 on the PC (profile database migrated to schema 7), ran the Windows PIN reset from the real install folder and set a new PIN. Settings, PIN history shows both lines; the database confirms `pinReset` at 12:13:58 and `pinSet` at 12:14:50, the second marked as set after a reset. The PIN prompt shows the reset as well (reported by the Programme Sponsor). Found there: the PIN forms have no styling (EBG-0201, Low).
- **`v0.2.0` and `v0.2.1` marked superseded** on GitHub by `v0.2.2`, at the Programme Sponsor's direction, 16 December 2026 (carried from ESR-0062).
- **Antigravity post-commit review: Pass**, 16 December 2026; no follow-up release needed. Low L1: the user guide's Section 1 still names the `0.2.1` installer files (to ESR-0063 WP5). Low L2: "stops the tricks published so far" slightly overstates the long-dilution result, 3 of 20 (soften at the page's next edit, EBG-0200). Three Info items accepted.
---

# 8. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.3 | 16 December 2026 | Claude Engineering Implementer | Outcome recorded (Section 7): released and page 1.1 published, 11 December; 0.2.2 installed on the PC and the PIN reset proven there (L4), `v0.2.0` and `v0.2.1` marked superseded, Antigravity post-commit Pass, 16 December. |
| 0.2 | 11 December 2026 | Claude Engineering Implementer | Copilot implementation review Pass; its Low L1 fixed ("always" overclaimed: "for 12 months"). |
| 0.1 | 11 December 2026 | Claude Engineering Implementer | Built at the Programme Sponsor's direction: version 0.2.2, the release action 3.0.4 pinned to its commit with a rollback, the page 1.1 text, the page build recovered into the repository and proven byte for byte, two post-commit Lows. |
