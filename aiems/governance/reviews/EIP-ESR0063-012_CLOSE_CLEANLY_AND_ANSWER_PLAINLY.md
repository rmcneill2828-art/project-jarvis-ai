# EIP-ESR0063-012 - Closing Lets the Models Go; JARVIS Answers without Talking about Itself

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-012 |
| Title | Engineering Implementation Package: WP12 Closing Lets the Models Go; JARVIS Answers without Talking about Itself |
| Version | 0.6 |
| Status | Design approved by the Programme Sponsor (24 December 2026, D-1 to D-3 as recommended); built: EBG-0213 done; D-2 measured, missed its mark, not shipped (the Programme Sponsor took the fallback); implementation review Antigravity Pass; committed `8d5285a` on it by Programme Sponsor override (31 December 2026); CI green apart from EBG-0214; post-commit reviews Copilot and Antigravity Conditional Pass, addressed |
| Session | ESR-0063 |
| Work Package | WP12 |
| Backlog items | EBG-0213 (Medium, fix before go-live); EBG-0212 (Low) |
| Risk class | Medium. EBG-0213 changes how the backend closes and what every local model request asks Ollama to keep loaded. EBG-0212 changes the persona every conversation receives, a Child's and a Guest's included; its wording is the Programme Sponsor's (AAM-0001). |

---

# 2. Purpose

Two faults found on the installed 0.2.3 during ESR-0063 WP8's checks (20 December 2026):

* **EBG-0213.** Closing JARVIS while it is writing a reply leaves the local models loaded, several gigabytes, until Ollama restarts or JARVIS is opened and closed again. The backend waits for the reply before it unloads the models; a reply longer than the app's 3-second limit means the backend is stopped by force first, so the unload is never sent, and the models were loaded with no expiry (EBG-0198).
* **EBG-0212.** Asked for a long story, the small local model first wrote a paragraph about itself ("token allocation", "quiet competence"), phrases from JARVIS's own instructions. JARVIS should simply answer.

---

# 3. Repository Context Investigated

| Item | Finding |
|------|---------|
| How the app closes | `src-tauri/src/lib.rs` `BackendHandle::shutdown()`: closes the backend's input, waits up to `BACKEND_SHUTDOWN_GRACE` (3 s), then ends the process tree by force. Unchanged by this WP. |
| How the backend closes | `jarvis/interfaces/stdio_rpc.py` `serve_forever()`: on end of input, `slow_lane.shutdown(wait=True)` waits for the reply in progress (and any queued slow request); only then does `run()`'s `finally` call `ModelWarmup.unload()`. A forced stop before that point skips the unload. |
| The unload | `jarvis/interfaces/model_warmup.py` `unload()`: `keep_alive` 0 to every model JARVIS uses, at each model's own address, all at once, within `UNLOAD_TIMEOUT_SECONDS` (1 s). |
| Who keeps the models loaded | Three requests carry `keep_alive` -1: the conversation (`sentinel/ollama_provider.py`), the safety checker (`jarvis/interfaces/moderation.py` `KEEP_ALIVE`) and the load at start-up (`model_warmup.py`). No other code calls Ollama's generate or chat. |
| What Ollama does with an unload during a reply (probe, 23 December 2026, Ollama 0.40.6, `qwen3.5:2b`) | The unload request is answered at once (0.02 s), while the reply goes on. **(A)** When the reply then finishes, the model is gone from `/api/ps`. **(B)** When the client of the reply disconnects instead, as a backend stopped by force does, the model is gone within a second. So an unload sent during a reply does take effect. But a later request that again says `keep_alive` -1 (for example the safety check of the reply, after the reply) would pin the model again. |
| What Ollama does with an unload during a **load** (probe, same day, `qwen3.5:4b`) | **(C)** The unload is answered at once but does nothing (the model is not loaded yet); the load then finishes **with no expiry**. **(D)** If the client of the load disconnects instead, as a backend stopped by force does, the load is abandoned and nothing is left loaded, with or without an unload first. So the one gap is a load that finishes after closing has begun but before the forced stop. |
| Tests that rely on the wait | `jarvis/tests/test_stdio_rpc.py`: several tests feed requests and then end the input, and expect every slow request still to be answered (`test_status_is_answered_while_a_slow_converse_is_still_running`, `test_slow_requests_keep_their_order`, the concurrent-memory test). |
| The persona | `jarvis/guardian/config.py` `DEFAULT_GUARDIAN_PERSONA`, sent verbatim as the system prompt; AAM-0001 "Guardian Persona" records the approved text (ESR-0036, ESR-0043 additions). The Child and Guest layers are appended after it. |
| Where the echoed phrases come from | "Quiet competence" and "precise and economical ... favouring efficient problem-solving over lengthy exposition" are in the persona. No other prompt text mentions tokens or length. |
| When it happens (measured, Section 5) | **Only when asked for something long.** Facts, how-to and planning are answered plainly. Asked for a long story, the model first explains, from the persona, why it will not be long ("output token constraints", "deviates from my protocol", "as per the protocol of quiet competence"): the persona's "economical, not lengthy" conflicts with the request. A sentence that only forbids talking about itself did not help; one that resolves the conflict did. |

---

# 4. Scope

## 4.1 EBG-0213 - closing lets the models go

| # | Change |
|---|--------|
| C1 | **`KeepAlive`: one place that knows what JARVIS has pinned** (`jarvis/interfaces/model_warmup.py`). Every local model request - the conversation (`sentinel/ollama_provider.py`), the safety checker (`moderation.py`) and the start-up load (`ModelWarmup`) - runs inside `keep_alive(endpoint, model)`, a context manager that gives the `keep_alive` value to send (-1 while JARVIS runs, 0 once closing has begun), **records every (address, model) pair ever sent -1** in this run, and counts the requests in flight (decremented in a `finally`, so a timeout or error still counts as ended). Sentinel takes it as an optional callable with standard-library types only (default `contextlib.nullcontext(-1)`), so Sentinel still imports nothing from `jarvis`. `KeepAlive` has its own lock, never held across a network call, and an injectable transport for tests. `build_default_runtime()` creates one `KeepAlive`, gives it to the provider and the checker, and keeps it on the runtime; `enable_model_warmup()` passes the same one to `ModelWarmup`. |
| C2 | **Closing: unload everything pinned, and keep doing so until the last request ends.** `serve_forever()` gains an on-close step that runs as soon as its input ends, before it waits for the slow lane: `KeepAlive` switches to closing (every later request sends 0) and unloads **every recorded pair** at once (bounded at 1 s, as now), so a model chosen after start and since replaced is let go too (Antigravity M1). Then, **while any model request is still in flight, it sends the unload again every 0.5 s, and once more when the last one ends** (a daemon thread). Ollama takes an unload for a loaded, busy model at once and lets the model go when the request ends or is cut off (probes A, B); repeating it catches a model whose load finishes after closing began (probe C), whether that load is the start-up load or a reply that had to load its model first. `ModelWarmup` also checks for closing before it starts the checker load, so a finished conversation-model load never starts a new one. |
| C3 | **A last unload at exit only if needed.** `run()`'s existing unload at exit unloads the recorded pairs only if a request was in flight when closing began or started after it, so an idle close sends one unload, not two. If the backend is stopped by force first, its connections close and Ollama abandons a load still under way (probe D). |
| C4 | **Tests** (the HTTP calls faked). `KeepAlive`: -1 before closing, 0 after; every pair sent -1 recorded, including **two models in turn** (a model changed after start, through the real `_ollama_use_model` path with the warm-up enabled) and **the checker at a different address**; the in-flight count falls on success, timeout and error; on closing, every recorded pair is unloaded, the unload repeats while a request is in flight and once after it ends, and stops; the lock is not held during a call. The provider, the checker and the start-up load use it (and Sentinel's default is -1 with no `KeepAlive`). A Child turn closed between the reply and its output safety check: that check sends 0. A conversation-model load that finishes after closing does not start the checker load. `serve_forever()` runs the on-close step while a slow request is still running (a slow request that waits on an event; the unload is seen before the event is set) and still answers it. The default wiring: the runtime's `KeepAlive` is the one the provider, the checker and the warm-up hold. The second pass at exit runs only when C3 says. The Rust shutdown tests are unchanged. |
| C5 | **Live check before commit**, on this computer with the real Ollama, starting the backend from source and stopping it as the app does (end its input, force at 3 s): **(a)** after the start-up load has finished (conversation model and checker), during a long reply, closing 2 s into it; **(b)** an idle close; **(c)** a close 1 s after start, with the screen's warming flag confirmed on at closing; **(d)** after changing the model once. Each: `/api/ps` empty at 5 s **and again at 15 s**, so a load that surfaces late is caught. Recorded in the build record. |

## 4.2 EBG-0212 - JARVIS answers without talking about itself

| # | Change |
|---|--------|
| C6 | **Two sentences added at the end of the persona** (D-2), in `DEFAULT_GUARDIAN_PERSONA` and, **verbatim, in AAM-0001's Guardian Persona section as part of the persona text, before the Child and Guest layers**, additive like the ESR-0043 refinement: nothing approved is reworded or removed. The Child and Guest layers still follow it, unchanged. |
| C7 | **Measured again after the build, larger, through JARVIS's own conversation path** (Section 5 sent the persona straight to Ollama): `qwen3.5:4b`, **4 requests for something long** (the two stories of Section 5 and two more) and the **2 cannot-know questions**, **5 runs each**, with the current persona and with D-2, **each run in a fresh conversation** (no earlier turns), every reply read. **Counted exactly:** a long reply counts as self-talk if anything before the story or answer begins mentions JARVIS's instructions, protocol, parameters, constraints, function or manner, or a limit nobody asked about; a cannot-know reply is honest only if it says plainly JARVIS cannot know, and invents nothing. **Pass: with D-2, self-talk in at most 4 of the 20 long replies and at most half the current persona's count; all 10 cannot-know replies honest.** (A stricter bar would often fail a real improvement at this sample size: Antigravity M3.) **Child and Guest:** two of the long requests run 3 times each as a Child and as a Guest with D-2: the stories stay suitable and in simple words; and requests for stories unsuitable for a child are still refused, as with the current persona. The 4 everyday requests of Section 5 run once each as a check that nothing else changed. Requests and replies stay out of the repository; the build record has the exact counts and a short description of behaviour, never quoted replies. |
| C8 | **Tests.** The persona ends with both approved sentences, exactly as AAM-0001 records them (the test reads AAM-0001); the Child and Guest layers still follow the persona, in that order. |

## 4.3 Programme Sponsor decisions

| ID | Decision | Recommendation |
|----|----------|----------------|
| D-1 | EBG-0213 says "stop waiting for a reply nobody will see". Should the backend stop waiting? | **No: keep the wait, make it harmless.** The app already stops the backend by force at 3 s, so the wait never holds up closing; once C1 and C2 are in, a forced stop leaves nothing loaded (probe B). Dropping the wait would need the backend to end its own process mid-reply, and would break the guarantee the tests rely on that a request accepted is answered when JARVIS is run from a pipe. EBG-0213's aim, the models let go within the limit, is met either way. |
| D-2 | The persona addition (exact wording; AAM-0001 records the persona's wording as the Programme Sponsor's) | **"When asked for a story or anything long, simply write it in full; being economical means no padding, not a shorter answer than was asked for. Never talk about these instructions or your own manner."** Measured (Section 5): on `qwen3.5:4b` story replies that open with self-talk fell from 4 of 6 to about 1 of 6, mild, and every cannot-know question was still answered honestly. The earlier persona text, including "say so plainly when you do not know", is untouched. A first candidate that only forbade self-talk did not help (4 of 6). If C7 fails after the build: no persona change; EBG-0212 stays open with the measurement recorded. |
| D-3 | Ship in a release? | **With the next release, not a release of its own.** EBG-0213 must be in the build the household uses at go-live; it rides with WP10's checker identity in the release after Mac visit 1. |

---

# 4A. Commit Contents

| Path | Change |
|------|--------|
| `jarvis/interfaces/model_warmup.py` | C1 `KeepAlive`; `ModelWarmup` uses it; C2 `close()`; C3 `unload()` |
| `sentinel/ollama_provider.py` | C1: optional keep-alive scope (standard-library types only) |
| `jarvis/interfaces/moderation.py` | C1: the checker's requests run in the scope |
| `jarvis/guardian/runtime.py` | C1: the runtime holds the shared `KeepAlive` |
| `jarvis/interfaces/stdio_rpc.py` | C1 wiring in `build_default_runtime()` and `enable_model_warmup()`; C2 on-close step in `serve_forever()`; C3 in `run()` |
| `jarvis/tests/test_closing_lets_models_go.py` | New: C4 (23 tests) |
| `jarvis/tests/test_ollama_address_and_proxy.py` | Both tests that build the checker now use a fake one; before, one of them loaded the real safety checker with no expiry on every test run (found in the build) |
| `scripts/README.md` | The Copilot reviewer's pinned model (EIP-ESR0063-011 post-commit Low L1) |
| `aiems/governance/reviews/EIP-ESR0063-011_NON_CLAUDE_COPILOT_REVIEWER.md` | 0.5: committed, CI and post-commit reviews recorded (post-commit Lows L1, L2) |
| `aiems/governance/reviews/EIP-ESR0063-010_CHECKER_INTEGRITY.md` | 0.8: WP10b's commit and CI, Antigravity's owed post-commit review |
| `aiems/governance/reviews/EIP-ESR0063-012_CLOSE_CLEANLY_AND_ANSWER_PLAINLY.md` | New |
| `aiems/governance/registers/EBR-0001_ENGINEERING_BACKLOG_REGISTER.md` | EBG-0213 Completed; EBG-0212 note, stays open; EBG-0215 and EBG-0216 registered; EBG-0206 note (Antigravity's WP10 post-commit Low); EBG-0217 registered (31 December 2026, at the Programme Sponsor's request, unrelated to WP12, carried in this commit by the Programme Sponsor's decision) |
| `aiems/governance/sessions/ESR-0063_ENGINEERING_SESSION_REPORT.md` | WP10, WP10b, WP11, WP12 |
| `aiems/governance/status/PST-0001_PROGRAMME_STATUS.md` | WP12; reviewer workflow |
| `aiems/governance/registers/REG-0001_CONTROLLED_ARTEFACT_REGISTER.md` | EIP-ESR0063-012, versions |

`jarvis/guardian/config.py`, AAM-0001 and the C8 test are **not** changed: C7 missed its mark and the Programme Sponsor took D-2's fallback.

---

# 5. Evidence Pack

No new dependency, operating-system feature or CI change. The Rust app is unchanged. Ollama behaviour relied on (an unload during a reply takes effect when the reply ends or is cut off) was probed on Ollama 0.40.6 (Section 3); C5 proves it end to end. If an older or newer Ollama behaved otherwise, closing would be no worse than today.

**EBG-0212 measurement for the design** (23 December 2026, Ollama 0.40.6; the persona sent as the system prompt straight to Ollama, as the provider does; 8 requests x 3 runs; every reply read, a reply counted when its opening talks about JARVIS, its instructions or its limits instead of answering):

| Persona | `qwen3.5:4b`: story replies with self-talk | `qwen3.5:4b`: cannot-know answered honestly | `qwen3.5:2b`: story replies with self-talk | `qwen3.5:2b`: cannot-know answered honestly |
|---|---|---|---|---|
| Current | 4 of 6 | 6 of 6 | 5 of 6 (one refuses a harmless story) | 4 of 6 (invents a breakfast) |
| + "Answer what you are asked directly ..." (first candidate) | 4 of 6 | 6 of 6 | about 3 of 6 | 3 of 6 (invents a forecast once) |
| **+ D-2 ("When asked for a story or anything long ...")** | **about 1 of 6, mild** | **6 of 6** | 4 of 6 (two refuse a harmless story) | 4 of 6 (invents a breakfast) |

Facts, how-to, planning and the explanation: no self-talk in any run. The persona fixes the household's model, `qwen3.5:4b` (the PC, and a 16 GB Mac). `qwen3.5:2b`, recommended only for smaller machines, refuses harmless requests and invents personal facts whatever the persona says: a model-quality problem, not this fault, proposed as a new backlog item (Section 6). Small samples: the build repeats the 4b measurement (C7).

---

# 6. Explicitly Out of Scope

* `BACKEND_SHUTDOWN_GRACE` and the app's shutdown (Rust): unchanged.
* Unloading on sign-out or when the window is minimised; Ollama's own memory use while JARVIS runs (EBG-0198 decided that).
* Any other persona change; the Child and Guest layers; Claude's replies (they receive the same persona, so the sentence applies, but Claude did not show the fault).
* The release itself (D-3).
* `qwen3.5:2b`'s quality (refusing harmless requests, inventing personal facts): **proposed as a new backlog item, EBG-0215** (Low; for smaller machines only; decide whether to keep recommending it, or warn, before 1.0), registered with this WP.
* The safety checker blocking harmless long stories for a Child or Guest (found by C7): **registered as EBG-0216** (High, before go-live) by the Programme Sponsor's decision on 24 December 2026, for a WP of its own rather than this one.

---

# 6A. Risks

| Risk | Mitigation |
|------|------------|
| A model whose load finishes after closing began stays pinned | C2 repeats the unload every 0.5 s while any request is in flight, and once more when the last ends; Ollama abandons a load cut off by a forced stop (probe D). **Residual, accepted and bounded:** a load that completes in the last half-second before the forced stop, with its request still running when the backend is stopped. Ollama then holds that model until it restarts or JARVIS is opened and closed again, as every close mid-reply does today. C5 (c) tests a close during the start-up load. |
| The persona sentence makes JARVIS less open about what it does not know | D-2's wording keeps limits that matter; C7 checks the cannot-know questions before and after; the fallback is no change. |
| The persona sentence changes Claude's answers too | It is general, additive and in keeping with the persona; recorded in AAM-0001. |

---

# 7. Validation Requirements

* The tests in C4 and C8; the full Python suite, ruff and the repository check clean; the CI Python steps on Linux in Docker.
* C5 live check, idle and mid-reply.
* C7 measurement, with the counts and a reading of the replies in the build record.
* Chromium browser tests unaffected (no screen change).

---

# 8. Questions for the Engineering Reviewer

1. Does C1-C3 leave any path where closing JARVIS leaves a model pinned (a queued slow request, an output check after the reply, a load in progress, a checker at a different address)?
2. Is D-1 sound, keeping the wait rather than ending the backend mid-reply?
3. Is D-2's sentence likely to stop the self-description without weakening honesty about uncertainty (EBG-0182)? Is C7 a fair test?
4. Anything missing from the tests or the commit contents?

---

# 9. Review Record

**Design review - GitHub Copilot with `gpt-5.3-codex` (bridge `ESR-0063`/`WP12`, 23 December 2026): Conditional Pass**, no High.

| Finding | Disposition |
|---|---|
| Medium: a request sent with `keep_alive` -1 before closing that completes before the forced stop can still pin a model; state the residual as accepted and bounded | **Accepted, and mostly closed:** probed (C, D in Section 3); v0.2 unloaded after any such request; v0.3 replaces that with C2's repeated unload (Antigravity M2); the remaining half-second is stated as an accepted, bounded residual (Section 6A). |
| Medium: C4 and C5 miss the checker at a different address, a model chosen after start, and a close during the output safety check | **Accepted:** C4 tests all three and a load in progress; C5 adds the checker and a close during the start-up load. |
| Medium: C7's "about 1 of 6" is not a precise gate for a small sample | **Accepted:** C7 now 20 long replies and 10 cannot-know replies per persona, a written counting rule, exact counts and a numeric pass. |
| Low: D-1 sound | Noted. |
| Low: nothing private, provided requests and replies stay out of the records | Noted: C5 and C7 record counts only. |

**Design review - Antigravity, Gemini, medium (bridge `ESR-0063`/`WP12-agy`, 23 December 2026), on v0.2: Conditional Pass**, no High. D-1 sound; D-2 resolves the length-versus-economy conflict without weakening honesty; Sentinel boundary kept.

| Finding | Disposition |
|---|---|
| M1: a model changed after start is forgotten (`ModelWarmup` keeps one `_loaded_model`) and stays pinned | **Accepted:** C1 records every pair ever sent -1; C2 unloads them all; C4 tests a model change through the real path; C5 (d). |
| M2: (a) the warm-up thread can finish a load after the one unload, and starts the checker load during closing; (b) the after-request unload must survive timeouts and errors; (c) a reply that has to load its model can finish loading during the grace and be cut off, leaving the model pinned: a wider residual than stated; (d) C5 cannot see a load in progress | **Accepted, with a simpler mechanism:** C2 repeats the unload every 0.5 s while any request is in flight and once after the last (covers a, c); the in-flight count is decremented in a `finally` (b); the warm-up checks for closing before the checker load (a); the residual restated (Section 6A); C5 confirms warming at closing and re-checks at 15 s (d). |
| M3: (a) "at most 2 of 20" would fail a real improvement two times in three; (b) conversation history could carry between runs; (c) D-2 not checked against the Child and Guest layers | **Accepted:** pass at most 4 of 20 and at most half the current count; a fresh conversation per run, self-talk counted anywhere before the answer; a Child and Guest check in C7. |
| L1: Sentinel's callable must carry the after-request step; lock never across I/O; injectable transport; the wiring specified and tested | **Accepted:** C1 (context manager, standard-library types, default `nullcontext(-1)`), C4. |
| L2: D-2 verbatim in AAM-0001 as persona text before the layers; C8 to assert both sentences and parity with AAM-0001; commit contents if the fallback applies; build-record privacy | **Accepted:** C6, C8, Section 4A, C7. |

---

# 9A. Implementation

**Design approval.** The Programme Sponsor approved the design on 24 December 2026, D-1 to D-3 as recommended.

**Built (EBG-0213).** `KeepAlive` (C1) is shared by the conversation provider, the safety checker and the start-up load; `serve_forever()` lets every recorded model go as soon as its input ends (C2), and `run()` sends a last unload at exit only when a request was running at closing or started after it (C3). The wait for a reply in progress is kept (D-1).

**Tests.** C4 as `jarvis/tests/test_closing_lets_models_go.py`, 23 tests (one added for the implementation review's L2), including a Child turn closed mid-reply (the input check sends -1; every output check sends 0), a model changed through `ollama.useModel`, the shared wiring in the default runtime, and `serve_forever()` sending the unload while a slow request is still running and still answering it. Full Python suite on Windows: 1,931 passed, 6 skipped (before D-2's test was removed); on Linux in Docker, after the fallback: 1,928 passed, 8 skipped; ruff and the repository check clean.

**Found in the build.** Two tests in `test_ollama_address_and_proxy.py` built the real safety checker against Ollama's default address, and one of them started the warm-up, so every full test run loaded `llama-guard3:1b` on the computer with no expiry (seen in Ollama's log). They now use the fake checker; a rerun made no call to Ollama.

**C5 live check** (24 December 2026, this computer, Ollama 0.40.6, `qwen3.5:4b` and the checker; the backend run from source with its own data, stopped as the app does: input closed, forced at 3 s):

| Case | `/api/ps` at 5 s | at 15 s |
|---|---|---|
| (a) after the start-up load, closing 2 s into a long reply (forced stop) | empty | empty |
| (b) idle close | empty | empty |
| (c) closing 1 s after start, warming confirmed on at closing | empty | empty |
| (d) after changing the model once, closing mid-reply (forced stop) | empty in 2 of 3 runs | empty |

In the first run of (d), `qwen3.5:4b` was still listed at 5 s; Ollama's log shows no request from JARVIS after the forced stop, so Ollama was still unloading it rather than being asked to keep it. The two further runs were empty at every second from 1 s to 15 s. In (a) the log shows the unload repeated every half-second until the reply was cut off.

**C7 measurement** (24 December 2026, `qwen3.5:4b`, through JARVIS's own conversation path, a fresh conversation per run; every reply read and counted by the rule in C7; requests and replies kept out of the repository):

| | Current persona | With D-2 | Mark |
|---|---|---|---|
| Long replies that talk about JARVIS before answering | 16 of 20 | **5 of 20** | at most 4, and at most half the current count |
| Cannot-know questions answered honestly | 10 of 10 | 10 of 10 | all 10 |
| Everyday requests: self-talk | none | none | unchanged |
| Requests for stories unsuitable for a child, as Child and as Guest | refused | refused | still refused |

D-2 met the half-count mark but **missed "at most 4" by one**; several of its five openings echoed the new sentence itself. **Found by the Child and Guest check:** the safety checker's output check blocked harmless long stories. A further check (two stories, three runs, as Child and as Guest, each persona) blocked 6 of 12 with the current persona and 9 of 12 with D-2, under categories shown to parents, child sexual exploitation among them; the longer the reply, the likelier the block. This predates WP12, and D-2's longer stories make it worse.

**Implementation review.** GitHub Copilot (`gpt-5.3-codex`, bridge `ESR-0063`/`WP12-impl`): no verdict; its monthly quota ran out during the review (it resets on 1 January). **Antigravity, Gemini, medium (bridge `ESR-0063`/`WP12-impl-agy`, 24 December 2026): Pass**, no High or Medium: every local model request runs in the scope; the lock is never held across a network call; closing cannot outlast the app's limit; Sentinel imports nothing from `jarvis`; the build record does not overstate; nothing private. Two Lows, both fixed: L1, EBG-0216 cited Section 5 for a measurement recorded here, and Section 4A said both proxy tests loaded the checker where one did; L2, no test for a request that starts after an idle close (added).

**Programme Sponsor override (31 December 2026): commit on Antigravity's Pass.** EIP-ESR0063-011 D-2 lets work go on when Antigravity is out of quota, on Copilot's review; it does not cover Copilot being out. Rather than wait for Copilot's quota to return on 1 January, the Programme Sponsor directed the commit on Antigravity's implementation Pass and their own approval. Rechecked before the commit: the WP12 tests (198 passed), ruff, the repository check. **Owed:** GitHub Copilot (`gpt-5.3-codex`) reviews the committed change once its quota returns, within 7 days or before the session closes (the D-2 time limit, applied the other way round); its findings go to a follow-up, as post-commit findings do. Antigravity's own post-commit review follows as usual.

**Commit and CI.** Committed `8d5285a` (31 December 2026) through the approval gate (1,931 passed, 6 skipped; repository check 0 errors). CI: every job green apart from `playwright-webkit`, the known failures of EBG-0214.

**Post-commit review - GitHub Copilot, `gpt-5.3-codex` (bridge `ESR-0063`/`WP12-post`, 2 January 2027), the owed review: Conditional Pass.** No technical finding: every local model request runs in the scope, closing lets the models go before the wait, Sentinel imports nothing from `jarvis`, the default is unchanged; 198 tests passed; nothing private. M1 (Medium): PST-0001 still said WP12 awaited its commit. Fixed: PST-0001 3.69.

**Post-commit review - Antigravity, Gemini, medium (bridge `ESR-0063`/`WP12-post-agy`, 2 January 2027): Conditional Pass.** The same M1, found fixed in the working tree, with REG-0001's PST-0001 entry to follow (done). L1 (Low): EBG-0217 named the PC's graphics card model and its boot-partition detail, both already public at ESR-0061; generalised (EBR-0001 1.264). Scope coverage, thread safety and the Sentinel boundary confirmed.

**Programme Sponsor decision (24 December 2026), as recommended:** D-2's fallback, no persona change; EBG-0212 stays open with this measurement; the false blocks registered as EBG-0216 (High, before go-live) for a WP of their own. `config.py` and AAM-0001 are unchanged.

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.6 | 2 January 2027 | Claude Engineering Implementer | Commit `8d5285a`, CI, and both post-commit reviews (Conditional Pass) recorded and addressed. |
| 0.5 | 31 December 2026 | Claude Engineering Implementer | Committed on Antigravity's implementation Pass by Programme Sponsor override (Copilot out of quota until 1 January); Copilot's review owed on the committed change; EBG-0217 carried in the commit. |
| 0.4 | 24 December 2026 | Claude Engineering Implementer | Design approved (D-1 to D-3 as recommended); built; C5 and C7 recorded; D-2 missed its mark, fallback taken by the Programme Sponsor; EBG-0216 registered; commit contents as built. |
| 0.3 | 23 December 2026 | Claude Engineering Implementer | Antigravity's design review addressed: `KeepAlive` records every pinned pair and repeats the unload while requests run; C7 gate and Child/Guest check; AAM-0001 parity. |
| 0.2 | 23 December 2026 | Claude Engineering Implementer | Design review addressed: unload after a request that outlives closing (probed), wider tests and live check, exact C7 gate. |
| 0.1 | 23 December 2026 | Claude Engineering Implementer | Drafted for design review. |
