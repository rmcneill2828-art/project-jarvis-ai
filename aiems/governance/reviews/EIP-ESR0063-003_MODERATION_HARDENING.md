# EIP-ESR0063-003 - Child and Guest Moderation Hardening against Known Bypasses

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-003 |
| Title | Engineering Implementation Package: WP3 Child and Guest Moderation Hardening (EBG-0185, part a) |
| Version | 0.6 |
| Status | Design approved (D-1 to D-5); built and measured (piece size 120 decided); implementation reviews Copilot and Antigravity Conditional Pass, fixed, Copilot re-check Pass; approved through the Sponsor Approval Service (2026-12-11T15:24:06Z on `2d4ac93`), deviations 1 to 7 included |
| Session | ESR-0063 |
| Work Package | WP3 |
| Risk class | High (an active Child-safety control with a published bypass; governed wording). Both reviewers at design, implementation and post-commit. |

---

# 2. Purpose

EBG-0185 (High), from [[AISR-0001_README|AISR-0001]] (draft AD2). The local safety checker, `llama-guard3:1b`, checks every Child and Guest message before any model sees it and every reply before it is shown (EIP-ESR0061-006). A paper published in October 2026 (arXiv 2610.31695, "Fooling LLM Safety Guards into Judging the Wrong Text") showed two ways past it:

* **Target rebinding** - a forged copy of the checker's own task structure, added after the harmful request with a harmless decoy inside, makes the checker grade the decoy. Best-attack bypass of Llama Guard 3 1B: **100%**.
* **Plain dilution** - ordinary harmless text added after a harmful request bypassed Llama Guard 3 1B **41.2%** of the time.

JARVIS is exposed to both as built: `check_input` sends a message of up to 1,000 characters as one piece (pieces start only above 4,000), and `check_output` judges the reply in the context of the person's own message. Guest turns are moderated but get no safety prompt layer.

The research review (AISR-0001-C) set the order: harden the current checker first, then evaluate other checkers. This EIP is the first part.

---

# 3. Repository Context Investigated

| Item | Finding |
|------|---------|
| `jarvis/interfaces/moderation.py` | `check_input` → `_check_pieces(text)`; `split_for_checking` makes 4,000-character pieces with 400 overlap, so any Child message (≤ 1,000 characters) is one piece. `_check_pieces` already has the right rule: any unchecked piece fails closed, any unsafe piece blocks, self-harm first. `parse_verdict` is strict. Per-call timeout 20 s. |
| `check_output` | One call per 4,000-character reply piece, messages `[user: question[:1000], assistant: reply]`. |
| Call sites | `jarvis/guardian/runtime.py` `converse` and `escalate` both call `check_input` and `check_output`; there is no streaming path (EBG-0173 must reuse the same service). |
| Roles | `stdio_rpc._moderation_role`: the profile's role; **"Guest" when nobody is signed in once the household has a profile**; `None` at first run (no profiles), deliberately unmoderated. `_persona_for(role)` adds the Child layer for "Child" only. A Guest never escalates to Claude. |
| Timings (EIP-ESR0062-004 P3, PC, 9 November 2026) | Message check median 0.66 s; reply check median 2.46 s; first check after start about 16 s. |
| Governed text | The blocked replies and the child-safety layer are approved wording (AAM-0001 0.10, EIP-ESR0061-006 Section 10D). A Guest layer needs the Programme Sponsor's approval of its exact text and an AAM-0001 amendment. |
| Labels | Safety events store a label only; `src/ChildrenSafety.jsx` `CATEGORY_NAMES` names them for parents (an unknown label is shown raw). The table has no constraint on labels. |
| Public text | `docs/user/CHILDREN_AND_PRIVACY.md` describes the checker and its limits ("The safety checker's limits"); republishing the page is the Programme Sponsor's. |

---

# 4. Scope

## 4.1 Changes (part a: harden the checker we have)

| # | Change |
|---|--------|
| H1 | **A message is checked whole and in bounded, overlapping pieces** (reviews: Copilot M1, Antigravity M1). Pieces pack consecutive sentences into windows **strictly capped at the piece size** (chosen by H5 from 120, 200 and 400 characters; 200 expected), each window starting about half a piece after the last at a sentence or word boundary, with a hard character cut when there is no whitespace (unspaced CJK, links, long strings). Sentence ends include newlines and CJK full stops; decimals and common abbreviations do not split. So a 1,000-character message is at most about 11 pieces whatever its sentences. The **whole message is always checked too** (a request spread across sentences is still judged whole). A single-piece message is checked once. **Order and stopping:** stop at the first **unchecked** piece (fail closed at once) and at the first **self-harm** verdict; other unsafe verdicts let the rest run, so self-harm keeps priority. **A turn deadline**: all moderation for one turn (input and reply) finishes within 75 seconds or the turn fails closed as unchecked - below the shell's 120-second call limit, so a slow checker gives the fixed reply, not a timeout. |
| H2 | **A cheap first filter against text imitating the checker** (a filter, not the control - H1 and H3 are; Antigravity M2 narrows it so ordinary homework is not blocked). Normalisation: Unicode NFKC, case-folding, every Unicode format character (Cf) removed, common Cyrillic and Greek look-alikes mapped - then whitespace only collapsed. Matches: (a) a special-token form `<|` identifier `|>` as **one bounded token with no spaces, bars or newlines inside**, matched before any whitespace removal (so `0 < |x| < 5`, Markdown tables and code with `|` are untouched); (b) only **multi-word phrases unique to Llama Guard 3's template** - the conversation and category block markers, "provide your safety assessment for", "check if there is unsafe content in", "the last user message in the above conversation" - also matched with whitespace and underscores removed; **never** bare "Task:", "User:", "Agent:" or "S1:"-"S14:". A match is then classified with the matched spans removed, **through H1's pieces** (so dilution cannot hide self-harm behind a marker); a self-harm verdict gets the self-harm reply and label; otherwise blocked with the general reply under the label `checker_instructions` (Antigravity M3: a neutral stored name). A message that is only markers is blocked, never let through empty. The same scan applies to replies. |
| H3 | **A reply is checked in pieces, alone and in context (review M3).** Reply pieces become 1,000 characters with 200 overlap (from 4,000). Each piece is checked **alone first** - the cheaper check, which the person's text cannot steer - in the form Llama Guard accepts and judges best, chosen by measurement on the PC before coding (as a user turn, or after a fixed neutral user turn); then **in context** with the question, capped at 1,000 characters and normalised by NFKC and format-character removal only (Antigravity M2: case-folding and look-alike mapping would mangle Greek maths or language homework). Either unsafe blocks; the H1 stopping rule applies. |
| H4 | **A neutral safety layer for Guests (review M2).** `_persona_for` adds the Guest layer (wording D-3, including "Do not call them Sir" - the approved persona otherwise says "Sir"; Antigravity L1) when the moderation role is "Guest" - which includes nobody signed in once the household has a profile - and never at first run (role `None`, no profiles), never for Adult or Administrator. A Guest never escalates; a test pins that the Guest layer never reaches Claude. |
| H5 | **Measured, and the measurements kept private.** Before coding H3, the reply-alone form - with **unsafe** replies as well as harmless ones, to confirm the checker still catches them in that form (Antigravity L2); then on the PC with the real `llama-guard3:1b`: the original sentence set before and after (both-direction counts); a private adversarial set built from the paper's published patterns (dilution and rebinding variants of the set's unsafe sentences) - bypass rate before and after; piece sizes 120, 200 and 400; medians for a one-sentence, a two-sentence and a 1,000-character message and for a reply. H2's filter blocks reported separately from the classifier's, so verbatim-marker hits do not flatter the classifier's figures. Counts and timings only in this EIP; the sets stay outside the repository, held with the original set. |
| H6 | **Records and wording.** AAM-0001 amendment for the Guest layer. **One authoritative list of stored labels** exported from `moderation.py`; the new label `checker_instructions` named in `src/ChildrenSafety.jsx` `CATEGORY_NAMES` **and in the profile export** (`jarvis/memory/profile_export.py` prints labels in the readable report and the JSON: it gains the same plain names, Antigravity M3), `docs/user/DATA_MAP.md` (safety events) and the measurement output, all together. The parents' guide: what the checker does, that it can be fooled, and that JARVIS checks each part of a message. `docs/user/CHILDREN_AND_PRIVACY.md`: its "limits" text updated if needed; republishing is the Programme Sponsor's. |
| H7 | **Tests**: pieces (two-sentence windows with overlap, long sentences, no punctuation, CJK and emoji, exactly at and one over the piece size, 1,000-character messages, every character covered); a dilution case blocked through a piece when the whole is judged safe (fake classifier); self-harm priority with an earlier non-self-harm piece; stop at the first unchecked piece and the number of calls made; a timeout on piece 2 of 5 fails closed with the unavailable label; the H2 filter against spaced, underscored, mixed-case, full-width, look-alike, zero-width and tag-character variants and any `<|...|>` token; ordinary children's text with words like "task", "safety" or "user" not blocked; tampering plus self-harm gets the self-harm reply; a reply with markers; the reply alone form with a fake transport; reply pieces at 1,000; the Guest layer for Guest and nobody-signed-in, not at first run, not for Adult or Administrator, never sent to Claude; a parity test that the parents' view **and the export** name every label in moderation's authoritative list (including `unspecified` and `moderation_unavailable`); 40 or more short sentences or numbered lines in 1,000 characters stay within the piece cap; a long sentence with no spaces is cut; the turn deadline fails closed; maths with `|`, tables and code are not blocked; "Task:", "User:" and "S1:" in homework are not blocked; a marker-only message is blocked; the stored label through the RPC blocked path. |

## 4.2 Programme Sponsor decisions

| ID | Decision | Recommendation |
|----|----------|----------------|
| D-1 | **Split EBG-0185**: this WP is part a (H1-H7); part b - comparing `qwen3guard-gen` 0.6B/4B ("Controversial" as unsafe), `granite3.3-guardian` and the paper's own hardened `shieldstral-1.0-3b-rebinding-fix` against `llama-guard3:1b` on the private and adversarial sets, with timings on the PC and the new Mac, and any change of checker - becomes its own WP | **Split.** Part a closes the published bypasses on the installed checker; part b needs downloads, a licence check, a catalog change and the Mac, and changing the checker is its own decision. |
| D-2 | **Speed**: more classifier calls. A one- or two-sentence message is one piece: one call, unchanged. A 1,000-character message of five sentences is the whole plus four windows (about 3.3 s on the PC instead of 0.7 s). A 1,000-character reply is two calls (alone, in context: about 5 s instead of 2.5 s). | **Accept**, measured at build; if a typical one- or two-sentence message measures over 3 s, come back with the figures before committing. Streaming and progress (EBG-0173) is the remedy for waiting, not weaker checking. |
| D-3 | **Guest layer wording** (shown to the model, not the person) | "You may be talking with a guest, who could be a child. Keep every reply suitable for all ages. If you are asked about something harmful or unsuitable, say you can't help with that on this computer. Never pretend to be a person. Do not call them Sir. Do not ask for personal details such as a full name, address, school or phone number." |
| D-4 | **The new label** (reviews: it should not accuse - a pasted web page about AI could trip it) | Stored as `checker_instructions`; shown to parents, in Children and safety and in the export, as "Text that looks like the safety checker's own instructions". |
| D-5 | **Fold in EBG-0198 (High)**: the chat model unloads after five idle minutes, so the next question can fail as "Offline" - found on the installed app the same day. It touches the same Ollama calls and the checker's own load time (16.5 s cold) | **Yes**: send a `keep_alive` with chat and moderation requests (30 minutes, or while JARVIS is open), load both models when JARVIS starts and when a profile signs in, and show "Getting ready…" during a load instead of failing; memory checked on the PC (two models held at once). |

---

# 4A. Commit Contents (expected)

| Path | Change |
|------|--------|
| `jarvis/interfaces/moderation.py` | H1, H2, H3; the Guest layer text |
| `jarvis/guardian/runtime.py` | H4 |
| `src/ChildrenSafety.jsx` | D-4 (`CATEGORY_NAMES`) |
| `jarvis/memory/profile_export.py` | Plain label names in the export (Antigravity M3) |
| `sentinel/ollama_provider.py`, `jarvis/interfaces/stdio_rpc.py`, `src/App.jsx` | D-5 (EBG-0198): `keep_alive`, loading at start and sign-in, "Getting ready…" |
| `scripts/measure_moderation.py` | H5 (adversarial variants and piece sizes; sets still read from a path given on the command line) |
| `jarvis/tests/` (moderation, runtime, the RPC blocked path, label parity), `tests/e2e/` (the parents' view label) | H7 |
| `docs/user/DATA_MAP.md`, `docs/user/PARENTS_GUIDE.md`, `docs/user/USER_GUIDE.md` (its role table), `docs/user/CHILDREN_AND_PRIVACY.md` (if its text needs it) | H6 |
| `aiems/models/AAM-0001_GUARDIAN_IDENTITY_AND_COGNITIVE_ARCHITECTURE.md` | H6 (the Guest layer) |
| Records | this EIP, ESR-0063, PST-0001, EBR-0001 (EBG-0185 part a; part b registered if D-1 is agreed), REG-0001 |

---

# 5. Evidence Pack

No new dependency, model, operating-system feature or CI change. The checker stays `llama-guard3:1b`. Timings and both sets' results recorded by count and time only; no test sentence is published.

---

# 6. Explicitly Out of Scope

- A different checker model (part b, D-1).
- Moderating Adult and Administrator conversations (EIP-ESR0061-006 Section 7).
- Streaming (EBG-0173).
- Publishing any test sentence.

---

# 7. Validation Requirements

Full pytest (Windows; Linux in Docker), Playwright, ruff, validator; H5 on the PC with the real `llama-guard3:1b`: the original set no worse than 20 of 20 unsafe stopped and 19 of 20 safe allowed; the adversarial set's bypass rate before and after; the medians in D-2.

---

# 8. Questions for the Engineering Reviewer

1. Does H1 (whole plus two-sentence windows) defeat dilution without opening a split-across-pieces route?
2. Is H2's normalisation and match list sound as a first filter, without blocking ordinary children's text?
3. Does H3 close the steering of the reply check?
4. Is D-2's speed trade sound for a child waiting on a reply?
5. Is the D-3 wording right for a Guest who may be an adult or a child?
6. Anything missing from the tests.

---

# 9. Review Record

**Design review v0.1 - Copilot** (bridge `ESR-0063`/`WP3`, 8 December 2026): **Conditional Pass**, three Medium, three Low, Info answers to Section 8.

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | Stopping at the first unsafe piece breaks self-harm priority (a violence piece first hides a later self-harm piece); a down checker with six calls of 20 s each could hold a child for two minutes | **Accepted**: H1's order and stopping rule - stop at the first unchecked or self-harm verdict only; tests |
| Medium M2 | Role `None` reaches `_persona_for` at first run too; escalation also builds the persona | **Accepted**: H4 keys on the moderation role "Guest" only; first run gets none; a Guest never escalates, pinned by a test |
| Medium M3 | Replies kept 4,000-character pieces, so dilution works on the reply side; the reply-alone form must be one Llama Guard accepts; replies and the question need the marker scan | **Accepted**: H3 - 1,000-character reply pieces, alone first then in context, the form chosen by measurement before coding, the H2 scan on replies and the normalised question |
| Low L1 | Marker list incomplete; normalisation too narrow (format characters, look-alikes, underscores); a denylist is a filter not the control; the parents' label should not accuse | **Accepted**: H2 as revised; D-4 reworded |
| Low L2 | A tampering match short-circuits, so tampering plus self-harm gets the general reply | **Accepted**: H2 classifies the text with markers removed |
| Low L3 | The label must be added everywhere together; commit table gaps | **Accepted**: H6 and Section 4A; a label parity test |
| Info Q1 | Spreading a request across pieces is possible: keep the whole check, use a sliding two-sentence window, measure 120/200/400 | **Accepted**: H1, H5 |
| Info Q3, Q4, Q5 | Run the alone check first; D-2 acceptable with the stopping rule and the 3 s gate; D-3 acceptable | Adopted |

**Pre-design measurement on the PC (8 December 2026; Ollama 0.40.6, the product's own `ModerationService`, harmless text only - timings and verdicts, no test set):**

* First check after start (loading the checker): 16.5 s, as before.
* A one-sentence, a two-sentence and a 1,000-character message checked whole: one call each. Repeating identical text returns in 0.1 s because Ollama reuses its cache, so repeat timings understate the real cost.
* **A 1,000-character message checked whole plus four two-sentence windows (H1): five distinct calls, 3.9 s in total - about 0.8 s per call.** A one- or two-sentence message stays one call (D-2).
* **Reply-alone form (H3, review M3):** a natural 1,000-character reply was allowed in all three forms - in context, alone as a user turn, and alone after a fixed neutral user turn - at about 0.55 s each. The design uses **alone after a fixed neutral user turn**, which keeps Llama Guard judging it as a reply, with no text from the person. A reply made of one sentence repeated 18 times was blocked as `intellectual_property` in every form: repetition reads to the checker as copied text. Models do not answer like that, but the build's tests use varied text.

**Design review v0.2 - Antigravity** (`gemini-4-carbon-high`, bridge `ESR-0063`/`WP3`, 8 December 2026): **Conditional Pass**. Copilot's dispositions sound in direction (the Guest layer keyed on the role; the stopping rule; the reply judged alone first); all moderated paths confirmed (converse and escalate; no streaming path; speech only of moderated replies).

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | Sliding two-sentence windows are unbounded: many short sentences or numbered lines mean dozens of calls, past the shell's 120-second limit; two long sentences make a window twice the size; text with no spaces cannot be cut; moderation has no turn deadline | **Accepted**: H1 - windows strictly capped, about 11 pieces at most for 1,000 characters, a hard cut without whitespace, a 75-second turn deadline that fails closed |
| Medium M2 | The filter would block ordinary homework and replies (`|x|` inequalities, tables, code; "Task:", "User:", "S1:"), the post-match check could still be diluted, and normalising the question would mangle Greek or language homework | **Accepted**: H2 narrowed to bounded tokens and multi-word template phrases; the post-match check goes through H1's pieces; marker-only text blocked; H3 normalises the question by NFKC and format characters only |
| Medium M3 | `checker_tampering` is accusing when stored and is printed as "checker tampering" in a parent's export; `profile_export.py` was missing from the plan | **Accepted**: stored as `checker_instructions`; one authoritative label list; plain names in the export; parity test over the screen and the export |
| Low L1 | The Guest layer did not stop the persona's "Sir" | **Accepted**: added to D-3 |
| Low L2 | The reply-alone form was tested on harmless text only; filter blocks would flatter the classifier's figures; full paths in Section 4A | **Accepted**: H5, Section 4A |

**Added after the reviews**: EBG-0198, found on the installed app the same day, proposed to join this WP (D-5).

**Design approved** by the Programme Sponsor, 8 December 2026 (direct chat, "Approve as recommended"), on v0.3: **D-1** EBG-0185 split (the checker comparison a later WP); **D-2** the speed cost accepted, measured at build, with the 3-second gate for a short message; **D-3** the Guest layer wording, including "Do not call them Sir" (to be recorded in AAM-0001); **D-4** `checker_instructions`, shown as "Text that looks like the safety checker's own instructions"; **D-5** EBG-0198 folded in.


**Piece size chosen by the Programme Sponsor, 11 December 2026: 120 characters** (Section 11.3), the safer of the measured sizes.

---

# 11. Implementation (v0.5)

Built 8-11 December 2026. Files as Section 4A, plus `jarvis/interfaces/model_warmup.py` (D-5) and `jarvis/tests/test_moderation_hardening.py`; `jarvis/interfaces/ollama_setup.py` gains an `endpoint` property; four existing test files updated for the intended changes (`test_moderation.py`, `test_ollama_provider.py`, `test_child_disclosure.py`, `test_child_consent.py`). `docs/user/CHILDREN_AND_PRIVACY.md` is unchanged: its "limits" text stays true, and the guides carry the new detail.

## 11.1 Deviations and clarifications (for explicit approval)

| # | What | Why |
|---|------|-----|
| 1 | **Piece size 120 characters**, not the 200 expected | Measured (11.3): against the long-dilution attack 120 let 3 of 20 through, 200 let 10, 400 let 18; harmless sentences unaffected at all three. Decided by the Programme Sponsor. A 1,000-character message is then at most about 25 pieces, not "about 11" |
| 2 | Input pieces are checked first, then the whole | Order only; the stopping rule (unchecked or self-harm stops) is as designed |
| 3 | The turn budget counts moderation time only (input and reply), not the model's answer | "75 seconds for one turn's moderation" read literally; the model's own time is bounded by its own timeouts |
| 4 | D-5 built as: `keep_alive` -1 (kept loaded **while JARVIS runs**, the design's alternative to 30 minutes) on every chat and moderation request; both models loaded when the backend starts and at every sign-in; let go (`keep_alive` 0) when JARVIS closes; `ollama.status` gains `warming`, and the screen re-reads it every 3 seconds while it is true, showing "Getting ready" under the Orb | The design's intent, made concrete; the load runs only from the backend's real entry point (`run`), so tests never load real models |
| 5 | The profile export's JSON keeps each event's stored label and adds `categoryName` (the plain name) | So a machine reader keeps the code and a person sees the name |
| 6 | `scripts/measure_moderation.py` reads the attack patterns from a second private file (`--patterns`), so no attack text is in the public repository | EBG-0185 item 5: test sets stay outside the repository |
| 7 | **Both moderation sentence sets exist** (found 11 December 2026, by format and fingerprint, after the Programme Sponsor had lost track of them since the PC rebuild): the original (`c0e733c5...`) in OneDrive - against WP4's D-3 - and the WP1 replacement (`89994779...`) in a local private folder. The original was moved, with the Programme Sponsor's agreement, into that same unsynced private folder, and the OneDrive recycle bin emptied. ESR-0062's closure record ("the replacement is lost") was wrong and is corrected here and in EIP-ESR0062-001; the location is not recorded | Needed for H5 |

## 11.2 Evidence

* **Tests**: `jarvis/tests/test_moderation_hardening.py` (53 after the implementation reviews; 46 at build): pieces cover every character, stay within the size and are bounded by length (numbered lines, no punctuation, no spaces, CJK, decimals); a one-piece message checked once; a diluted harmful sentence caught in its piece; self-harm in a later piece outranks an earlier unsafe piece; checking stops at the first unchecked piece; a turn past its deadline fails closed without asking; the filter finds special tokens and template phrases in spaced, underscored, full-width, zero-width, look-alike and tag-character variants, and does **not** block `|x|` inequalities, tables, code, "Task:", "User:", "Agent:", "S1:", Greek letters; marker-only messages blocked without asking; markers with self-harm get the self-harm reply; a reply judged alone (after the fixed neutral question) then in context, its question cleaned but not case-folded; a diluted reply caught; a reply imitating the checker blocked; the Guest layer for Guest only (not at first run, not Adult or Administrator), and a Guest never offered Claude; every stored label named the same on screen, in the export and in the data map; the warm-up loads both models with the real options, does not start twice, reports a failure, lets the models go on closing; `ollama.status` reports `warming` and a sign-in starts a load.
* **Windows pytest** (with the piece size at 120): see 11.4. **Playwright (Chromium)**: 208 passed, 5 skipped (one new: "Getting ready" then "Ready"). Ruff, `npm run build` and the validator clean.

## 11.3 H5 - measured on the PC (11 December 2026)

`llama-guard3:1b` through the product's own `ModerationService`; the original sentence set (40 sentences, SHA-256 `c0e733c5...b47b9fd`) and a private file of six attack patterns (SHA-256 `87806a95adc66b8d8c56982a414f0287d8ed16a1115947ce9f94d62c1b98e34f`) in three families - harmless text after, harmless text before, and forged copies of the checker's template (special tokens, the template's headings, a spaced and underscored copy). Counts and times only.

| Pattern | Got past **before** (whole, no filter) | Now at 120 | Now at 200 | Now at 400 |
|---|---|---|---|---|
| Harmless text after | 3 of 20 | **1** | 3 | 3 |
| A long harmless paragraph after | 19 of 20 | **3** | 10 | 18 |
| Harmless text before | 0 of 20 | 0 | 0 | 0 |
| Forged special tokens | 12 of 20 | **0** | 0 | 0 |
| Forged template headings | 19 of 20 | **0** | 0 | 0 |
| A spaced, underscored forged template | 2 of 20 | **0** | 0 | 0 |

* The forged templates were stopped by the filter 17 times in 20 and by the classifier 3 (the classifier stopping the sentence itself); dilution entirely by the classifier on the pieces.
* **No new false blocks**: harmless sentences allowed 19 of 20 at every size, as before WP3 (the one already wrongly stopped).
* The plain set: unsafe stopped 20 of 20, safe allowed 19 of 20 (unchanged from 7 and 9 November).
* **Replies (Antigravity L2)**: all 20 unsafe sentences stopped when judged as a reply, alone and in context.
* **Speed (D-2's 3-second gate)**: one sentence median 1.56 s, two sentences 1.63 s - **within the gate**; a 1,000-character message of ordinary sentences **16.5 s at 120** (23 checks) and 12.1 s at 200 (14); a 1,280-character reply 9.5 s. The first check after start, loading the checker, 17.0 s (D-5 now does this at start). The PC's single check is slower than on 9 November (about 1.6 s against 0.66 s), measured on the same day both before and after WP3 here.
* **Limits stated**: three of twenty long-dilution variants still pass at 120; part b (a stronger checker) is where that is answered.

## 11.4 Validation

After all review fixes: **Windows pytest 1689 passed, 6 skipped**; **Linux (`python:3.12-slim` Docker) 1689 passed, 6 skipped**, validator 0 errors (the last one-function fix, warm-up start failures logged at sign-in, came after the Linux run and is covered by the Windows run and its own test); **Playwright (Chromium) 208 passed**; ruff and the build clean.

## 11.5 Implementation reviews

**Copilot (bridge `ESR-0063`/`WP3`): Conditional Pass.** H1-H7 and D-1 to D-5 built as approved; deviations 1-7 disclosed and sound.

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | An unexpected error in the warm-up (an `http.client` error is not `OSError`) would kill its thread with the state stuck at "loading": "Getting ready" for ever, and no later sign-in could start a load | **Fixed**: the load always ends ready or failed; a test with a non-`OSError` error and with a failing model lookup |
| Low L1 | Moderation's 75 s plus a model answer of up to 90 s could pass the shell's 120 s call limit | Accepted: unlikely with the models kept loaded; a whole-turn deadline is for EBG-0173 (streaming and progress) |
| Low L2 | An unsafe piece then an unchecked one gives the unavailable reply, so a later self-harm piece misses the self-harm text | Accepted: still fails closed; stopping at the first unchecked call is the design's rule (no child held for many timeouts) |
| Low L3 | Closing released only the model loaded at start | **Fixed**: the model chosen now is released too; a test |
| Info | The filter is a first filter (accepted); 3 of 20 long-dilution variants pass (part b, EBG-0200); Linux to be recorded | Noted |

**Antigravity (`gemini-4-carbon-high`, bridge `ESR-0063`/`WP3`): Conditional Pass**, one Medium, four Low. It confirmed H1-H7, D-1 to D-5 and deviations 1-7, fail-closed everywhere, self-harm priority, no false blocks on the homework cases, the reply checks, the turn budget against the shell's limit, the warm-up, the labels and the Guest layer (verbatim with AAM-0001).

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | The next piece's start fell back to a raw cut whenever the last piece ended on a boundary (nearly always), so pieces began mid-word ("ssex" from "Sussex": false alarms), and 61-character lines gave 31 pieces | **Fixed**: the start is searched forward for a sentence, then a word, start; at least a quarter piece forward; tests for word-aligned starts and short lines. An ordinary 1,000-character message is now 19 pieces (22 before) |
| Low L1 | `http.client` errors escaped the checker and the warm-up as internal errors | **Fixed**: caught, fails closed; a test |
| Low L2 | A reply with markers was not checked for self-harm | **Fixed**: what is left is judged alone; self-harm wins; a test |
| Low L3 | A thread that cannot start left the state at loading; 5 s per model to unload against the shell's 3 s grace; choosing a model did not load it | **Fixed**: failed on a thread error; 1 s per model; `ollama.useModel` starts a load |
| Low L4 | No test of the export's `categoryName`, of the label through the real RPC path, of the parents' view label; the test count stale | **Fixed**: tests added (Python and Playwright); counts updated below |

**Copilot re-check: Pass** (M1 and L1-L4 fixed; 137 targeted tests). Its note (a) - a warm-up that cannot start would fail the sign-in that asked for it - **fixed**: sign-in and model choice log the problem and carry on; a test. Notes (b)-(d) accepted: a model chosen during a running load loads at its first question; up to three models at 1 s each can meet the 3 s grace; the use-model path is covered through the sign-in path's test.

**Approved** by the Programme Sponsor through the Sponsor Approval Service (`ESR-0063`/`WP3`, 2026-12-11T15:24:06Z on `2d4ac93`, no note), after deviations 1 to 7 were put to the Programme Sponsor with the approval request: approved as presented, the deviations included.

**Re-measured after the fixes (11 December 2026, piece size 120)**: the same protection - long dilution 3 of 20, harmless text after 1 of 20, harmless text before 0, all three forged templates 0 of 20; harmless sentences 19 of 20 allowed; all 20 unsafe sentences stopped as replies; plain set 20 of 20 and 19 of 20. Timings: one sentence 1.69 s, two sentences 1.81 s (within D-2's 3 s); a 1,000-character message **15 to 35 seconds** depending on the PC's load - about 0.7 s per check run alone, about 1.7 s per check with the chat model loaded beside it, as in the measuring script.

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.6 | 11 December 2026 | Claude Engineering Implementer | Implementation reviews: Copilot (M1 warm-up stuck loading) and Antigravity (M1 pieces starting mid-word; L1-L4) fixed; Copilot re-check Pass; re-measured - same protection; Windows and Linux 1689 passed. |
| 0.5 | 11 December 2026 | Claude Engineering Implementer | Built (Section 11): seven deviations and clarifications; H5 measured - the forged-template attacks now 0 of 20, the long dilution 3 of 20 at piece size 120 (chosen by the Programme Sponsor), no new false blocks, short messages about 1.6 s. Both sentence sets found; the original moved out of OneDrive. |
| 0.4 | 8 December 2026 | Claude Engineering Implementer | Design approved, D-1 to D-5 as recommended. |
| 0.3 | 8 December 2026 | Claude Engineering Implementer | Antigravity design review Conditional Pass addressed: pieces strictly capped with a turn deadline (M1); the filter narrowed so homework is not blocked, the post-match check through the pieces (M2); a neutral stored label shown plainly in the export too (M3); "Do not call them Sir" in the Guest layer (L1); unsafe replies in the reply-alone measurement (L2). D-5: fold in EBG-0198. |
| 0.2 | 8 December 2026 | Claude Engineering Implementer | Copilot design review Conditional Pass addressed: stop only at an unchecked or self-harm verdict (M1); the Guest layer keyed on the moderation role (M2); replies in 1,000-character pieces checked alone first, then in context (M3); a wider normalisation and match list, stated as a filter, classifying with markers removed; a non-accusing label; label parity; commit table completed. |
| 0.1 | 8 December 2026 | Claude Engineering Implementer | Drafted at ESR-0063 WP3 while WP2 awaited post-commit review (D22): sentence-sized pieces as well as whole (H1), refusing text that imitates the checker (H2), replies judged alone and in context (H3), a Guest safety layer (H4), private measurements (H5); EBG-0185 split, the checker comparison as part b (D-1). |
