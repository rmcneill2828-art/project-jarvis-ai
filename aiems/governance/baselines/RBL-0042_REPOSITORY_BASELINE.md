# RBL-0042 - Repository Baseline

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | RBL-0042 |
| Title | ESR-0062 Repository Baseline (Go-Live Session B: Repository Hygiene, Household Safety Follow-ups, Voice Provisioning, Guides and the Children and Privacy Page; v0.2.1) |
| Version | 1.1 |
| Status | Accepted |
| Owner | Programme Sponsor & Chief Engineering Advisor |
| Engineering Session | [[ESR-0062_ENGINEERING_SESSION_REPORT|ESR-0062]] |
| Previous Baseline | [[RBL-0041_REPOSITORY_BASELINE|RBL-0041]] |
| Product Baseline | [[PCB-0001_PRODUCT_CAPABILITY_BASELINE|PCB-0001]] |
| Classification | Internal |
| Date | 8 December 2026 |
| HEAD at baseline creation | `136b848` |

---

# 2. Purpose

RBL-0042 records the repository baseline accepted by the Programme Sponsor at the close of ESR-0062, superseding [[RBL-0041_REPOSITORY_BASELINE|RBL-0041]].

ESR-0062 was **Session B of the go-live plan** ([[WR-ESR0061-001_GO_LIVE_READINESS_REVIEW_AND_WORK_PACKAGE_PLAN|WR-ESR0061-001]]). It settled the repository's open pull requests, closed the household-safety follow-ups ESR-0061 carried, made the voice work in the installed app on Windows and macOS, and published the guides and the public "Children and privacy" page, released as `v0.2.1`. Mac visit 1 (WP4) was prepared - the first macOS installer released as `v0.2.0` and the PC baseline measured - but the visit itself was not done; the Programme Sponsor closed the session with it carried forward (8 December 2026).

---

# 3. Repository State

| Item | Baseline State |
|------|----------------|
| Branch | main |
| Previous Baseline | [[RBL-0041_REPOSITORY_BASELINE|RBL-0041]] |
| Product version | `0.2.1` (released 21 November 2026, Windows and macOS installers with checksums) |
| Product Baseline | [[PCB-0001_PRODUCT_CAPABILITY_BASELINE|PCB-0001]] v3.1 - the capabilities ESR-0061 WP3 to WP6 and ESR-0062 added are **not yet re-audited into it** (handover item 3). |
| Programme Status Reference | [[PST-0001_PROGRAMME_STATUS|PST-0001]] |
| Controlled Artefact Register Reference | [[REG-0001_CONTROLLED_ARTEFACT_REGISTER|REG-0001]] |
| Repository Readiness | Accepted; ESR-0062 closes following this baseline's acceptance |

---

# 4. Baseline Recommendation Rationale

**WP1 - Repository hygiene** ([[EIP-ESR0062-001_REPOSITORY_HYGIENE_DEPENDENCIES_AND_CI|EIP-ESR0062-001]]): CI on Node 24 (CVE-2026-111497); 21 pull requests settled, every dependency update applied locally through the approval gate; the release workflow's action pin corrected from a tag object to a commit.

**WP2 - Household safety follow-ups** ([[EIP-ESR0062-002_HOUSEHOLD_SAFETY_FOLLOW_UPS|EIP-ESR0062-002]]): household notes hidden from a Child (EBG-0171, option A); a 15-minute idle lock for Adult and Administrator sessions; backend validation of export and backup paths, endpoint schemes and speech text (EBG-0172); the reviewer command-form rule (EBG-0178).

**WP3 - Voice provisioning** ([[EIP-ESR0062-003_VOICE_PROVISIONING|EIP-ESR0062-003]]): the Kokoro voice and Whisper `base.en` downloaded, size- and SHA-256-checked, in the installed app on Windows and macOS; a voice that fails to load now costs only the voice (EBG-0179); the packaged sidecar speaks and hears for real (EBG-0167 delivered, open until the real-Mac check).

**WP4 - Mac visit 1, preparation** ([[EIP-ESR0062-004_MAC_VISIT_1|EIP-ESR0062-004]]): release `v0.2.0`, the first macOS `.dmg`, with the real voice round trip passing on Windows and Apple Silicon; the PC classifier baseline. The visit is carried.

**WP5 - Guides and the Children and privacy page** ([[EIP-ESR0062-005_GUIDES_AND_CHILDREN_AND_PRIVACY_PAGE|EIP-ESR0062-005]]): a data map built from the code and kept honest by a test; the user guide and parents' guide; the public page, published and linked from the consent screen; erased data overwritten in the database files; PIN reset and add-Administrator on the installed backend (EBG-0168). Released as `v0.2.1`.

**Outside the plan, each gated**: libc 0.2.191 (EBG-0184 for the rest of the Dependabot pull requests); AISR-0001, local AI accuracy and security research, with its backlog EBG-0185 to EBG-0194 and EBG-0190 (host-compromise posture review) placed before the camera items.

**WP6 - Session-wide verification**: Copilot Conditional Pass, no High; five Mediums dispositioned (records fixed; the AISR-0001 publication accepted by the Programme Sponsor; the guides corrected and EBG-0195 registered for the PIN-reset notice). Implementation review of the closure records: Copilot Conditional Pass, all fixed.

**The Programme Sponsor's determination** (WP7): **establish a new baseline** (Sponsor Approval Service, `ESR-0062`/`WP7`, "establish", 2026-12-08T09:08:00Z on `136b848`).

---

# 5. Engineering Deliverables

| Deliverable | Outcome |
|-------------|---------|
| `.github/workflows/` | Node 24; the release action pinned to a commit; macOS and Windows release jobs with a real voice self-check |
| `jarvis/identity/`, `jarvis/interfaces/` | Household notes hidden from a Child; the idle lock; backend path, scheme and speech-text validation |
| Voice provisioning (`jarvis/` voice modules, `src/`, `src-tauri/`) | Pinned, hash-checked model downloads; background loading; a failed voice load contained |
| `docs/user/` | `DATA_MAP.md`, `USER_GUIDE.md` and `PARENTS_GUIDE.md` (1.1, the PIN-reset wording corrected at closure), `CHILDREN_AND_PRIVACY.md` (published) |
| `jarvis/tests/test_data_map.py` | Keeps the data map honest against the code |
| `research/AISR-0001_LOCAL_AI_ACCURACY_AND_SECURITY_RESEARCH/` | Research, not a controlled artefact; publication accepted by the Programme Sponsor |
| [[EBR-0001_ENGINEERING_BACKLOG_REGISTER|EBR-0001]] | EBG-0168, 0171, 0172, 0178, 0179 Completed; EBG-0180 to EBG-0195 registered |

---

# 6. Product Baseline

[[PCB-0001_PRODUCT_CAPABILITY_BASELINE|PCB-0001]] v3.1 was content re-audited at ESR-0061 WP1b. The capabilities added since (ESR-0061 WP3 to WP6, and ESR-0062's household-safety follow-ups, voice provisioning and the guides) are recorded in their EIPs and session reports but **not yet re-audited into PCB-0001 and the Capability Readiness Matrix**; that re-audit is owed (handover item 3).

---

# 7. Architecture Outcomes

- A Child's conversation carries no household notes; an Adult or Administrator left idle is signed out.
- The backend, not only the screen, rejects unsafe export and backup paths, endpoint schemes and speech text.
- Voice models reach the speech engines only after a size and SHA-256 match; a voice failure never stops the backend.
- What JARVIS keeps, where and for how long is published, and a test ties the published data map to the code.

---

# 8. Scope Boundaries

- no `LOCAL_AGENT_ACTION` change: device control stays denied;
- Claude for a Child is built and the page it waited on is published, but it **stays off until the Programme Sponsor decides** (EIP-ESR0062-005 D-4);
- the installed app cannot save a new note (EBG-0180);
- the PIN-reset notice can be seen and cleared by whoever signs in next (EBG-0195, before go-live);
- no code signing (EBG-0146, Deferred);
- the real-Mac checks and measurements not yet run.

---

# 9. Verification

- 11 session commits (`8a40497..136b848`), every one gated through the real Sponsor Approval Service via `submit-response` against an approval recorded on its parent (confirmed by the session-wide review); none ungated.
- CI on `main` green on `136b848` (run 46321052281); the informational WebKit job fails five microphone tests, unchanged.
- At closure: pytest 1610 passed, 6 skipped (Windows); ruff clean; validator 0 errors, 313 warnings.
- Engineering Reviewer coverage: GitHub Copilot CLI and Antigravity at every WP's implementation and post-commit review; every WP's design review by Copilot alone; a session-wide Copilot review. Antigravity could not run at closure (its Gemini 3.x model withdrawn), so the closure records were reviewed by Copilot only (ESR-0062 Section 6A).

---

# 10. Handover

Future work against this baseline should include:

1. This document, [[ESR-0062_ENGINEERING_SESSION_REPORT|ESR-0062]] Sections 6A (carried items) and 6B, and [[RBL-0041_REPOSITORY_BASELINE|RBL-0041]] for prior context.
2. **Mac visit 1** (EBG-0162, EBG-0167): checks C1 to C16, measurements M1 to M5 and the clean-up of the Child's Mac, per EIP-ESR0062-004.
3. **PCB-0001 and Capability Readiness Matrix re-audit** for ESR-0061 WP3 to WP6 and ESR-0062 (EBG-0134 cadence).
4. **Before go-live**: EBG-0195 (the PIN-reset notice), EBG-0185 (moderation hardening against the published bypass), EBG-0190 (host-compromise posture review, before the camera items), go-live WP9 clean-machine first run, the Claude Console spend-limit check, the L4 check (install `0.2.1` on the PC and run the Windows PIN reset from the real install folder), and the page's upkeep (its build script not in the repository, no automatic check against `docs/user/CHILDREN_AND_PRIVACY.md`, Anthropic's retention wording to re-read, Issues to watch). The original moderation sentence set is held privately by the Programme Sponsor; the replacement is lost.
5. **Decisions for the Programme Sponsor**: Claude for a Child (WP5 D-4); marking `v0.2.0` superseded.
6. ~~`scripts/run_reviewer.py`: move Antigravity to a Gemini 4 model so the second reviewer runs again.~~ Done at ESR-0063 WP1 (`gemini-4-carbon-high`).
7. Candidates: EBG-0184 (ten Dependabot pull requests), EBG-0180 (the installed app cannot save a note), EBG-0181 to EBG-0183, EBG-0186 to EBG-0194, EBG-0173, EBG-0176 and EBG-0177 (after EBG-0190).

---

# 11. Related Artefacts

| Artefact | Relationship |
|----------|--------------|
| [[RBL-0041_REPOSITORY_BASELINE|RBL-0041]] | Previous accepted repository baseline, superseded by this baseline's acceptance. |
| [[ESR-0062_ENGINEERING_SESSION_REPORT|ESR-0062]] | Session this baseline is drawn from. |
| [[WR-ESR0061-001_GO_LIVE_READINESS_REVIEW_AND_WORK_PACKAGE_PLAN|WR-ESR0061-001]] | The go-live plan; this session is its Session B. |
| [[EBR-0001_ENGINEERING_BACKLOG_REGISTER|EBR-0001]] | The session's closures and registrations. |
| [[PCB-0001_PRODUCT_CAPABILITY_BASELINE|PCB-0001]] | Product capability baseline; re-audit owed. |
| [[PST-0001_PROGRAMME_STATUS|PST-0001]] | Programme status, updated for this baseline's acceptance. |
| [[REG-0001_CONTROLLED_ARTEFACT_REGISTER|REG-0001]] | Register updated to include this baseline. |

---

# 12. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.1 | 8 December 2026 | Claude Engineering Implementer | Wording correction only, at ESR-0063 WP1 (EIP-ESR0063-001 C3), from the two Lows of the `ESR-0062`/`WP7` post-commit review: Section 9's reviewer coverage stated as ESR-0062 records it; handover items 4 and 7 completed from ESR-0062 Section 6A; item 6 marked done. The baseline's content and its acceptance are unchanged. |
| 1.0 | 8 December 2026 | Programme Sponsor | Accepted as the current repository baseline, superseding RBL-0041, on the Programme Sponsor's determination ("establish", Sponsor Approval Service, 2026-12-08T09:08:00Z): go-live Session B delivered WP1, WP2, WP3 and WP5 and prepared WP4, every commit gated and independently reviewed; Mac visit 1 carried. |
