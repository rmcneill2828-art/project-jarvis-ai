# EIP-ESR0063-009 - Guide Corrections: a Child's Own Computer Account

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-009 |
| Title | Engineering Implementation Package: WP9 Guide Corrections |
| Version | 0.5 |
| Status | Approved; committed at 0.4 (`f848c15`, 20 December 2026); post-commit review Pass |
| Session | ESR-0063 |
| Work Package | WP9 (from the re-review of WP4, Antigravity M3) |
| Risk class | Standard (documentation; no code) |

---

# 2. Purpose

The published guides tell parents that a computer account of the child's own prevents a PIN reset. That is right for the parent's JARVIS. They do not say that JARVIS in the child's account is a new household with no PIN, whose first user may become its Administrator. A parent following the advice could leave a child with fewer controls than before. The guides also say to remove JARVIS by deleting the whole `.jarvis` folder, which another program may share.

The software is unchanged. The public "Children and privacy" page gives neither piece of advice, so it stays at 1.2.

---

# 3. Repository Context Investigated

- `jarvis/interfaces/stdio_rpc.py`: the data folders are under `Path.home()`, so each computer account has its own.
- `jarvis/identity/service.py`: with no PIN set, nothing is asked; a new household makes its first Administrator in the app.
- `docs/user/DATA_MAP.md`, Sections 1 to 3: the installed app's folders are `identity`, `memory`, `logs` and `models`.
- All four files in `docs/user/` searched for advice on computer accounts and on removing JARVIS.

---

# 4. Scope (exact text, as applied)

| Guide | Change |
|---|---|
| Parents' guide 1.5, Section 1 | Step 4 is now only about locking the computer. New text: if the child has their own account, the parent sets JARVIS up there first (Administrator, PIN, Child profile, no Claude key); what happens if the child opens it first, and how to put it right; the limit |
| Parents' guide, Section 7 | Preventing a PIN reset: lock the computer first; the child's own account second, pointing to the warning |
| User guide 1.6, Section 4 | Each computer account has its own JARVIS, starting with no PIN and no safety checks; a separate account protects your JARVIS only |
| User guide, removing JARVIS; data map 1.4, its last section | Delete JARVIS's own four folders, then `.jarvis` if it is empty |

**For the Programme Sponsor to confirm:** "set JARVIS up there yourself, before they open it" is advice to households. It follows the decision of 8 December 2026 (one household per computer account, the child's set up by the parent) and WP4's recommendation D-2.

# 4A. Commit Contents

- `docs/user/PARENTS_GUIDE.md`, `docs/user/USER_GUIDE.md`, `docs/user/DATA_MAP.md`
- `aiems/governance/reviews/EIP-ESR0063-009_GUIDE_CORRECTIONS.md` (new)
- `aiems/governance/reviews/EIP-ESR0063-008_RELEASE_0_2_3.md` (WP8's outcome)
- `aiems/governance/sessions/ESR-0063_ENGINEERING_SESSION_REPORT.md`
- `aiems/governance/status/PST-0001_PROGRAMME_STATUS.md`
- `aiems/governance/registers/EBR-0001_ENGINEERING_BACKLOG_REGISTER.md`
- `aiems/governance/registers/REG-0001_CONTROLLED_ARTEFACT_REGISTER.md`

---

# 5. Evidence Pack

Not required: documentation only.

---

# 6. Explicitly Out of Scope

- Making JARVIS work properly in a child's own account (WP4, B3).
- WP4's plan and report, which are a commit of their own.

---

# 7. Validation Requirements

The documentation tests and `validate_repository.py`; one independent review; CI after the push.

---

# 8. Questions for the Engineering Reviewer

1. Is each new sentence true of 0.2.3, on Windows and on a Mac?
2. Is the advice clear to a parent who is not technical, and is it the right advice until B3 exists?

---

# 9. Review Record

**Copilot (20 December 2026): Conditional Pass** (two Medium, five Low). The statements were confirmed against the code.

| Finding | Disposition |
|---|---|
| M1: the consequence is not said plainly; no way back for a household that already did this | **Fixed** |
| M2: the user guide still reads as the old advice | **Fixed** |
| L3: Windows installs for one account, a Mac for all | **Fixed**, both stated |
| L4: say that the Child profile should be the one in use | **Fixed** |
| L5: each account has its own data to remove | **Fixed** |
| L6: a repeated phrase in EBR-0001 | **Fixed** |
| L7: the session report's WP4 row is in this commit | **Kept:** it records progress and names the documents without claiming they are committed |

**Changed by the Engineering Implementer after that review:** versions 0.1 and 0.2 advised parents not to set JARVIS up in a child's account, and to share the parent's account instead. That was the weaker advice. In a shared account the child can run the same reset, and the parent's files and keys are in reach as well. Set up first by the parent, JARVIS in the child's own account has the same PIN and Child profile and keeps the parent's things apart. What is lost: the parent no longer sees that JARVIS in everyday use, so must remember to look. The main danger is the child opening it first.

**Copilot re-check of v0.3 (20 December 2026): Conditional Pass** (two Medium, four Low). The new advice was found sound.

| Finding | Disposition |
|---|---|
| M1: deleting the data leaves no trace, so "shows you a reset" claimed too much | **Fixed:** said plainly, with the signs to look for |
| M2: on Windows the steps left out installing JARVIS and Ollama and downloading the checker in the child's account | **Fixed** |
| L1: name direct use of the local AI in the limit | **Fixed** |
| L2: "as strong as in a shared account" is true of the PIN and the Child profile only | **Fixed** here and in WP4's report |
| L3: leave the Child profile signed in | **Fixed** |
| L4: the removal text is right but awkward | Kept |

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.5 | 20 December 2026 | Claude Engineering Implementer | Approved (2026-12-20T13:38:16Z on `666b736`) and committed. Copilot post-commit review Pass; its Lows taken in WP4. |
| 0.4 | 20 December 2026 | Claude Engineering Implementer | Copilot re-check addressed. |
| 0.3 | 20 December 2026 | Claude Engineering Implementer | The advice changed: the parent sets JARVIS up in the child's account first. |
| 0.2 | 20 December 2026 | Claude Engineering Implementer | Copilot review addressed. |
| 0.1 | 20 December 2026 | Claude Engineering Implementer | Drafted and applied. |
