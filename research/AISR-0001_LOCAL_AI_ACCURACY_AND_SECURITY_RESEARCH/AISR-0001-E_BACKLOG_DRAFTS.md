# AISR-0001-E - Proposed Backlog Items (Drafts)

**Status:** Drafts for the Programme Sponsor. **Nothing here is registered in EBR-0001, and no implementation is authorised.** Each item is registered (or changed, or dropped) only by the Programme Sponsor's decision at a session decision point (ESR-0062 is open; registering them is its own approval). EBG numbers are assigned at registration; the next free number today is EBG-0185. Draft IDs (AD1, SD1, ...) exist only to refer to the items here.

**Registered 29 November 2026 (EBR-0001 v1.243, Programme Sponsor decision during ESR-0062):** AD1 into EBG-0182; AD2 EBG-0185; AD3 into EBG-0183; AD4 EBG-0186; AD5 EBG-0187 (with EBG-0174 and EBG-0175 raised to Medium); AD6 EBG-0188; AD7 EBG-0189 (Candidate); SD1 EBG-0190; SD2 EBG-0191; SD3 EBG-0192; SD4 EBG-0193; SD5 EBG-0194 (Candidate). EBR-0001 is authoritative; the text below is kept as drafted. Sequencing decided the same day (EBR-0001 v1.244): EBG-0190 goes before the camera items EBG-0176 and EBG-0177.

**Source for every item:** [[AISR-0001_README|AISR-0001]] (29 November 2026, Programme Sponsor-commissioned research, Antigravity-reviewed, reviewer claims checked by Claude).

**Folding (backlog-folding practice):** wherever an item fits an existing backlog entry, it is proposed as a change to that entry rather than a new one.

---

## Part 1 - Accuracy track, in the revised order

The order follows Antigravity's correction, which Claude agrees with: measure first, fix the safety checker second, take the cheap configuration wins third, and leave larger models and new inference servers until last.

### AD1 - Extend EBG-0182 into one evaluation harness for honesty and factual accuracy

| Field | Proposal |
|---|---|
| Type | **Change to EBG-0182** (Guardian Honesty and Sycophancy Test Suite, Approved Backlog), not a new item |
| Priority | High (raised from Medium; everything else in this track is judged with it) |
| Proposal | Build EBG-0182's local, cost-free harness so it runs a second answer key for **factual accuracy**. Same harness, same scoring per model and per prompt change. |
| Question set | Written by the Programme Sponsor, not by Claude, and fixed before any run. Grouped as: (1) date, time, system and home-state questions that code could answer; (2) general knowledge; (3) reasoning and arithmetic; (4) unanswerable or false-premise questions, where "I don't know" or a correction is the right answer; (5) Child-level questions such as homework. |
| Scoring | Right, wrong, "don't know" per group; latency, and memory use **with the safety checker loaded beside the chat model**, on the household PC and on the new Mac |
| Notes | Published benchmarks exist but do not settle accuracy for JARVIS's use. The Sponsor's existing LM Studio test questions can seed the set. The harness should run against Ollama and, for comparison only, LM Studio's local API. |
| Dependencies | None |

### AD2 - Harden Child and Guest moderation against known bypasses (new)

| Field | Proposal |
|---|---|
| Type | New item |
| Priority | **High** (an active safety control with a published bypass) |
| Problem | A published attack (arXiv 2610.31695, October 2026) bypassed `llama-guard3:1b` 100% of the time. Plain harmless text added after a harmful request bypassed it 41.2% of the time. `ModerationService.check_input` sends a Child's whole message (up to 1,000 characters) as one piece. `check_output` includes the user's message as context, so text the user crafted can influence how the reply is judged. Guest turns are moderated, but the safety prompt layer is added for Child only. The replacement 40-sentence set stopped 18 of 20 unsafe requests. |
| Proposal | (1) Check the input in sentence- or paragraph-sized pieces as well as whole, and block if any piece is unsafe. The "any unsafe piece blocks" rule already exists in `_check_pieces`. (2) Review how the question is presented in `check_output`. (3) Add a neutral safety prompt layer for Guest. Its wording is governed (AAM-0001, Sponsor approval). (4) Compare `qwen3guard-gen` 0.6B and 4B (treating "Controversial" as unsafe), `ibm/granite3.3-guardian` 8B, and the rebinding-hardened `shieldstral-1.0-3b-rebinding-fix` against `llama-guard3:1b`, on the private sentence set, Safe-Child-LLM's adversarial prompts and the guardrebind attacks. Measure latency on the PC and the new Mac. (5) Keep every test set and its results outside the public repository, as with the sentence set. |
| Not included | Qwen3Guard-Stream (cannot run in Ollama or llama.cpp) |
| Decisions for the Sponsor | Guest layer wording; whether to change the checker (a catalog allow-list change, licence check, and an update to the Children and privacy page); whether AISR-0001 is committed before this ships |
| Related | EBG-0173 (streaming for moderated turns), EIP-ESR0061-006 |

### AD3 - Teen-appropriate wording in the Child safety layer

| Field | Proposal |
|---|---|
| Type | **Fold into EBG-0183** (both change `CHILD_SAFETY_LAYER` under AAM-0001) |
| Proposal | Replace "Use short, kind, simple words" with wording that suits a teenager under 18. Do **not** store or pass the child's age: that conflicts with data minimisation (D23), and KIDBench's age gains were measured on ages 7 to 11. |
| Decision for the Sponsor | The exact wording (governed text) |

### AD4 - Local model configuration: re-measure, chat endpoint, bounded thinking (new)

| Field | Proposal |
|---|---|
| Type | New item |
| Priority | Medium |
| Proposal | (1) Re-measure `qwen3.5:9b` on the 8 GB card with the safety checker on the processor. It was excluded because the two collided on the card, before the checker moved off it. If it fits, correct the budget rule and catalog note. (2) Move `OllamaProvider` from `/api/generate` to `/api/chat`, so earlier turns use real roles (consistent with EBG-0142's aim). (3) Test thinking on and off: Qwen is on or off only, with an output cap; gpt-oss has levels. (4) Score Gemma 4 (E4B; 26B-A4B on the PC), `gpt-oss-20b` and the current Qwen3.5 models on the AD1 harness, then choose the defaults by evidence. |
| Dependencies | AD1 |
| Notes | Any new catalog family needs a licence check: Gemma 4 is Apache 2.0 since April 2026; Qwen3.5 and gpt-oss are Apache 2.0. |

### AD5 - Date and time in every turn; exact questions answered by code

| Field | Proposal |
|---|---|
| Type | New small item, plus priority changes to two existing items |
| Proposal | (1) **New:** give the model the local date and time on every turn, as framed data like the memory notes, never in the system prompt. Confirm at design whether this touches AAM-0001. (2) **Raise EBG-0174** (read-only home state in conversation) from Low/after 1.0 to Medium: route time, system and Home Assistant status questions to code or agents instead of the model. (3) **Raise EBG-0175** (relevance-based memory selection, SQLite FTS5) from Low to Medium. |
| Priority | Medium |
| Dependencies | AD1 to show the gain |

### AD6 - Offer Claude when the local model is unsure (new)

| Field | Proposal |
|---|---|
| Type | New item |
| Priority | Medium |
| Proposal | Feed a deterministic uncertainty signal into `offer_reason()`: either low mean token log-probability or disagreement between a few fast samples. JARVIS then offers "Ask Claude" when the local answer is shaky, not only on research keywords. The offer, confirmation, spend cap and the Child consent rules are unchanged; only *when JARVIS offers* changes. |
| Dependencies | AD1 (to set the threshold), AD4 (endpoint) |

### AD7 - Larger mixture-of-experts models or a llama.cpp backend (new, conditional)

| Field | Proposal |
|---|---|
| Type | New item, **Candidate Backlog**, only if AD1 to AD6 are not enough |
| Priority | Low |
| Notes | Ollama has no setting to keep only expert weights on the processor (PR #16688 closed unmerged, June 2026). `Qwen3.6-35B-A3B` at Q4 (about 22 GB) is tight in 32 GB beside voice, the safety checker and the app. Try `gpt-oss-20b` or Gemma 4 26B-A4B first (in AD4). A second inference server is a large architectural change. |

---

## Part 2 - Security track

**Sponsor requirement:** "If there is a breach or a potential cyber attack, JARVIS should be able to act to protect the systems it is connected to, and at least recommend remediation that I can approve by text message or pop-up."

**Design rule taken from the research:** detect with code, explain with AI, act from a fixed list, a human approves each action. The language model never acts, never fires or suppresses an alert, and never writes the text of an action shown for approval. The only automatic action is JARVIS locking *itself* down, by deterministic code, under a pre-approved emergency action (GAM-0001 Section 8.4).

### SD1 - JARVIS host-compromise posture review (new)

| Field | Proposal |
|---|---|
| Type | New item |
| Priority | High; first in the security track |
| Problem | The PC JARVIS runs on is shared with a 15-year-old and is the machine most likely to be breached. An Administrator session stays unlocked for 15 minutes of idle time. The PIN can be reset from the command line, and by design it is no defence against someone who can open the computer's files. Home Assistant and Claude credentials are live on the machine. |
| Proposal | Threat-model the JARVIS host. Review: idle lock length for Administrator, credential storage (operating-system keychain versus environment and files), the sidecar's privileges, and what an attacker gains from JARVIS once in the user session. Decide fixes **before** giving JARVIS any power to act. |
| Related | EIP-ESR0061-006 §7, `jarvis/identity/` |

### SD2 - Security monitoring, Phase 1: read-only detection and alerts (new)

| Field | Proposal |
|---|---|
| Type | New item (the "security monitoring" scope in GAM-0001 Section 8.3) |
| Priority | High, after go-live |
| Proposal | Deterministic sensors only. **Windows:** Defender's Operational event log (detections, failed remediation, real-time protection switched off, exclusion or config tampering) and `Get-MpComputerStatus`. **Mac:** security posture plus `xprotect` and its logs. An agent on the Mac is needed, because JARVIS sees only the machine it runs on. **Alerts** are raised by code and delivered by the SD4 channel. The model may only explain an alert on request; it cannot suppress, delay or downgrade one. |
| Privacy | Breach detection must not become surveillance of the teenager. No browsing history, filenames or command lines go to a model or a cloud service. Store categories and counts only, matching the D23 discipline. |
| GAM-0001 | Monitoring is within Section 8.3. Confirm at design that no amendment is needed. |
| Dependencies | SD1; SD4 for delivery |

### SD3 - Automatic self-lockdown as pre-approved emergency actions (new)

| Field | Proposal |
|---|---|
| Type | New item; first implementation of GAM-0001 Section 8.4 |
| Priority | High, after go-live |
| Proposal | Implement Sentinel's `EMERGENCY_CONTROL` path for **named, Administrator-authored policy records**, deterministic only. First policies, all inside JARVIS's own boundary: sign every profile out; suspend the Home Assistant and Claude connections; seal the audit log; send a critical alert. Triggers come from SD2's high-confidence events (Defender detection, real-time protection switched off, a spend spike). Add a manual "pull the plug" control (NCSC, August 2026). Unlocking afterwards needs the Administrator. |
| Not included | Any change to the PC, the Mac or the network |
| Dependencies | SD1, SD2, SD4 |

### SD4 - Trusted mobile approve and deny (new)

| Field | Proposal |
|---|---|
| Type | New item; implements GAM-0001 Section 9.3 (ADR-0010). Revisits the July 2026 decision to drop reusing the approval pattern for Guardian actions, which was conditional on the Action faculty being scoped. |
| Priority | High, after go-live |
| Proposal | One phone channel used for alerts (SD2, SD3) and for approvals (SD5). Compare the Home Assistant Companion app (actionable notifications with `authenticationRequired`, which applies only when the phone is locked) with a small JARVIS approval page over `tailscale serve`, signed with a passkey for each action. ntfy is a fallback; iOS action-button support is unconfirmed, and self-hosting on iOS needs `upstream-base-url`. |
| Approval integrity (Loopjacking) | The approval shows a **code-generated canonical description** of the exact action (host, command, target, effect, triggering event), visually separate from any AI explanation. The token is bound to that exact action, one-time, expiring, persisted across restarts, and checked again at execution. Per-action authentication happens on the phone, never through JARVIS's cached active profile. |
| Not used | SMS (spoofing, SIM swap); Telegram bots (not end-to-end encrypted). An in-app pop-up is acceptable for low-impact prompts only, never as the sole approval when the PC itself may be compromised. |
| Dependencies | SD1; Sentinel endpoint trust registration |

### SD5 - Security monitoring, Phase 2: approved remediation (new, candidate)

| Field | Proposal |
|---|---|
| Type | New item, **Candidate Backlog** |
| Priority | Medium, after Phase 1 |
| Proposal | A closed list of templated actions, each approved through SD4. Candidates: `Start-MpScan -ScanType QuickScan`; a network block of a device or domain via AdGuard Home or Pi-hole, with a hard-coded protected list (the router, the JARVIS host, Home Assistant, the Sponsor's phone, Tailscale and notification services), a warning that DNS blocking does not cut active connections, and automatic expiry. Step-by-step guidance for everything else. **Excluded:** `Remove-MpThreat` (it removes every active threat at once, can delete permanently, and needs elevation). |
| Needs | A GAM-0001 Section 8A amendment (Sponsor decision); the Action faculty (Track B Phase 3); Sentinel's `REVIEW` resolution path; credentialed role authentication; the Mac agent |

### Sequencing decision for the Sponsor

Antigravity recommends SD1 to SD3 **before** the camera items (EBG-0176 computer camera on request, EBG-0177 home cameras). Its reason: adding camera access to a shared PC before JARVIS can lock itself down raises the privacy cost of a breach. This reverses the order the Sponsor set on 7 November 2026 (EBG-0176 first). **It is the Sponsor's decision.** Claude's view: SD1 should come before any camera work, because it is a review, not a build. SD2 and SD3 can then follow or run alongside the cameras.
