# AISR-0001 - Local AI Accuracy and Security Research

## Research Status

| Field | Value |
|------|-------|
| Research ID | AISR-0001 |
| Title | Local AI Accuracy and Security Research |
| Status | Research Evidence - Not Governance Baseline. Not an AIEMS Controlled Artefact; not registered in REG-0001 (same standing as EE-0001 and HABEI-0001). |
| Date | 29 November 2026 (during ESR-0062, outside its Work Packages) |
| Commissioned by | Programme Sponsor |
| Researcher | Claude (Opus 5.5) |
| Independent reviewer | Antigravity CLI, Gemini 4 Carbon (High), read-only, web search allowed for this run only |
| Backlog effect | None by itself. Proposed backlog items are drafts in `AISR-0001-E_BACKLOG_DRAFTS.md`, registered in EBR-0001 v1.243 on 29 November 2026 as EBG-0185 to EBG-0194, with changes to EBG-0174, EBG-0175, EBG-0182 and EBG-0183 (Programme Sponsor decision). |

## Why this exists

The Programme Sponsor's LM Studio tests showed local models giving inaccurate answers. The Sponsor asked two questions:

1. How can JARVIS's local models be made more accurate on household hardware?
2. After AI conferences on AI security and threat response: should JARVIS detect a breach or attack, act to protect the systems it is connected to, and recommend fixes the Sponsor approves by text message or pop-up?

**Process note.** The standing practice is that open-ended research goes to a non-Claude tool. For this task the Sponsor directed otherwise: Claude researched, and Antigravity (Gemini only, never a Claude model) checked every claim. Claude then checked each reviewer claim that would change a decision before relaying it (table below).

## Files

| File | What it is |
|---|---|
| `AISR-0001-A_ACCURACY_FINDINGS.md` | Claude's findings on local model accuracy, grounding, abstention, tool use and the Child/Guest safety checker, with draft recommendations |
| `AISR-0001-B_SECURITY_FINDINGS.md` | Claude's findings on threat detection, the risks of AI that acts on security events, and approval channels, with a draft assessment |
| `AISR-0001-C_ANTIGRAVITY_REVIEW_OF_ACCURACY_FINDINGS.md` | Antigravity's claim-by-claim review of A (verdict: not reliable enough to plan from as written; priority order wrong) |
| `AISR-0001-D_ANTIGRAVITY_REVIEW_OF_SECURITY_FINDINGS.md` | Antigravity's claim-by-claim review of B (verdict: the pattern is sound, but the concrete design does not fit this household; the JARVIS host's own exposure is underplayed) |
| `AISR-0001-E_BACKLOG_DRAFTS.md` | Proposed backlog items in the revised order, folded into existing items where they fit |

A and B are kept as written before review, so the reviews can be read against them. **Where A or B and a review disagree, the table below records what Claude verified.**

## Headline conclusions (after review and verification)

1. **Accuracy is unmeasured.** No published benchmark settles accuracy for JARVIS's use, so a fixed, Sponsor-written question set comes first. It should share the harness that EBG-0182 already plans.
2. **The Child/Guest safety checker is the most urgent finding.** A published October 2026 attack bypassed `llama-guard3:1b` 100% of the time. Plain harmless text added after a harmful request bypassed it 41.2% of the time. JARVIS checks a Child's whole message as one piece, so the plain-text weakness applies as written. Guest turns are moderated but get no safety prompt layer.
3. **There are cheap accuracy gains in JARVIS's own configuration.** Re-measure `qwen3.5:9b` on the 8 GB PC: the reason it was excluded predates moving the safety checker to the processor. Also: use Ollama's chat endpoint, test bounded thinking, give the model the date and time, route exact questions to code, and select memory notes by relevance.
4. **Security: detect with code, explain with AI, act from a fixed list, a human approves each action.** No autonomous action by the language model. The one exception is automatic **self-lockdown inside JARVIS**, done by deterministic code under a GAM-0001 Section 8.4 pre-approved emergency action. Actions on the PC or network wait for a second phase, which needs a GAM-0001 amendment and the Action faculty.
5. **The JARVIS host is the most likely machine to be breached:** a shared PC, a 15-minute Administrator idle unlock, live connector credentials. Its own posture needs review before JARVIS gets any power to act.

## Verification of reviewer claims by Claude

Result key: **Confirmed** (checked at the source or in code), **Partly**, **Not confirmed** (searched, could not find), **Disputed** (evidence against), **Not checked**.

### Review C (accuracy)

| Reviewer claim | Result | Evidence |
|---|---|---|
| A4/A6 context: a new Mac replaced the M1 Pro (about 21 Nov 2026) | Confirmed | ESR-0061 version history 0.47; EIP-ESR0062-004 (chip and memory not yet recorded) |
| C4 disputed: benchmarks of search grounding on small models exist (CRAG, Search-R1, FreshQA, RAGTruth) | Accepted | Known published papers; not re-fetched |
| Recommendation 4: a prompt-level "I don't know" rule already exists | Confirmed | `jarvis/guardian/config.py`, persona: "say so plainly when you do not know or are not confident" |
| F4: Qwen3Guard-Stream cannot run in Ollama or llama.cpp | Confirmed | Official card requires `trust_remote_code`; community GGUF maintainers report Stream models do not convert |
| A6 nuance: the 2B is the fallback default; setup recommends the 4B on an 8 GB card | Confirmed (by rule) | `jarvis/config/ollama_models.py`: 9B needs a 9.0 GB budget, so an 8 GB card selects the 4B |
| Missed 1: the 9B exclusion on 8 GB rests on co-loading the safety model on the graphics card, which no longer happens | Confirmed, needs re-measurement | Catalog note ("cannot sit beside the safety model"); EIP-ESR0061-003 WP3c measurement (9B 5.2 GB, 41 tok/s); `moderation.py` sets `num_gpu: 0` |
| Missed 1: `"think": False` on every call; chat flattened into `/api/generate` | Confirmed | `sentinel/ollama_provider.py` `execute()` |
| F3: the Child safety layer is added for Child only, not Guest | Confirmed | `jarvis/guardian/runtime.py` `_persona_for()` |
| Missed 2: Gemma 4 is Apache 2.0 | Confirmed | Google Open Source Blog, April 2026 |
| Missed 5: Granite Guardian 3.3 is in Ollama | Confirmed | `ollama.com/ibm/granite3.3-guardian` (IBM namespace, 8B, Apache 2.0) |
| Missed 4: Ollama returns token logprobs | Partly | Present in the client libraries and API types; model support varies |
| A5: Epoch AI SimpleQA Verified 20.4% for Qwen3.6-35B-A3B | Not confirmed | Epoch's model page found, but no score shown in results |
| Recommendation 2: use `think: "low"` on reasoning models | Disputed in part | Levels are documented for gpt-oss; Qwen appears to be on or off only (third-party sources) |
| E2 BFCL figures; KIDGuardLlama release; F2 defence-detail correction | Not checked | |

### Review D (security)

| Reviewer claim | Result | Evidence |
|---|---|---|
| G2: `Remove-MpThreat` cannot target one threat, removes all active threats, needs elevation | Confirmed (targeting and scope) | Microsoft Learn reference: only `-CimSession`, `-ThrottleLimit`, `-AsJob`; "removes all active threats" |
| Preamble: GAM-0001 Section 8.3 already says cyber-security "recommends, detects and monitors but does not perform destructive actions without approval"; §8.4 defines pre-approved emergency actions | Confirmed | `aiems/models/GAM-0001_GUARDIAN_AUTHORITY_AND_BOUNDARY_MODEL.md` |
| Preamble: GIA "process presence" is four engineering apps on Windows only | Confirmed | `jarvis/gia/observability.py` `ENGINEERING_TOOLS` |
| Assessment 3: an AdGuard device block is not "conditionally eligible"; ambiguous safety effect means permanently out of scope | Confirmed | GAM-0001 Section 8A.3 ambiguity rule |
| I3/Overall: 15-minute idle unlock; PIN reset from the command line; the PIN is not a defence against file access | Confirmed | `jarvis/identity/service.py` (`IDLE_LOCK_SECONDS = 15 * 60`); `jarvis/identity/admin_pin.py` docstring |
| Missed D: Home Assistant Companion `authenticationRequired` | Confirmed, with a limit | Exists; requires Face ID or passcode only when the phone is locked |
| G3: macOS has an `xprotect` command tool | Confirmed | Eclectic Light (Nov 2026): `xprotect version`, `sudo xprotect check` (errors on Sequoia 15.8 to 15.8.2) |
| I1: ntfy action buttons work on iOS | Not confirmed | `upstream-base-url` requirement for self-hosted iOS confirmed (ntfy known issues); button support on iOS not found |
| G1 (CrowdSec on Mac/NAT), G4 (Pi-hole per-device groups, UniFi `block-sta`), Defender event IDs, ClickFix, `eslogger`, Objective-See, Santa, osquery, NetAlertX, Telegram bots not end-to-end encrypted | Not checked individually | Pi-hole group management and Telegram bot encryption agree with Claude's own knowledge |

## Caution: public repository

The repository is public. Files A, C and E describe a published bypass of the safety checker and note that JARVIS is currently exposed to it. The attack paper and its code are public, so this adds little to what an attacker already has. Even so, the project's precedent is to keep material that maps "ways past" the checker out of the public tree: the moderation sentence set is held privately. **The Programme Sponsor should decide whether to commit these files before the moderation hardening ships, or to hold them back until it does.**

**Decided by the Programme Sponsor, 8 December 2026 (ESR-0062 closure, session-wide review M2): accept as committed.** The files stay in the public repository; the remedy is the moderation hardening, EBG-0185 (High).
