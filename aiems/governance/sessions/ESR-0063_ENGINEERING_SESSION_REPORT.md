# ESR-0063 - Engineering Session Report

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | ESR-0063 |
| Title | Engineering Session Report |
| Version | 0.17 |
| Status | Open |
| Owner | Programme Sponsor & Chief Engineering Advisor |
| Classification | Internal |
| Session | ESR-0063 |
| Date Opened | 8 December 2026 |
| Date Closed | - |
| Closure Status | Open - before-go-live safety |

---

# 2. Purpose

This report records the opening of ESR-0063, at the Programme Sponsor's direct request ("start new session"), following ESR-0062's formal closure and the establishment of [[RBL-0042_REPOSITORY_BASELINE|RBL-0042]] the same day.

ESR-0063 takes up the before-go-live safety items [[ESR-0062_ENGINEERING_SESSION_REPORT|ESR-0062]] Section 6A carried forward, and restores the second independent reviewer.

WP0A/WP0B session initialisation followed PBK-0001 and [[GDE-0001_PROJECT_KNOWLEDGE_MAP|GDE-0001]].

---

# 3. Scope

| WP | Record |
|----|--------|
| **WP0A - Repository Synchronisation (Complete)** | At the request (8 December 2026) the working tree was clean at `136b848`, level with `origin/main`, CI run 46321052281 green; but **ESR-0062 was still open** (WP4's Mac visit not done, session-wide steps not started), so the Programme Sponsor chose to close it first ("Close 0062, then open 0063"). ESR-0062 closed at `fa7c9cd` (RBL-0042 established; post-commit review Copilot **Pass**, two Lows on RBL-0042's wording, taken into WP1). `fa7c9cd` is one commit ahead of `origin/main`; pushing is the Programme Sponsor's. Pre-commit governance hook active (`core.hooksPath` = `scripts/hooks`). `.venv` runs Python 3.12. pytest 1610 passed, 6 skipped; validator 0 errors, 313 warnings; ruff clean. `scripts/session_launcher.py` run at the request: it reported ESR-0062 open, so it was re-read after the closure sweep. Sponsor Approval Service reachable over the tailnet with the agent token. |
| **Reviewer availability** | GitHub Copilot CLI (Engineering Reviewer): available (probe answered; three agentic reviews used at ESR-0062 closure). **Antigravity (D19 second reviewer): unavailable at opening** - `scripts/run_reviewer.py` pinned `gemini-3.8-flash-high`, which Antigravity no longer offers; it now lists Gemini 4 Neon, Carbon and Hydrogen. Restored in WP1 (`gemini-4-carbon-high`). Codex CLI: last recorded `402 deactivated_workspace`; not relied on. |
| **Open pull requests** | Ten, all Dependabot, grouped as EBG-0184: #41, #42, #43, #44, #46, #47, #48, #50, #51, #54. WP5. |
| **WP0B - Engineering Session Initialisation (Complete)** | ESR-0062 confirmed formally Closed. ESR-0063 opened as the next session identifier. `~/.current_session` updated to `ESR-0063`. Objective and Work Package order proposed and **approved by the Programme Sponsor** (8 December 2026, "Before-go-live safety"). Each WP's design approval is still required (rule A6). |
| **Programme Sponsor decisions during the session** | (1) **Claude for a Child: allowed, off by default** (8 December 2026; ESR-0062's EIP-ESR0062-005 decision D-4, open since November): an Administrator may switch it on for a Child from Settings, as built - consent, the PIN and the child's acknowledgement still required; the guides already say so, no change. (2) **One JARVIS household per computer account, the child's set up by the parent with a setup code** (8 December 2026; WP4, finding P2). (3) Household security actions on the Programme Sponsor's own computer the same day; the details are kept in a private note. (4) **WP4's decisions** (20 December 2026): D-1 to D-6 as recommended, with D-3 changed to a separate key ([[WR-ESR0063-001_HOST_COMPROMISE_POSTURE_REVIEW|WR-ESR0063-001]] Section 8). Four builds are required before go-live: EBG-0205 to EBG-0208. |

---

# 4. Engineering Authority

ESR-0063 opening was authorised by direct Programme Sponsor instruction on 8 December 2026, following ESR-0062's formal closure, with the objective and Work Package order approved in the same conversation.

GitHub and the repository remain the authoritative source of truth.

---

# 5. Session Objective

Before-go-live safety: restore the second independent reviewer; stop a PIN-reset notice being seen and cleared by whoever signs in next (EBG-0195); harden Child and Guest moderation against the published bypass (EBG-0185); review how JARVIS's host computer could be compromised, including the PIN-reset path (EBG-0190); settle the open Dependabot pull requests (EBG-0184). Mac visit 1 (EBG-0162, EBG-0167) is slotted in whenever the Mac is available. Every WP goes through EIP, independent design review, Programme Sponsor approval, `submit-response`, CI and post-commit review.

---

# 6. Work Package Plan

| WP | Description | Status |
|----|-------------|--------|
| WP0A | Repository Synchronisation | Complete |
| WP0B | Engineering Session Initialisation | Complete |
| WP1 | Restore the second reviewer: `scripts/run_reviewer.py` moved to a Gemini 4 model; RBL-0042's two post-commit Lows | [[EIP-ESR0063-001_RESTORE_THE_SECOND_REVIEWER|EIP-ESR0063-001]]: design review (Copilot) Conditional Pass, two Mediums and four Lows addressed in v0.2. **Design approved** by the Programme Sponsor (8 December 2026; D-1 `gemini-4-carbon-high`). Built (v0.3). Implementation reviews: Copilot Pass, Antigravity **Pass on `gemini-4-carbon-high`** (the live check; the model confirmed from Antigravity's own record); their Lows fixed. Deviation 1: `run_reviewer.py` reported a false "quota exhausted" because the review quoted its marker - **EBG-0196** registered. **Approved** through the Sponsor Approval Service (2026-12-08T09:47:22Z on `fa7c9cd`), deviation 1 included, and **committed `6ef08c9`**; CI run 48034715788 green (the informational WebKit job fails the same five microphone tests as before); post-commit review **Pass** from Copilot and Antigravity (one Low, PST-0001's Next Required Activity, fixed in the WP2 records). **Complete** |
| WP2 | The PIN-reset notice (EBG-0195, High) | [[EIP-ESR0063-002_PIN_RESET_NOTICE|EIP-ESR0063-002]]: drafted while WP1 awaited post-commit review (D22). Design review: Copilot Conditional Pass (**High H1**: once the child sets a PIN of their own, the parent cannot sign in, so nothing behind the PIN reaches them) and Antigravity Conditional Pass; all findings adopted in v0.2 - the reset and set shown on the PIN prompt to anyone, a 30-day rule, ids not names. **Design approved** by the Programme Sponsor (8 December 2026; D-1 to D-4 as recommended). Built (v0.5): six deviations and clarifications, notably **EBG-0181 folded in**; 24 new tests, Windows and Linux 1634 passed, Playwright 207 passed, a live check on the real backend. Implementation review: Copilot Conditional Pass (M1: a set after a reset still named in a notice; M2: an erased name left in an unread notice - both fixed), re-check Pass. Antigravity out of quota (both Gemini 4 models; `run_reviewer.py` misreported it, EBG-0196): **Programme Sponsor decision** - commit on Copilot, Antigravity reviews the committed diff before the next release. **Approved** through the Sponsor Approval Service (2026-12-08T11:08:28Z on `6ef08c9`), deviations included, and **committed `b84bb63`**; CI run 48063545984 green; post-commit review Copilot **Pass**, Antigravity **Conditional Pass** (Medium M1: a PIN change hid a post-reset set; Lows L1, L2). **WP2b** follow-up fix built (Copilot implementation review Pass; Linux 1636 passed), approved (2026-12-08T15:58:17Z on `b84bb63`, recorded under the name WP2) and committed; Antigravity's post-commit review of WP2b: **Pass** (one Low, folded into WP6) |
| WP3 | Child and Guest moderation hardening (EBG-0185 part a), with EBG-0198 | [[EIP-ESR0063-003_MODERATION_HARDENING|EIP-ESR0063-003]]: design reviews Copilot and Antigravity Conditional Pass, addressed; **design approved** (8 December 2026; D-1 to D-5 as recommended). Built (v0.5): seven deviations and clarifications; H5 measured on the PC (11 December 2026) - forged-template attacks 0 of 20 (were up to 19), long dilution 3 of 20 at piece size **120** (chosen by the Programme Sponsor; 200 let 10), no new false blocks, short messages about 1.6 s. Both moderation sentence sets found; the original moved out of OneDrive (the OneDrive recycle bin emptied by the Programme Sponsor). Implementation reviews: Copilot and Antigravity Conditional Pass, all Mediums and Lows fixed or accepted, Copilot re-check Pass; Windows and Linux 1689 passed, Playwright 208. **Approved** through the Sponsor Approval Service (2026-12-11T15:24:06Z on `2d4ac93`), deviations included, and **committed `f12ef22`**; post-commit review Copilot **Pass**, Antigravity **Pass** (two Lows, folded into WP6) |
| WP4 | Host-compromise posture review (EBG-0190) | [[EIP-ESR0063-004_HOST_COMPROMISE_POSTURE_REVIEW|EIP-ESR0063-004]] and the report [[WR-ESR0063-001_HOST_COMPROMISE_POSTURE_REVIEW|WR-ESR0063-001]]: design reviews and re-reviews Conditional Pass from both reviewers, addressed; Copilot re-check Pass. **Decided by the Programme Sponsor** (20 December 2026). EBG-0190 Completed; EBG-0205 to EBG-0211 registered. Committed `6b49e4b`; post-commit reviews Copilot and Antigravity Conditional Pass, addressed in **WP4b** (parents' guide 1.7, the roadmap's vision row) |
| WP5 | Dependabot batch (EBG-0184), with EBG-0196 and EBG-0170 | [[EIP-ESR0063-005_DEPENDENCIES_AND_REVIEWER_FIXES|EIP-ESR0063-005]]: Copilot and Antigravity design reviews Conditional Pass, both addressed; **design approved** (D-1 to D-6 as recommended, 16 December 2026); built, with EBG-0199 and EBG-0201 folded in; EBG-0202 (High) found on the packaged app and registered. Implementation reviews: Copilot Conditional Pass (records only, fixed), Antigravity Pass; Windows and Linux 1714 passed, Playwright 210. Committed `5c299f7`; CI green; post-commit reviews Copilot Pass, Antigravity Pass |
| WP6 | Release 0.2.2 (added at the Programme Sponsor's direction, 11 December 2026: "do the v0.2.2 release") | [[EIP-ESR0063-006_RELEASE_0_2_2|EIP-ESR0063-006]]: version 0.2.2; the release action 3.0.4 pinned to its commit (#41, moved from WP5); the Children and privacy page 1.1; the page build recovered into the repository and proven byte for byte against the published page; two post-commit Lows. Copilot implementation review Pass (its Low fixed); Windows and Linux 1692 passed. **Approved** through the Sponsor Approval Service (2026-12-11T16:27:42Z on `f12ef22`) and committed (`66e6ccf`); Copilot post-commit Pass; CI green; **released** (run 48831362353, both installers); page 1.1 **published and verified**. **L4 done** (0.2.2 installed on the PC, PIN reset run from the install folder, 16 December 2026; EBG-0201 found). Antigravity post-commit **Pass** (16 December 2026) |
| WP7 | The Windows backend packaged as a folder (EBG-0202, High), with EBG-0204 | [[EIP-ESR0063-007_WINDOWS_FOLDER_BACKEND|EIP-ESR0063-007]]: design drafted from a measured prototype at the Programme Sponsor's request (16 December 2026); design reviews Copilot and Antigravity Conditional Pass, addressed in v0.2; **design approved by the Programme Sponsor 18 December 2026, D-1 to D-6 as recommended**; built (build finding B1: Windows lets a running program's folder be renamed, so the clean-up also checks running programs). Implementation reviews Copilot and Antigravity Conditional Pass, addressed; Windows and Linux test runs pass. Windows Sandbox does not start on the PC, so the installer was tested on a clean GitHub machine from a temporary, never-merged branch (`wp7-installer-test`, `ea3328b`, run 50314940213), approved by the Programme Sponsor as a one-off exception to the approval gate: every check passed, macOS included. **Committed `0b022ec`** (18 December 2026); both post-commit reviews Pass. CI failed on one macOS Python test, which does not affect the app; fixed with the reviews' Low findings in **WP7b** (`c1a10c2`, 19 December 2026): CI green, Copilot post-commit review Pass (EIP-ESR0063-007 Section 9E) |
| WP8 | Release 0.2.3 (EIP-ESR0063-007 D-5) | [[EIP-ESR0063-008_RELEASE_0_2_3|EIP-ESR0063-008]]: version 0.2.3, the release action 3.0.6 (#59), the Children and privacy page 1.2, the guides. Approved and committed (`666b736`, 19 December 2026); CI green; **released** (run 50614217381, both installers, checksums matched, 20 December 2026); Copilot post-commit review Pass. Page 1.2 **published and verified**; 0.2.3 installed on the PC: idle close, upgrade and voice right; closing during a reply leaves the AI models loaded (EBG-0213) |
| WP9 | The guides on a child's own computer account (found by WP4's re-review) | [[EIP-ESR0063-009_GUIDE_CORRECTIONS|EIP-ESR0063-009]]: the published guides advised a separate account without saying that JARVIS starts afresh there with no PIN. Approved and committed (`f848c15`, 20 December 2026); Copilot post-commit review Pass |
| WP10 | Notice a changed safety checker; close two outside settings (EBG-0205, EBG-0206, High) | [[EIP-ESR0063-010_CHECKER_INTEGRITY|EIP-ESR0063-010]]: design reviews Copilot and Antigravity Conditional Pass, Copilot re-check Conditional Pass, all addressed (v0.4); the `/api/tags` fingerprint proved unstable between Ollama versions, so the check uses the model's own identity. **Design approved by the Programme Sponsor (21 December 2026; D-1 to D-5 as recommended).** Built (v0.5): the description's licence and line-ending rules found in the build; the limit measured (15 ms typical, 47 ms slowest, under load); checked by hand with a second Ollama and a changed copy of the checker. Python 1,623 passed, Chromium 216. Copilot implementation review Conditional Pass, addressed. v0.6 (22 December 2026): the Programme Sponsor extended C8 so the knowledge graph is refused in the installed app too; the Ollama 0.9.0 test data added and the Linux check passed (1,902 passed after the review fixes). Antigravity implementation review Conditional Pass (no High), addressed: settings over several lines named as a changed checker, the screens follow the checker's own address, the data-location notice shown in first setup and in Settings. **Implementation approved by the Programme Sponsor (22 December 2026)** ; committed `ec2d183`. Post-commit reviews: Copilot Pass; Antigravity out of weekly quota, replaced by GitHub Copilot with `gpt-5.3-codex`, Conditional Pass; addressed in WP10b |
| WP10b | WP10 post-commit fixes | [[EIP-ESR0063-010_CHECKER_INTEGRITY|EIP-ESR0063-010]] 0.7, its post-commit reviews: Rust formatting (CI), the records the reviewers named, a risk recorded, EBG-0214 registered for WebKit's existing test failures. Found: GitHub Copilot reviews ran on Claude Sonnet 5.5, not independent of the implementer; WP11 proposed |
| WP11 | A non-Claude model for GitHub Copilot reviews (found at WP10's post-commit reviews) | [[EIP-ESR0063-011_NON_CLAUDE_COPILOT_REVIEWER|EIP-ESR0063-011]]: drafted while WP10b awaits CI (D22); D-1 `gpt-5.3-codex`, D-2 work goes on when Antigravity is out of quota, D-3 past reviews recorded, not re-run. Design review (GitHub Copilot, `gpt-5.3-codex`) Conditional Pass, addressed; **design approved by the Programme Sponsor (22 December 2026; D-1 to D-3 as recommended)**. Built; implementation review (GitHub Copilot, now on `gpt-5.3-codex` through the changed script, the live check) Conditional Pass, addressed. **Owed:** Antigravity's review of WP11, and its post-commit review of WP10 (`ec2d183`), by 29 December 2026 or this session's close (D-2) |
| Mac visit 1 | EBG-0162, EBG-0167 checks and measurements (EIP-ESR0062-004); the safety checker's identity on the Mac (EIP-ESR0063-010 D-4, before the release that brings WP10) | When the Mac is available |
| Session-wide | Independent repository verification, then the Programme Sponsor's baseline determination | Not started |

---

# 7. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.17 | 22 December 2026 | Claude Engineering Implementer | WP10b committed (`4ebcdba`); WP11 drafted. |
| 0.16 | 22 December 2026 | Claude Engineering Implementer | WP10 committed (`ec2d183`); WP10b; GitHub Copilot's review model found to be Claude. |
| 0.15 | 21 December 2026 | Claude Engineering Implementer | WP4b committed (`d5fe9f5`); WP10 designed, approved and built. |
| 0.14 | 21 December 2026 | Claude Engineering Implementer | WP4 committed (`6b49e4b`); its post-commit reviews addressed in WP4b; 0.2.3's checks done; the camera design (EBG-0176) drafted with the Programme Sponsor's decisions. |
| 0.13 | 20 December 2026 | Claude Engineering Implementer | WP9 committed (`f848c15`); page 1.2 published; WP4 decided, its builds registered; EBG-0212 and EBG-0213 found on the installed 0.2.3. |
| 0.12 | 20 December 2026 | Claude Engineering Implementer | 0.2.3 released; WP4 reworked and re-reviewed; WP9 (guide corrections) drafted. |
| 0.11 | 19 December 2026 | Claude Engineering Implementer | WP7b committed (`c1a10c2`), CI green; WP8 (release 0.2.3) built. |
| 0.10 | 19 December 2026 | Claude Engineering Implementer | WP7 committed (`0b022ec`); post-commit reviews Pass; follow-up WP7b for a macOS test failure. |
| 0.9 | 18 December 2026 | Claude Engineering Implementer | WP7 design approved, built, reviewed and its installer tested. |
| 0.8 | 16 December 2026 | Claude Engineering Implementer | WP5 committed (`5c299f7`), CI green, both post-commit reviews Pass; WP7 design drafted; EBG-0204 registered. |
| 0.7 | 16 December 2026 | Claude Engineering Implementer | WP6: 0.2.2 released, page 1.1 published, L4 done; WP5 designed, approved and built; EBG-0201 and EBG-0202 registered. |
| 0.6 | 11 December 2026 | Claude Engineering Implementer | WP3 committed (f12ef22) with both post-commit reviews Pass; WP2b's Antigravity post-commit Pass; WP6 (release 0.2.2) added and built. |
| 0.5 | 11 December 2026 | Claude Engineering Implementer | WP3 built and measured (piece size 120 decided); both sentence sets found and kept together privately. |
| 0.4 | 8 December 2026 | Claude Engineering Implementer | WP2 committed b84bb63, CI green, post-commit reviews; WP2b built. WP3-WP5 drafted and design-reviewed. Decisions: Claude for a Child allowed (off by default); one household per account. Household security actions on the PC. EBG-0197 to EBG-0199 registered from testing the installed app. |
| 0.3 | 8 December 2026 | Claude Engineering Implementer | WP1 complete (6ef08c9, CI green, post-commit Pass from both). WP2 designed, reviewed (Copilot High H1 adopted), approved and built. |
| 0.2 | 8 December 2026 | Claude Engineering Implementer | WP1 design approved (gemini-4-carbon-high), built; implementation reviews Pass from Copilot and Antigravity (restored); EBG-0196 registered. |
| 0.1 | 8 December 2026 | Claude Engineering Implementer | ESR-0063 opened after ESR-0062 closed (RBL-0042). WP0A/WP0B complete: pytest 1610 passed/6 skipped, validator 0 errors; Copilot available, Antigravity not (model withdrawn). Programme Sponsor approved the objective and WP order (before-go-live safety). |
