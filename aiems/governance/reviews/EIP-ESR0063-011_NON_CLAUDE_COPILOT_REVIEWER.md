# EIP-ESR0063-011 - A Non-Claude Model for GitHub Copilot Reviews

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-011 |
| Title | Engineering Implementation Package: WP11 A Non-Claude Model for GitHub Copilot Reviews |
| Version | 0.5 |
| Status | **Design approved** by the Programme Sponsor (22 December 2026; D-1 to D-3 as recommended); **built**; implementation review Conditional Pass, addressed; live check passed; **approved and committed `da80aa8`** (22 December 2026); CI green; post-commit reviews Pass |
| Session | ESR-0063 |
| Work Package | WP11 |
| Risk class | Low (review tooling: one constant, its use, its tests; records). No product code. It decides how independent every later review is, so its design is put to the Programme Sponsor. |

---

# 2. Purpose

The engineering process has two independent reviewers check the Claude Engineering Implementer's work: GitHub Copilot, then Antigravity (D19). On 22 December 2026 (WP10's post-commit reviews) it was found that **GitHub Copilot has been reviewing with Claude Sonnet 5.5**. `scripts/run_reviewer.py` runs `copilot -p ... -s` without `--model`, so Copilot uses the account's default model, which is a Claude model. A Claude model reviewing a Claude implementer is not independent. Only Antigravity's Gemini reviews were.

The same day, Antigravity's weekly Gemini allowance ran out (resets 23 December 2026), after three reviews at its high level in two days. The Programme Sponsor asked that reviews no longer stall work for hours while a quota resets.

This WP makes Copilot review with an OpenAI model, and sets what happens when Antigravity is out of quota.

---

# 3. Repository Context Investigated

| Item | Finding |
|------|---------|
| Copilot's command | `scripts/run_reviewer.py` `build_command()`: `["copilot", "-p", instruction, "-s", --allow-tool ..., "--deny-tool", "write"]`. No `--model`. |
| The model Copilot used | Copilot's own session records (`~/.copilot/session-state/<id>/events.jsonl`): every saved review session, 19 runs from 16 to 22 December 2026, used `claude-sonnet-5.5`. Earlier sessions are not kept, so earlier reviews cannot be checked. |
| GPT models on the account (probed 22 December 2026) | `gpt-5.3-codex` is available. `gpt-5.4`, `gpt-5.5`, `gpt-5.6`, their `-codex` and `-mini` variants, `gpt-5.6-sol` and `gpt-5.6-terra` answer "not available". Copilot has no command that lists models; a wrong name fails at once and costs nothing. |
| Live trial | WP10's post-commit review was run through `run_reviewer.py` with `--model gpt-5.3-codex` added (a test wrapper outside the repository). It recorded its verdict normally (Conditional Pass, one real Low). Its session record names `gpt-5.3-codex` in all 321 model entries. |
| Antigravity | Its model list now offers Gemini and Claude models only, no GPT. Its usage panel shows a 5-hour and a weekly Gemini limit; the "Claude and GPT models" allowance is no use for independent review. |
| Quota | Copilot's GPT use counts against the Programme Sponsor's GitHub Copilot subscription, separately from Antigravity's Gemini allowance. |
| Guard test | `scripts/tests/test_run_reviewer.py::test_build_command_for_copilot_is_narrowly_scoped` checks the allow-list only, not the model. |

---

# 4. Scope

## 4.1 Changes

| # | Change |
|---|--------|
| C1 | `scripts/run_reviewer.py`: a constant `COPILOT_MODEL = "gpt-5.3-codex"` (D-1), passed as `--model` in Copilot's command. The module docstring and a comment say why: Copilot's default is a Claude model, and the reviewer must never be one. |
| C2 | A clear message when the model is withdrawn: if Copilot answers `Model "..." is not available`, on its output or its error stream, the script says so, names `COPILOT_MODEL` as the thing to change, and exits 2 (usage or settings problem), not 5 (no verdict). |
| C3 | `scripts/tests/test_run_reviewer.py`: Copilot's command carries exactly one `--model`, equal to `COPILOT_MODEL`, never `auto`; the model starts with `gpt-` and names no Claude model (`claude`, `opus`, `sonnet`, `haiku`); the withdrawn-model message, on either stream, gives exit 2 (`EXIT_USAGE`). |
| C4 | A live check before commit: WP11's implementation review by Copilot runs through the changed script, records a verdict, and its session record names `gpt-5.3-codex` (recorded in the build record). |
| C5 | Records: this EIP; [[ESR-0063_ENGINEERING_SESSION_REPORT|ESR-0063]] (the finding, D-2 and D-3); PST-0001; REG-0001. |

## 4.2 Programme Sponsor decisions

| ID | Decision | Recommendation |
|----|----------|----------------|
| D-1 | Which model Copilot reviews with | **`gpt-5.3-codex`**, the only GPT model the account offers. If it is withdrawn, C2 stops the review with a plain message; the replacement is chosen then, by the same one-line change. Never a Claude model, and never `auto` (Copilot could pick a Claude model). |
| D-2 | What happens when Antigravity is out of quota | **Work goes on.** Copilot (GPT) reviews as usual; the commit proceeds on Copilot's review and the Programme Sponsor's approval; Antigravity reviews the committed change when its quota returns, and its findings are handled in a follow-up, as the post-commit reviews are now. **The deferred review is due within 7 days, or before the session closes, whichever is sooner; for a High-risk WP, also before the release that ships it.** The session report lists every review still owed. Antigravity runs at medium (the script's default) unless the Programme Sponsor asks for high. A second GPT pass in Antigravity's place is not recommended: the same model twice adds little. |
| D-3 | The reviews Copilot did with Claude Sonnet 5.5 | **Recorded, not re-run.** ESR-0063's WPs that had Antigravity too had one independent review; WP10 also has a GPT review. The finding is recorded in ESR-0063. Re-running old reviews would spend both quotas on settled work. |

---

# 4A. Commit Contents

| Path | Change |
|------|--------|
| `scripts/run_reviewer.py` | C1, C2 |
| `scripts/tests/test_run_reviewer.py` | C3 |
| `aiems/governance/reviews/EIP-ESR0063-011_NON_CLAUDE_COPILOT_REVIEWER.md` | New |
| `aiems/governance/sessions/ESR-0063_ENGINEERING_SESSION_REPORT.md` | WP11 |
| `aiems/governance/status/PST-0001_PROGRAMME_STATUS.md` | WP11 |
| `aiems/governance/registers/REG-0001_CONTROLLED_ARTEFACT_REGISTER.md` | EIP-ESR0063-011, versions |

---

# 5. Evidence Pack

No new dependency, operating-system feature or CI change. GitHub Copilot's terms are those already accepted for the reviewer; only the model changes. Public repository content only, never household personal data in a prompt.

---

# 6. Explicitly Out of Scope

- Antigravity's command and models (unchanged; medium stays the default).
- Copilot's allow-list and the TOOL RULES.
- A third reviewer, or a local model as a reviewer (the local scorecard found none fit; gpt-oss-20b stays an advisory pre-screen).
- Microsoft Copilot (the chat app): no command line or repository access, so it cannot run the review.

---

# 7. Validation Requirements

- `pytest scripts/tests/test_run_reviewer.py` passes; full pytest, ruff and the repository check clean.
- C4: a recorded Copilot verdict whose session names `gpt-5.3-codex`.

---

# 8. Questions for the Engineering Reviewer

1. Is D-1 sound, and does C2 make a withdrawn model plain enough?
2. Is D-2 a sound balance between independence and not stalling work? Is "before the release" the right line for High-risk WPs?
3. Is D-3 right not to re-run old reviews?
4. Anything missing from the tests or the commit contents?

---

# 9. Review Record

**Design review - GitHub Copilot with `gpt-5.3-codex` (bridge `ESR-0063`/`WP11`, 22 December 2026, through the test wrapper): Conditional Pass**, no High. D-1 sound and the no-`auto` rule right; D-2 a sound balance, with "before the release" the right line for High-risk WPs; D-3 proportionate. Ran `pytest scripts/tests/test_run_reviewer.py` (81 passed). Antigravity could not review: its weekly allowance is used up until 23 December 2026 (D-2 applies to this WP too).

| Finding | Disposition |
|---|---|
| Medium: C2 must catch the withdrawn-model answer on either output stream, so it can never look like exit 5 | **Accepted:** C2 |
| Low: C3 should assert exactly one `--model`, equal to `COPILOT_MODEL`, not `auto`, and test the exit 2 | **Accepted:** C3 |
| Low: D-2 needs a time limit, so deferred Antigravity reviews cannot drift | **Accepted:** 7 days or the session's close, whichever is sooner; the session report lists what is owed |
| Low: D-3 sound | Noted |

**Design approved** by the Programme Sponsor, 22 December 2026 (direct chat, "Approved as recommended"), on v0.2: D-1 `gpt-5.3-codex`, D-2 with the 7-day limit, D-3 recorded, not re-run.

---

# 9A. Implementation

Built 22 December 2026 as designed, no deviations:

* **C1** `COPILOT_MODEL = "gpt-5.3-codex"`, passed as `--model` after Copilot's allow and deny rules; a comment gives the reason and what to do if it is withdrawn; the module docstring names it.
* **C2** Copilot's answer `Model "gpt-5.3-codex" is not available`, on its output or error stream (the script reads both), stops the run with exit 2 and a message naming `COPILOT_MODEL`. A recorded verdict still wins over any text the review quotes (EBG-0196).
* **C3** tests: one `--model`, equal to `COPILOT_MODEL`, starting `gpt-`, never `auto` or a Claude model; the withdrawn-model answer on each stream gives exit 2; a review quoting that answer with a verdict recorded gives exit 0. `scripts/tests/test_run_reviewer.py`: 85 passed; ruff clean. The CI Python steps on Linux (`python:3.12-slim` in Docker): ruff clean, versions agree, 1,906 passed and 8 skipped, the repository check 0 errors.

**C4 - live check: passed.** WP11's implementation review ran through the changed script (bridge `ESR-0063`/`WP11-impl`, no test wrapper) and recorded its verdict, exit 0. Evidence of the model actually used: Copilot's own session record for that run names `"model":"gpt-5.3-codex"` in all 164 of its model entries, and no other model.

**Implementation review - GitHub Copilot with `gpt-5.3-codex` (bridge `ESR-0063`/`WP11-impl`, 22 December 2026): Conditional Pass**, no High or Medium. C1 to C3 as designed; no way to `auto` or a Claude model; the withdrawn-model check runs after the verdict check, so it cannot misfire on a review that quotes it, and is narrow; the tests are meaningful (85 passed). One Low: PST-0001 was in the commit contents but not yet changed - **fixed** (3.67). Antigravity's review is owed after the commit (D-2), by 29 December 2026 or the session's close.

**After the commit.** Approved through the Sponsor Approval Service (2026-12-22T12:42:58Z on `4ebcdba`) and committed `da80aa8` (22 December 2026); CI run 51068323013 green (WebKit's known failures, EBG-0214, aside). Post-commit review GitHub Copilot with `gpt-5.3-codex`: **Pass**, no findings. **Antigravity's owed review (bridge `ESR-0063`/`WP11-post-agy`, 23 December 2026, Gemini, medium): Pass**, within D-2's limit, two Lows, both fixed with ESR-0063 WP12: L1, the pinned model and exit 2 not yet in `scripts/README.md` or PST-0001's workflow; L2, the session report's wording for WP10b and WP11, and this document's sections out of order (Section 9A was numbered 11 and placed before Section 10).

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.5 | 24 December 2026 | Claude Engineering Implementer | ESR-0063 WP12: committed and both post-commit reviews recorded; Antigravity's Lows fixed (sections in order). |
| 0.4 | 22 December 2026 | Claude Engineering Implementer | Live check passed; implementation review addressed. |
| 0.3 | 22 December 2026 | Claude Engineering Implementer | Design approved; built (Section 9A, numbered 11 until 0.5). |
| 0.2 | 22 December 2026 | Claude Engineering Implementer | Design review addressed: C2 either stream, C3 tests, D-2 time limit. |
| 0.1 | 22 December 2026 | Claude Engineering Implementer | Drafted after WP10's post-commit reviews found Copilot reviewing with Claude Sonnet 5.5. |
