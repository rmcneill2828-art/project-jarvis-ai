# ESR-0063 - Engineering Session Report

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | ESR-0063 |
| Title | Engineering Session Report |
| Version | 0.3 |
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
| WP2 | The PIN-reset notice (EBG-0195, High) | [[EIP-ESR0063-002_PIN_RESET_NOTICE|EIP-ESR0063-002]]: drafted while WP1 awaited post-commit review (D22). Design review: Copilot Conditional Pass (**High H1**: once the child sets a PIN of their own, the parent cannot sign in, so nothing behind the PIN reaches them) and Antigravity Conditional Pass; all findings adopted in v0.2 - the reset and set shown on the PIN prompt to anyone, a 30-day rule, ids not names. **Design approved** by the Programme Sponsor (8 December 2026; D-1 to D-4 as recommended). Built (v0.5): six deviations and clarifications, notably **EBG-0181 folded in**; 24 new tests, Windows and Linux 1634 passed, Playwright 207 passed, a live check on the real backend. Implementation review: Copilot Conditional Pass (M1: a set after a reset still named in a notice; M2: an erased name left in an unread notice - both fixed), re-check Pass. Antigravity out of quota (both Gemini 4 models; `run_reviewer.py` misreported it, EBG-0196): **Programme Sponsor decision** - commit on Copilot, Antigravity reviews the committed diff before the next release. **Approved** through the Sponsor Approval Service (2026-12-08T11:08:28Z on `6ef08c9`), deviations included, and committed |
| WP3 | Child and Guest moderation hardening (EBG-0185, High) | Not started |
| WP4 | Host-compromise posture review (EBG-0190) | Not started |
| WP5 | Dependabot batch (EBG-0184) | Not started |
| Mac visit 1 | EBG-0162, EBG-0167 checks and measurements (EIP-ESR0062-004) | When the Mac is available |
| Session-wide | Independent repository verification, then the Programme Sponsor's baseline determination | Not started |

---

# 7. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.3 | 8 December 2026 | Claude Engineering Implementer | WP1 complete (6ef08c9, CI green, post-commit Pass from both). WP2 designed, reviewed (Copilot High H1 adopted), approved and built. |
| 0.2 | 8 December 2026 | Claude Engineering Implementer | WP1 design approved (gemini-4-carbon-high), built; implementation reviews Pass from Copilot and Antigravity (restored); EBG-0196 registered. |
| 0.1 | 8 December 2026 | Claude Engineering Implementer | ESR-0063 opened after ESR-0062 closed (RBL-0042). WP0A/WP0B complete: pytest 1610 passed/6 skipped, validator 0 errors; Copilot available, Antigravity not (model withdrawn). Programme Sponsor approved the objective and WP order (before-go-live safety). |
