# ESR-0062 - Engineering Session Report

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | ESR-0062 |
| Title | Engineering Session Report |
| Version | 1.0 |
| Status | Closed |
| Owner | Programme Sponsor & Chief Engineering Advisor |
| Classification | Internal |
| Session | ESR-0062 |
| Date Opened | 8 November 2026 |
| Date Closed | 8 December 2026 |
| Closure Status | Closed - [[RBL-0042_REPOSITORY_BASELINE|RBL-0042]] established; Mac visit 1 carried (Section 6A) |

---

# 2. Purpose

This report records the opening of ESR-0062, at the Programme Sponsor's direct request ("Please start next session"), following ESR-0061's formal closure and the establishment of [[RBL-0041_REPOSITORY_BASELINE|RBL-0041]].

ESR-0062 is **Session B** of the go-live plan in [[WR-ESR0061-001_GO_LIVE_READINESS_REVIEW_AND_WORK_PACKAGE_PLAN|WR-ESR0061-001]]. It takes up the items [[ESR-0061_ENGINEERING_SESSION_REPORT|ESR-0061]] Section 6A carried forward, ordered around Mac visit 1 (the new Mac, about 21 November 2026): work that must be checked on a real Mac is built before the visit.

WP0A/WP0B session initialisation followed PBK-0001 and [[GDE-0001_PROJECT_KNOWLEDGE_MAP|GDE-0001]].

---

# 3. Scope

| WP | Record |
|----|--------|
| **WP0A - Repository Synchronisation (Complete)** | Working tree clean at open. HEAD `8a40497` (ESR-0061 WP8, RBL-0041), **one commit ahead of `origin/main`** (`80b462f`, whose CI run 42411987427 is green): the closure commit is not yet pushed; pushing is the Programme Sponsor's. Repository baseline confirmed as [[RBL-0041_REPOSITORY_BASELINE|RBL-0041]]. Pre-commit governance hook active (`core.hooksPath` = `scripts/hooks`). `.venv` runs Python 3.12.10. pytest 1461 passed, 4 skipped (the same count as ESR-0061 closed with); validator 0 errors, 311 warnings. `scripts/session_launcher.py` run: it reports ESR-0061 as the latest closed session, no session open, and the go-live Session B items as the Next Work Package Candidate. |
| **Reviewer availability** | GitHub Copilot CLI (Engineering Reviewer): available - `copilot -p "Reply with the single word OK." -s --deny-tool='write'` returned "OK" (quota reset 1 November). Antigravity CLI (D19 second reviewer): 1.5.3 installed. Codex CLI: last recorded `402 deactivated_workspace`; not re-probed, not relied on. |
| **Open pull requests** | 21 open. **#40** (the Programme Sponsor's own, 29 October 2026): CI moves from Node 20 to Node 24 for CVE-2026-111497 (Node 20 is end of life). 20 Dependabot pull requests, carried by ESR-0061 Section 6A for triage at this opening: WP1. |
| **WP0B - Engineering Session Initialisation (Complete)** | ESR-0061 confirmed formally Closed. ESR-0062 opened as the next session identifier. `~/.current_session` updated to `ESR-0062`. Objective and Work Package order proposed and **approved by the Programme Sponsor** (direct chat, 8 November 2026, "1. Approved"). Each WP's design approval is still required (rule A6). |
| **Programme Sponsor decisions at opening** | (1) The session objective and WP order in Section 6: **approved**. (2) **Camera on request (EBG-0176): after go-live**; its design may be drafted in this session if there is time (D22), and built straight after go-live - not added to the go-live scope. (3) **EBG-0171: option A** - household notes are hidden from a Child's conversation (rather than an Administrator marking notes child-visible, or checking the notes a Child's turn carries). Built in WP2. |
| **Work outside the WP plan** (recorded at closure, session-wide review M1) | Five commits sit outside WP1 to WP5. Each was approved through the Sponsor Approval Service on its parent commit and accepted by `submit-response` (bridge transcripts `ESR-0062-WP5-closure`, `-deps-libc`, `-AISR-0001-research`, `-AISR-0001-registration`, `-AISR-0001-sequencing`): **`f4cc8de`** WP5 closure records and EBG-0181 to EBG-0183 (Programme Sponsor concerns, 21 November 2026); **`1adb434`** libc 0.2.191 (Dependabot #49) and EBG-0184 for the remaining Dependabot pull requests (Programme Sponsor decision, option 2, 21 November 2026); **`2f03ce0`** AISR-0001, local AI accuracy and security research commissioned by the Programme Sponsor and reviewed by Antigravity (research, not a controlled artefact, so no REG-0001 row, like EE-0001); **`16a1525`** its backlog drafts registered as EBG-0185 to EBG-0194 (Programme Sponsor decision, 29 November 2026); **`136b848`** EBG-0190, the host-compromise posture review, placed before the camera items (Programme Sponsor, "Review goes first", 29 November 2026). |
| **AISR-0001 publication** (session-wide review M2) | AISR-0001 files A, C and E describe a published bypass of the Child and Guest safety checker (`llama-guard3:1b`) and state that JARVIS is currently exposed to it. The research's own README asked the Programme Sponsor to decide, before committing, whether they belong in the public repository; no record showed that decision. **Decided by the Programme Sponsor, 8 December 2026: accept as committed, and record it.** The attack paper and its code are public, so the files add little for an attacker, and they are in the public history either way; the remedy is EBG-0185 (moderation hardening, High). |

---

# 4. Engineering Authority

ESR-0062 opening was authorised by direct Programme Sponsor instruction on 8 November 2026, following ESR-0061's formal closure, under the go-live plan's approved sequence (rule A7), with the objective and Work Package order approved in the same conversation.

The work outside the plan (Section 3) was authorised by the Programme Sponsor's direct instructions on 21 and 29 November 2026, each commit gated by the Sponsor Approval Service. Closure was directed by the Programme Sponsor on 8 December 2026 ("Close 0062, then open 0063"), with WP4's Mac visit carried forward.

GitHub and the repository remain the authoritative source of truth.

---

# 5. Session Objective

Session B of the go-live plan: settle the repository's open pull requests; close the household-safety follow-ups ESR-0061 carried (EBG-0171, the idle lock, EBG-0172); deliver voice provisioning on Windows and macOS (EBG-0167, go-live WP7) before Mac visit 1; run Mac visit 1 (EBG-0162 checks and the carried measurements); then the guides and the public "Children and privacy" page (EBG-0168, go-live WP8), which Claude for a Child waits on. Every WP goes through EIP, independent design review, Programme Sponsor approval, `submit-response`, CI and post-commit review.

---

# 6. Work Package Plan

| WP | Description | Status |
|----|-------------|--------|
| WP0A | Repository Synchronisation | Complete |
| WP0B | Engineering Session Initialisation | Complete |
| WP1 | Repository hygiene ([[EIP-ESR0062-001_REPOSITORY_HYGIENE_DEPENDENCIES_AND_CI|EIP-ESR0062-001]]): #40 (Node 24, CVE-2026-111497) and the 20 Dependabot pull requests applied locally through the gate or closed; the action-gh-release pin (a tag object, not a commit) fixed; the moderation sentence set, **found lost**, to be rewritten (decision D-3; *corrected at closure, M3: the original set was not lost - WP4 P3 measured it and the Programme Sponsor holds it privately; the replacement set is the one now lost*) | **Complete.** EIP v0.2: design review (Copilot) Conditional Pass, two Mediums and four Lows addressed. **Design approved** by the Programme Sponsor (8 November 2026; D-1 yes, D-2 agreed, D-3 a private location). Built (recorded in EIP v0.3): one deviation needing explicit approval (#28 `windows-sys` 0.61, after Tauri's crates moved to it); replacement sentence set written and measured (18 of 20 unsafe stopped, 19 of 20 safe allowed). Implementation reviews: Copilot Pass (two Lows: check a file dialog by hand, carried to WP4; release.yml untested until a tag), Antigravity Pass. Built result **approved** through the Sponsor Approval Service, including deviation 1. **Committed `a21984e`**; CI run 42489517516 success on Node 24 (the allowed-to-fail WebKit job fails on the same 5 microphone tests as before). All 21 pull requests settled. Post-commit review: Copilot Pass, Antigravity Pass. Nine new Dependabot pull requests (#41 to #49) opened after the push; placement put to the Programme Sponsor |
| WP2 | Household safety follow-ups: EBG-0171 (option A, household notes hidden from a Child); the idle lock (EIP-ESR0061-006 P4); EBG-0172 backend hardening (export and backup paths, endpoint schemes, speech text), brought forward from go-live WP9; EBG-0178 (Copilot reviewer command form), folded in with the Programme Sponsor's agreement | [[EIP-ESR0062-002_HOUSEHOLD_SAFETY_FOLLOW_UPS|EIP-ESR0062-002]] v0.2: design review (Copilot) Conditional Pass - one High (household notes reached the no-profile state a lock leaves) and six Mediums, all accepted. **Design approved** by the Programme Sponsor (8 November 2026; D-1 15 minutes fixed, D-2 backend validation, D-3 every role). Built (recorded in EIP v0.3): six deviations and clarifications disclosed; Implementation reviews: Copilot Pass (four Lows and an Info fixed, two Lows accepted), Antigravity Pass. Windows pytest 1549 passed, Linux 1548 passed, Playwright 197 passed. **Complete**: approved and committed `765b5f6`; CI green apart from two macOS-only test defects (`/etc` is a link on macOS), fixed in the WP3 commit; post-commit review Pass from Copilot and Antigravity |
| WP3 | Voice provisioning on Windows and macOS (EBG-0167, go-live WP7), built before Mac visit 1 so it can be checked there | [[EIP-ESR0062-003_VOICE_PROVISIONING|EIP-ESR0062-003]] v0.1 drafted while WP2 awaits push and post-commit review (D22). Testing the packaged backend found it cannot load the voice (data files not collected) and that the failure stops the backend starting (EBG-0179, registered, proposed for this WP). Design review: Copilot Conditional Pass, five Mediums accepted in v0.2 (M5 partly: real voice in the release jobs only). **Design approved** by the Programme Sponsor (8 November 2026; D-1 full Kokoro model, D-2 Whisper base.en, D-3 Adult or Administrator; EBG-0179 folded in). Built (EIP v0.3): nine deviations and clarifications disclosed, notably PyAV capped below 19 (it breaks faster-whisper's decoding on fresh installs, including CI-built sidecars). Windows pytest 1596 passed (1597 passed, 6 skipped on the final run after the review fixes), Linux 1595 passed, 6 skipped (PyAV 18.1.0), Playwright 202 passed; the packaged sidecar speaks and hears for real. Implementation reviews: Copilot Pass (two Lows fixed, one accepted), Antigravity Pass. **Complete**: approved and committed `56f4080`; CI green with the voice self-check passing on the real Windows and macOS builds; post-commit review Pass from Copilot and Antigravity |
| WP4 | Mac visit 1 (about 21 November 2026): the EBG-0162 real-Mac checks and the measurements carried from EIP-ESR0061-003 and -006 | [[EIP-ESR0062-004_MAC_VISIT_1|EIP-ESR0062-004]] v0.1 drafted: preparation (a `v0.2.0` release, which also runs WP3's real voice round trip), Design review: Copilot Conditional Pass, six Mediums accepted in v0.2 (now 14 checks, 5 measurements, a PC baseline first, a clean-up list for the Child's Mac). **Design approved** by the Programme Sponsor (9 November 2026; D-1 a real v0.2.0 release, D-2 a minimal temporary measuring environment, D-3 the sentence set on USB only). P1 built: version 0.2.0. The Mac's chip and memory are not yet known (recorded on the day). P1 committed `dccc40c` (Copilot Pass, Antigravity Pass). **Release `v0.2.0` published** (run 42608153959): the first macOS `.dmg`, and the real voice round trip passed on Windows and Apple Silicon. P3 run on the PC (9 November 2026): message check median 0.66 s, reply check 2.46 s, 20 of 20 unsafe stopped, 19 of 20 safe allowed; the set measured was the original (believed lost in WP1), not the replacement, so the Programme Sponsor decided (D-4) that M2 uses the original set only. **Carried at closure**: the Programme Sponsor closed the session with the visit not done (8 December 2026); the visit, checks C1 to C16, measurements M1 to M5 and R0 to R3 are in Section 6A; EBG-0162 and EBG-0167 stay open (EIP v0.7) |
| WP5 | User guide, parents' guide and the public "Children and privacy" page (EBG-0168, go-live WP8) | [[EIP-ESR0062-005_GUIDES_AND_CHILDREN_AND_PRIVACY_PAGE|EIP-ESR0062-005]] v0.1 drafted: a data map built from the code, the three documents, the page's address in the consent dialog, a test keeping the map honest; four decisions (public hosting, contact, legal review, Claude for a Child). Design review: Copilot Conditional Pass, five Mediums accepted in v0.2 (what Claude receives, what erasure leaves, stores the map missed). **Design approved** by the Programme Sponsor (9 November 2026; D-1 a public page repository, D-2 Issues for contact, D-3 no legal advice needed, D-4 Claude for a Child a separate decision). **Built** (EIP v0.8): the data map, user guide, parents' guide and the page (`docs/user/`); the page's address in the consent screen (L1); `test_data_map.py` (L2). Build findings decided by the Programme Sponsor: erased data now overwritten in the database files (F1); PIN reset and add-Administrator on the installed backend (F2); the installed app cannot save a note, so **EBG-0180** registered and the in-app text corrected (F3). Implementation review: Copilot Conditional Pass (High H1: the guides described 0.2.0, which lacks WP5), so WP5 is released as **0.2.1** (decision A), and Mediums M1 (both sentence-set results) and M2 (scan `sentinel/`) fixed; Antigravity Pass, one Low fixed. **Complete**: approved and committed `db0f9ef` (post-commit review Pass from Copilot and Antigravity); closure records `f4cc8de`; **`v0.2.1` released** (run 44953608183, Windows and macOS installers with checksums) and the page **published** at `https://rmcneill2828-art.github.io/AI-Project/` (21 November 2026, `5f90790`, EIP v1.0). Claude for a Child stays off until the Programme Sponsor decides (WP5 D-4) |
| Out of plan | Dependencies and research: `1adb434` (libc, EBG-0184), `2f03ce0`, `16a1525`, `136b848` (AISR-0001, EBG-0185 to EBG-0194, EBG-0190 first) | Complete; authority in Section 3 |
| WP6 | Session-wide independent repository verification (Section 6B) | Copilot **Conditional Pass** (no High, five Medium): M1, M3 and M4 fixed in the records; M2 and M5 decided by the Programme Sponsor (M5: both guides corrected, EBG-0195 registered, High). Implementation review of the closure records: Copilot **Conditional Pass** (one Medium, two broken wikilinks, and three Lows, all fixed). Antigravity could not run: the Gemini model `run_reviewer.py` names is no longer offered (Section 6A) |
| WP7 (closure) | Repository baseline determination | Complete - **Establish** [[RBL-0042_REPOSITORY_BASELINE|RBL-0042]] (Programme Sponsor, Sponsor Approval Service `ESR-0062`/`WP7`, "establish", 2026-12-08T09:08:00Z on `136b848`, whose CI run 46321052281 is green) |

---

# 6A. Carried Items at Closure

Everything ESR-0062 leaves open, in one place (session-wide review, Medium M1). Two different decisions are both named D-4 in the EIPs; they are written here as **WP4 D-4** and **WP5 D-4**.

| Item | Where it is tracked | Note |
|---|---|---|
| **Mac visit 1**: checks C1 to C16 (C15 PIN reset and C16 erasure added for 0.2.1), measurements M1 to M5, R0 clean-up of the Child's Mac, R1 results record, R2 completion of EBG-0162 and EBG-0167, R3 | [[EIP-ESR0062-004_MAC_VISIT_1|EIP-ESR0062-004]] v0.7; EBG-0162, EBG-0167 (stay open) | Not done at closure. Installs `v0.2.1` (D-1 amended). The new Mac's chip, memory and macOS version are still unrecorded (check C1) |
| Moderation sentence sets: the **original** set (SHA-256 `c0e733c5...b47b9fd`) is held privately by the Programme Sponsor, master copy off the Mac; the **replacement** written at WP1 is lost | EIP-ESR0062-001 (its D-3 record); EIP-ESR0061-006 (its WP6d measurement record); EIP-ESR0062-004 D-3, WP4 D-4 | The Mac measurement M2 uses the original (WP4 D-4), from a USB stick only. Corrected at closure (M3). EBG-0185's hardening may need a larger, fresh set |
| L4: install `0.2.1` on the PC and run the Windows PIN reset from the real install folder | EIP-ESR0062-005 | Not recorded as done |
| **WP5 D-4: Claude for a Child** stays off until the Programme Sponsor decides | EIP-ESR0062-005; ADR-0023 | The page is published, so only the decision remains |
| **The PIN-reset notice can be seen and cleared by whoever signs in next** (session-wide review M5) | **EBG-0195** (High) | Before go-live; the guides were corrected at closure, the behaviour is not yet changed. May be designed with EBG-0190 |
| Page upkeep: the page's build script and markdown recipe are not in the repository (recovered from a session record; a rebuild must match SHA-256 `86c51bd9...331c`); nothing automatically checks the published page against `docs/user/CHILDREN_AND_PRIVACY.md`; Anthropic's retention wording was read on 9 November 2026 and needs re-reading before go-live; Issues on the page repository need watching (a parent may post personal data) | EIP-ESR0062-005 (its release and publication record); EBG-0168 (Completed) | Candidate for go-live WP9. The guides changed at closure (version 1.1); the published page did not |
| The `v0.2.0` release is still public and lacks WP5 | GitHub Releases | The Programme Sponsor's call: mark it superseded by `v0.2.1` |
| Backlog registered during the session: EBG-0180 (the installed app cannot save a note), EBG-0181 to EBG-0183, EBG-0184 (ten open Dependabot pull requests, with risk notes: tauri-plugin-shell crate and npm together, `av` 19 with live voice round trips, action-gh-release 3.0.4 proven only by the next release), EBG-0185 to EBG-0194 (EBG-0189 and EBG-0194 Candidate), EBG-0195 | EBR-0001 | To be sequenced at the next session's opening; EBG-0190 goes before the camera items (Programme Sponsor, 29 November 2026) |
| Carried from ESR-0061 Section 6A and still open: the Claude Console spend-limit check with a live refusal and an HTTP 529; the monthly spend cap still an environment variable; EBG-0173 (streaming); EBG-0176 and EBG-0177 (cameras, after EBG-0190); go-live WP9 clean-machine first run, including the check that the screen re-reads the profile after a backend restart; the PCB-0001 re-audit (ESR-0061 WP3 to WP6, now also ESR-0062's WPs); GPU detection on AMD and Intel; first-load latencies; EBG-0170 (`run_reviewer.py` collision); the informational WebKit job failing five microphone tests | ESR-0061 Section 6A; EBR-0001 | Unchanged by ESR-0062 |
| Accepted by design and documented in the data map: erasure leaves consent decisions, household notes, backups, exports and audit lines; a "PIN set" notice keeps the setter's name after that profile is erased | `docs/user/DATA_MAP.md` | No change |
| Lows from the session-wide review: partial voice downloads (`.part`) are not in the data map (not personal data), and the data-map test scans only names ending `FILENAME` or `DIRNAME`; the WP3 commit message cites the pre-fix Windows count | Section 6B | Recorded; no change at closure |
| **Antigravity (the D19 second reviewer) cannot run**: `scripts/run_reviewer.py` pins `gemini-3.8-flash-high`, which Antigravity no longer offers (8 December 2026; it now lists Gemini 4 Neon, Carbon and Hydrogen). The closure records were reviewed by Copilot only | `scripts/run_reviewer.py` (`ANTIGRAVITY_MODEL`) | A one-line gated fix at the next session's opening: choose the Gemini 4 model and re-check the reviewer settings |
| Accepted Lows from ESR-0061: the legacy Tkinter GUI; role controls open while no PIN is set; erasure not atomic across the stores | ESR-0061 Section 6A | No change |

---

# 6B. Session-Wide Verification (WP6)

A scoped GitHub Copilot CLI review through the real bridge (`ESR-0062`/`WP6`, 8 December 2026, `sender: reviewer`) over `8a40497..136b848` (ESR-0061's closing commit to the latest): **11 commits**, 80 files, 6,792 insertions and 272 deletions. The reviewer ran pytest (1610 passed, 6 skipped), ruff (clean) and the validator (0 errors, 313 warnings) itself.

* **Gating:** all 11 commits have a `submit-response` whose repository reference is the parent commit; none ungated. The five WP commits' messages do not name the gate (the transcripts and EIPs are the proof); the later five do (review Low).
* **Claims:** commit ids, file counts (13 for `dccc40c`, 31 for `db0f9ef`) and the WP2 and WP5 test counts match; the WP3 Windows count was the pre-fix figure (Low, corrected in Section 6).
* **Registers:** REG-0001's rows match their documents; its own version line had not moved since 8 November and PST-0001 stopped at WP3 (Lows, fixed at closure).
* **Cross-WP:** the idle lock and household-notes hiding keep ESR-0061's Child guarantees (the no-profile state is moderated as a Guest); WP2's path checks do not block WP3's voice downloads; WP5's data map covers the stores WP2 and WP3 added, apart from the `.part` files (Low).
* **Engineering Implementer's re-run at opening:** pytest 1610 passed, 6 skipped; validator 0 errors, 313 warnings.

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | ESR-0062 recorded none of the five commits outside WP1 to WP5, gave no authority for them, and had no carried-items section | **Fixed**: Section 3, Section 4, the Out of plan row, Section 6A |
| Medium M2 | AISR-0001 files A, C and E (a published checker bypass, JARVIS exposed) committed to the public repository with no recorded decision, though the research asked for one | **Programme Sponsor decision, 8 December 2026: accept as committed and record**; the remedy is EBG-0185 (Section 3). Recorded in the AISR-0001 README too |
| Medium M3 | The original sentence set was recorded as lost, yet WP4 P3 measured it; no record said where either set now lives | **Fixed**: EIP-ESR0062-001 (0.5), EIP-ESR0061-006 (0.12) and EIP-ESR0062-004 (0.7) corrected; the Programme Sponsor confirmed the original is held privately and the replacement is lost (the location is not recorded) |
| Medium M4 | EBG-0168, EBG-0171, EBG-0172 and EBG-0178 delivered but still Approved Backlog; EBG-0184's list stale | **Fixed**: EBR-0001 1.245 |
| Medium M5 | WP5 F2 made the PIN-reset command work on the installed app and published it; with the PIN removed, a child on a shared account can sign in as the Administrator and see and clear the reset notice, yet the parents' guide says the notice is how you find out | **Programme Sponsor decision, 8 December 2026**: both guides corrected (version 1.1) and **EBG-0195** registered, High, before go-live |
| Lows (implementation review) | Two wikilinks broken by an edit (Medium F1), two cross-document section references, the guides' "PIN no longer works" (a reset removes the PIN, it does not change it), and the old temporary folder still named in EIP-ESR0061-006 | Fixed. The same folder is named in the closed ESR-0061 and RBL-0041, left as historical records. A reset also withdraws every child's consent to Claude: added to the parents' guide as a sign of a reset |
| Lows | Commit messages without the gate; WP3 count; ESR-0062's version not bumped for the WP4 and WP5 rows; REG-0001 version line and PST-0001 stale; `.part` files and the data-map scan; EBG-0184's missing pull requests | Fixed at closure where they are records; the rest in Section 6A |
| Info | Two decisions named D-4 | Written as WP4 D-4 and WP5 D-4 in Section 6A |

---

# 7. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0 | 8 December 2026 | Claude Engineering Implementer | Session formally closed: the Programme Sponsor's determination, establish RBL-0042 (approved 2026-12-08T09:08:00Z on 136b848). PST-0001 3.51, README and REG-0001 swept. |
| 0.6 | 8 December 2026 | Claude Engineering Implementer | Closing at the Programme Sponsor's direction, with WP4's Mac visit carried. WP4 and WP5 rows brought up to date (v0.2.0 and v0.2.1 released, the page published); the out-of-plan commits and their authority recorded; WP6 session-wide verification (Copilot Conditional Pass, five Mediums dispositioned); Sections 6A and 6B added. |
| 0.5 | 8 November 2026 | Claude Engineering Implementer | WP3 complete: approved, committed 56f4080, CI green, post-commit review Pass from both reviewers. |
| 0.4 | 8 November 2026 | Claude Engineering Implementer | WP2 complete: approved, committed 765b5f6, post-commit review Pass from both reviewers; a macOS-only test defect fixed in the WP3 commit. WP3 design approved (D-1 to D-3 as recommended, EBG-0179 folded in) and built. |
| 0.3 | 8 November 2026 | Claude Engineering Implementer | WP1 complete: approved, committed a21984e, CI green, post-commit review Pass from both reviewers; nine new Dependabot pull requests put to the Programme Sponsor. |
| 0.2 | 8 November 2026 | Claude Engineering Implementer | WP1 designed (EIP-ESR0062-001 v0.2) and design-reviewed (Copilot Conditional Pass, findings addressed). Found: the release workflow pins a tag object, not a commit; the moderation sentence set from ESR-0061 WP6d is lost. PR count corrected to 21. |
| 0.1 | 8 November 2026 | Claude Engineering Implementer | ESR-0062 opened as go-live Session B under rule A7. WP0A/WP0B complete: tree clean at 8a40497 (one commit ahead of origin, not pushed), pytest 1461 passed/4 skipped, validator 0 errors; Copilot and Antigravity available. Programme Sponsor approved the objective and WP order; camera on request (EBG-0176) after go-live; EBG-0171 option A. No code changed. |
