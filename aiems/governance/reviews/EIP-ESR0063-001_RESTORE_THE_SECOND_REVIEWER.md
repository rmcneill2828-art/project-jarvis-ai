# EIP-ESR0063-001 - Restore the Second Reviewer

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-001 |
| Title | Engineering Implementation Package: WP1 Restore the Second Reviewer |
| Version | 0.4 |
| Status | Design approved (D-1 `gemini-4-carbon-high`); built; implementation reviews Pass (Copilot; Antigravity live on `gemini-4-carbon-high`); approved through the Sponsor Approval Service (2026-12-08T09:47:22Z on `fa7c9cd`), deviation 1 included |
| Session | ESR-0063 |
| Work Package | WP1 |
| Risk class | Low (review tooling; one constant and its comment; records). No product code. Design review by Copilot alone, because the second reviewer is what this WP restores; the built result is reviewed by both, the restored reviewer included, which is the live proof that it works. |

---

# 2. Purpose

Antigravity, the D19 second independent reviewer, has been unable to run since at least 8 December 2026: `scripts/run_reviewer.py` passes `--model gemini-3.8-flash-high`, and Antigravity now rejects that name ("not recognized as a known model"). Every Antigravity review exits without a verdict (exit 5). ESR-0062's closure records were therefore reviewed by Copilot alone ([[ESR-0062_ENGINEERING_SESSION_REPORT|ESR-0062]] Section 6A). The rest of ESR-0063 is safety work (EBG-0195, EBG-0185, EBG-0190) where the standing rule is both reviewers, one after the other.

This WP also takes the two Lows from ESR-0062's post-commit review of `fa7c9cd`, both in [[RBL-0042_REPOSITORY_BASELINE|RBL-0042]].

---

# 3. Repository Context Investigated

| Item | Finding |
|------|---------|
| The pinned model | `scripts/run_reviewer.py` line 52: `ANTIGRAVITY_MODEL = "gemini-3.8-flash-high"`, used once (line 131) in the Antigravity command. No other file names it. |
| What Antigravity offers (`agy models`, 8 December 2026) | `gemini-4-carbon-{low,medium,high}`, `gemini-4-neon-{low,medium,high,xhigh}`, `gemini-4-hydrogen-{low,medium,high,xhigh}`, three `gemini-pro-orchestrator` variants, and Claude Opus 5.5 and Sonnet 5.5 models (never to be used: the reviewer must not be a Claude model). |
| What the tiers are | Google's Antigravity announcement of Gemini 4 Neon places Neon between **Carbon, "for your deepest long-horizon projects"**, and **Hydrogen, "for rapid everyday execution"**, and says Neon at its default High level costs 32% less per task than Carbon. No independent comparison was found. |
| The guard test | `scripts/tests/test_run_reviewer.py::test_build_command_for_antigravity_uses_a_gemini_model_never_claude` asserts the model starts with `gemini-` and contains no `claude`. It passes for any Gemini 4 name. |
| Quota | The Programme Sponsor's Google AI Pro plan carries Antigravity. Per-model limits are not published; a deeper model may use more of it per review. |
| RBL-0042 (post-commit review Lows) | Section 9 says both reviewers ran at every WP's design, implementation and post-commit review, but ESR-0062 records most design reviews as Copilot only. Handover items 4 and 7 omit some Section 6A items (the L4 Windows PIN-reset check, page upkeep and the Anthropic retention re-read, the sentence-set custody, EBG-0180); item 1 already points to Section 6A, so nothing is lost. |

---

# 4. Scope

## 4.1 Changes

| # | Change |
|---|--------|
| C1 | `scripts/run_reviewer.py`: `ANTIGRAVITY_MODEL` set to the model chosen at D-1. The module docstring and the comment above the constant, which still cite Gemini 3.1 Pro and 3.8 Flash, rewritten: Gemini 3.x withdrawn by December 2026, the tier chosen and why, and the fallback (review L1). |
| C1b | `scripts/tests/test_run_reviewer.py`: the guard test strengthened from "starts with `gemini-` and contains no `claude`" to also reject `opus`, `sonnet` and `orchestrator` (an orchestrator's routing to other models is not known) (review M2, optional, taken). |
| C2 | A live check before commit: `run_reviewer.py --check-settings`, then one real headless Antigravity review through the bridge (the WP1 implementation review itself) that records a verdict, with exit code 0, **and evidence of the model actually used** - Antigravity's own output or conversation record for that run naming the chosen model - recorded in Section 11 (review M2). Because Copilot also reviews the built change, the pair is never Claude-only. **If the run fails** (model refused, quota exit 3, or over the 40-minute print timeout): switch to the D-1 fallback by the same one-line change and re-run; if that also fails, stop and put it to the Programme Sponsor rather than commit an untested reviewer (review L3). |
| C3 | [[RBL-0042_REPOSITORY_BASELINE|RBL-0042]] 1.1: Section 9's reviewer sentence corrected to what ESR-0062 records - every WP design review was by Copilot alone, implementation and post-commit reviews by both (corrected at build, Antigravity implementation review L1: v0.2 said WP4's P1 design review had both); handover items 4 and 7 completed from ESR-0062 Section 6A; **handover item 6 (move Antigravity to a Gemini 4 model) marked done by this WP** (review M1). Its version history states that 1.1 is a wording correction, that the baseline's content and acceptance are unchanged, and names the review that found it (`ESR-0062`/`WP7` post-commit review). |
| C4 | Session-open records (rule A3): this EIP, [[ESR-0063_ENGINEERING_SESSION_REPORT|ESR-0063]], PST-0001 (ESR-0063 open), REG-0001 rows. |

## 4.2 Programme Sponsor decisions

| ID | Decision | Recommendation |
|----|----------|----------------|
| D-1 | Which Gemini 4 model reviews | **`gemini-4-carbon-high`**: the deepest tier at its highest offered level (by Google's own description; no independent comparison was found), because a second reviewer is there to catch what the first missed, and the reviews ahead are safety reviews. **Fallback** `gemini-4-neon-high` (32% cheaper per task, by Google's own figure) by the same one-line change, **triggered by** a quota failure (exit 3) or a review running past the 40-minute print timeout, twice in a session. Hydrogen is not recommended: it is the fast everyday tier. The orchestrator models stay excluded. |

---

# 4A. Commit Contents

| Path | Change |
|------|--------|
| `scripts/run_reviewer.py` | C1 |
| `scripts/tests/test_run_reviewer.py` | C1b |
| `aiems/governance/baselines/RBL-0042_REPOSITORY_BASELINE.md` | C3 |
| `aiems/governance/reviews/EIP-ESR0063-001_RESTORE_THE_SECOND_REVIEWER.md` | New |
| `aiems/governance/sessions/ESR-0063_ENGINEERING_SESSION_REPORT.md` | New |
| `aiems/governance/status/PST-0001_PROGRAMME_STATUS.md` | ESR-0063 open |
| `aiems/governance/registers/REG-0001_CONTROLLED_ARTEFACT_REGISTER.md` | ESR-0063, EIP-ESR0063-001, RBL-0042 1.1, PST-0001, EBR-0001 |
| `aiems/governance/registers/EBR-0001_ENGINEERING_BACKLOG_REGISTER.md` | EBG-0196 registered (deviation 1, Section 11) |

---

# 5. Evidence Pack

No new dependency, operating-system feature or CI change. Antigravity's terms are unchanged from those recorded when it was adopted (public repository content only; never household personal data in a prompt).

---

# 6. Explicitly Out of Scope

- Any change to Copilot's command or the reviewer allow-lists.
- EBG-0170 (the `run_reviewer.py` same-second output collision): reviewers keep running one after the other.
- Re-running ESR-0062's closure reviews with Antigravity: ESR-0062 is closed with that gap recorded.

---

# 7. Validation Requirements

- `pytest scripts/tests/test_run_reviewer.py` passes; full pytest, ruff and the validator clean.
- C2: Antigravity records a verdict through the bridge with the new model.

---

# 8. Questions for the Engineering Reviewer

1. Is D-1's recommendation sound, and is the fallback right?
2. Is C3 a proper correction to an accepted baseline (wording only, version 1.1), or should it wait for the next baseline?
3. Anything missing from the commit contents?

---

# 9. Review Record

**Design review - Copilot (bridge `ESR-0063`/`WP1`, 8 December 2026): Conditional Pass**, no High. D-1 sound, the fallback right, Hydrogen and the orchestrators rightly excluded; C3 acceptable as a wording correction at 1.1. Nothing in the change can make a Claude model the reviewer (one constant; a bad name makes Antigravity exit, not fall back).

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | RBL-0042 handover item 6 becomes false once WP1 commits; Section 9 already records Antigravity's absence at closure, so only the every-WP design claim needs fixing (WP4 P1 did have both) | **Accepted**: C3 |
| Medium M2 | C2 proves Antigravity runs, not which model ran; the guard test checks only the prefix | **Accepted**: C2 records the model actually used and the exit code; C1b strengthens the test |
| Low L1 | Docstring and comment still cite Gemini 3.x | **Accepted**: C1 |
| Low L2 | PST-0001 and REG-0001 not yet edited | Built with the change, before the gate (no EBR-0001 status changes in this WP) |
| Low L3 | What happens if the live check fails | **Accepted**: C2 |
| Low L4 | The opening record's Copilot and pytest figures were not re-run by the reviewer | Noted: they are the Engineering Implementer's runs of 8 December 2026, recorded as such |
| Info | The tier claims rest on Google's own announcement | Worded so (Section 3, D-1) |

**Design approved** by the Programme Sponsor, 8 December 2026 (direct chat, "Approve, carbon-high"), on v0.2: **D-1 `gemini-4-carbon-high`**, fallback `gemini-4-neon-high` on the stated triggers.

---

# 11. Implementation (v0.3)

Built 8 December 2026 as designed, no deviations:

* **C1** `ANTIGRAVITY_MODEL = "gemini-4-carbon-high"`; the comment gives the withdrawal, the tier and why, the fallback and its trigger; the module docstring names the constant.
* **C1b** the guard test also rejects `opus`, `sonnet` and `orchestrator`.
* **C3** RBL-0042 1.1 (Section 9 reviewer coverage; handover items 4, 6 and 7; version history states a wording correction, acceptance unchanged).
* **C4** ESR-0063 0.2, PST-0001 3.52 (ESR-0063 open; the reviewer line updated once C2 passed), REG-0001 3.849.

**Evidence:** `scripts/tests/test_run_reviewer.py` 59 passed; ruff clean; `run_reviewer.py --check-settings`: Antigravity settings match the allow-list. **Implementation reviews:**

* **Copilot (bridge `ESR-0063`/`WP1`): Pass**, no High or Medium. Lows: PST-0001's Next Required Activity and Current Workflow, and ESR-0063's WP1 row, stale - all fixed. Info: the denylist test is a substring check (accepted; the `gemini-` prefix carries most of the guard).
* **Antigravity (bridge `ESR-0063`/`WP1`, 09:35Z): Pass**, no High or Medium. L1: RBL-0042 and this EIP said WP4's P1 design review had both reviewers; the records show Copilot alone - corrected. L2: records to sync after C2 - done. L3: the quota marker is Copilot's wording, so an Antigravity quota error would not give exit 3 - see deviation 1. Info: README still says no session is open (swept at closure, as the README delegates live state to PST-0001; left); the test could lower-case the name (accepted as is: Antigravity's model names are lower-case).

**C2 - live check: passed.** Antigravity ran headless on the new model and recorded its verdict in the transcript. Evidence of the model actually used: Antigravity's own conversation record for the run (`fe0729af-3ce3-4836-8027-4bcb0f61701e`) names `"model":"gemini-4-carbon-high"` in all 76 of its model entries, and no other model. `run_reviewer.py --check-settings`: settings match the allow-list.

**Deviation 1 (needs the Programme Sponsor's explicit approval with the commit):** `run_reviewer.py` exited **3 ("quota exhausted")** on that run although the verdict was recorded: the review text quoted the script's `QUOTA_MARKER`, and the script looks for the markers before checking for a verdict. This is a defect in the tool, not in this WP's change, and fixing it is a code change outside the approved design, so it is **registered as EBG-0196** (Low, Candidate; fits with EBG-0170) and EBR-0001 joins the commit. Until it is fixed, read the transcript before trusting exit 3 or 4.

**Approved** by the Programme Sponsor through the Sponsor Approval Service (`ESR-0063`/`WP1`, 2026-12-08T09:47:22Z on `fa7c9cd`, no note), after deviation 1 was put to the Programme Sponsor with the approval request; the built result is approved as presented, deviation 1 included.

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.4 | 8 December 2026 | Claude Engineering Implementer | Implementation reviews Pass (Copilot; Antigravity on gemini-4-carbon-high, the live check C2, model confirmed from Antigravity's own record). Deviation 1: run_reviewer.py's false quota report registered as EBG-0196. Lows fixed. |
| 0.3 | 8 December 2026 | Claude Engineering Implementer | Design approved (D-1 gemini-4-carbon-high). Built as designed (Section 11): C1, C1b, C3, C4. |
| 0.2 | 8 December 2026 | Claude Engineering Implementer | Design review (Copilot) Conditional Pass: two Mediums (RBL-0042 handover item 6; evidence of the model actually used, and a stronger guard test) and four Lows addressed. |
| 0.1 | 8 December 2026 | Claude Engineering Implementer | Drafted at ESR-0063 WP1: Antigravity's pinned Gemini 3.x model withdrawn; D-1 recommends gemini-4-carbon-high, fallback gemini-4-neon-high; RBL-0042's two post-commit Lows. |
