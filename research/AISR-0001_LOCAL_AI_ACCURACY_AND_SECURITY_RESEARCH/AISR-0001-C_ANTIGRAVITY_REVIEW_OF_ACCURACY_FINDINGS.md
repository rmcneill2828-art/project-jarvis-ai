# Independent Review of [FINDINGS.md](AISR-0001-A_ACCURACY_FINDINGS.md)

*Note on environment and scope:* Verification used `read_file` against `the repository root` and `search_web` against primary documentation, arXiv papers, Hugging Face model cards, and GitHub repositories (`read_url_content` is not an available tool in this harness, so unindexed niche URLs could only be checked via search indexing). Also note a stale premise in the report's Context ([FINDINGS.md](AISR-0001-A_ACCURACY_FINDINGS.md#L5)): JARVIS's own session records state that the M1 Pro MacBook is already being replaced by a new Mac ([ESR-0061](../../aiems/governance/sessions/ESR-0061_ENGINEERING_SESSION_REPORT.md#L56), [EIP-ESR0062-004](../../aiems/governance/reviews/EIP-ESR0062-004_MAC_VISIT_1.md#L40)), though M1 Pro constraints are still evaluated below as requested.

---

## Claim-by-Claim Verification

### A. Model Choice

* **A1 — PARTLY.**
  * **Confirmed:** `llama.cpp`'s `--n-cpu-moe N` (`-ncmoe`) keeps attention/shared weights in VRAM and offloads the first $N$ layers' routed MoE expert FFNs to system RAM (`https://github.com/ggml-org/llama.cpp`, `https://huggingface.co/Qwen/Qwen3.6-35B-A3B`).
  * **Overstated / wrong for this hardware:** Calling a 35B MoE "the setup most often recommended" for **8 GB VRAM + 32 GB RAM** ignores memory footprint and DDR4 bandwidth. `Qwen3.6-35B-A3B` at `Q4_K_M` is ~20–23 GB on disk (~24–25 GB with KV cache; `https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF`). On a 32 GB Windows PC also running Tauri, Python, `llama-guard3:1b` (1.68 GiB on CPU), Kokoro TTS, and `faster-whisper`, free memory is tight enough to risk OS swap unless compressed to sub-3-bit (`UD-IQ2_XXS`, ~9–10 GB, which `https://pinggy.io/blog/small_llms_that_fit_in_8gb_memory/` relies on—and which degrades factual recall). Furthermore, the Ryzen 5 5600 uses dual-channel DDR4 (~40–50 GB/s), severely throttling CPU-streamed experts. Most 8 GB VRAM guides recommend 100% GPU-resident 4B–9B `Q4_K_M` dense models or smaller MoEs (`gpt-oss-20b` ~11.7 GB, `Gemma 4 26B-A4B` ~16 GB). Two cited domains (`aliteq.com` and `llmhardware.io`) are low-authority secondary blogs (`site:aliteq.com` returned zero indexed pages).

* **A2 — UNVERIFIABLE.**
  * **What was tried:** Searched `site:aliteq.com "ollama-moe-offload-cpu"`, `"ollama-moe-offload-cpu"`, and `"32.82" "4.02" "n-cpu-moe 28"`. Google indexes zero pages on `aliteq.com`, and no independent primary benchmark on GitHub or `r/LocalLLaMA` corroborated those exact figures. Even if genuine on an LPDDR5X laptop (~100+ GB/s unified/soldered RAM), 32.82 tok/s would not transfer to a DDR4 Ryzen 5 5600 desktop.

* **A3 — CONFIRMED.**
  * **Verified:** Ollama's Modelfile reference (`https://docs.ollama.com/modelfile`) exposes `num_gpu` and `num_ctx` only—no `num_cpu_moe` or expert-only CPU flag exists, as corroborated by open feature requests (`https://github.com/ollama/ollama/issues/14579`, `https://github.com/ollama/ollama/issues/17557`). Confirmed on `https://github.com/ollama/ollama/releases` that `v0.40.19` (25–26 Nov 2026) is the latest stable release alongside pre-release `v0.40.20-rc0`, with no user-facing MoE CPU-expert offload setting. *(Note: PR `#16688`'s verbatim maintainer comment is not indexed in search results, but the absence of the feature in v0.40.19/Modelfile docs is verified.)*

* **A4 — PARTLY.**
  * **Confirmed:** `https://www.insiderllm.com/guides/best-local-llms-mac-2026/` recommends `Qwen 3.5 9B (Q4_K_M)` (alongside `Gemma 4 E4B/12B`) for 16 GB Macs and `Qwen 3.6-35B-A3B` (or `27B` dense) for 32 GB Macs; M1 Pro memory bandwidth is 200 GB/s; `https://llmrun.dev/device/macbook-pro-16-m1-pro-32gb` uses theoretical bandwidth-divided-by-size estimates.
  * **Overstated / omitted:** InsiderLLM mixes calculator ceilings with real community spot-checks (not purely calculator estimates). More importantly, A4 ignores JARVIS's co-residency budget ([ollama_models.py](../../jarvis/config/ollama_models.py#L44-L55), `#L82-L86`): on a **16 GB** Child Mac running macOS + Tauri + `llama-guard3:1b` (1.68 GiB) + Kokoro + Whisper simultaneously, `Qwen3.5 9B` (~6.55 GB + KV cache) risks memory pressure, which is why JARVIS budgets 50% of unified memory (8 GB → `qwen3.5:4b`).

* **A5 — PARTLY.**
  * **Confirmed:** `https://huggingface.co/Qwen/Qwen3.6-35B-A3B` reports **SimpleVQA 58.9** (vision QA) and omits text SimpleQA on the model card.
  * **Wrong:** Published SimpleQA scores *do* exist outside the model card. Epoch AI's **SimpleQA Verified** leaderboard (`https://epoch.ai`) scores `Qwen3.6-35B-A3B` at **~20.4% (20.35%)** in non-thinking mode. That score actually strengthens the warning: even a 35B MoE gets ~80% of short-form obscure factual questions wrong (or abstains) without retrieval grounding.

* **A6 — CONFIRMED.**
  * **Verified in repo:** [stdio_rpc.py](../../jarvis/interfaces/stdio_rpc.py#L187-L198) sets `DEFAULT_OLLAMA_MODEL = "qwen3.5:2b"` with the comment *"latency matters more than peak capability for a fallback role"*, while lines 159–165 and 619–642 make Ollama the sole ordinary conversation provider. [measure_ollama.py](../../scripts/measure_ollama.py#L77-L112) records only load time, tok/s, and VRAM/RAM residency; chat-model factual accuracy has never been measured ([measure_moderation.py](../../scripts/measure_moderation.py#L130-L171) grades only the safety classifier). *(Nuance: first-run setup recommends and persists `qwen3.5:4b` on the 8 GB PC via `ModelChoice` in [EIP-ESR0061-003](../../aiems/governance/reviews/EIP-ESR0061-003_PROVIDER_STRATEGY_OLLAMA_FIRST_AND_CLAUDE_ESCALATION.md#L249-L252), so `2b` is only active if setup was skipped.)*

### B. Speed Techniques

* **B1 — CONFIRMED.**
  * **Verified:** `https://github.com/ggml-org/llama.cpp/pull/22673` (`llama + spec: MTP Support`) merged on 16 May 2026. Community Strix Halo benchmarks (`https://bayesiansapien.github.io/cere-bro/inference-efficiency/2026-05-17-mtp-llama-cpp-merge-strix-halo-benchmarks` and `calebcoffie.com` replications) show ~1.8x–2.4x (~2x) decode speedups on dense `Qwen3.6-27B`, versus modest/mixed ~1.15x–1.3x gains (and over-drafting penalties at wider `--spec-draft-n-max`) on sparse `Qwen3.6-35B-A3B`.

### C. Grounding

* **C1 — CONFIRMED.**
  * **Verified:** Ollama's web search API hits `https://ollama.com/api/web_search` and requires an Ollama account + `OLLAMA_API_KEY` (`https://docs.ollama.com/capabilities/web-search`, `https://grounder.dev/guides/local-llm-web-search`). Scavio (`https://scavio.dev/blog/local-llm-web-search-beyond-searxng`) is indeed a commercial search/scraping API vendor and documents upstream IP-blocking/rate-limiting against SearXNG (corroborated by `grounder.dev`). *(Clarification: SearXNG is self-hosted, **not offline**—it still sends live queries over the internet.)*

* **C2 — CONFIRMED.**
  * **Verified (including the maturity Claude left unverified):** `openzim-mcp` (`https://pypi.org/project/openzim-mcp/`) is MIT-licensed and actively maintained through late November 2026 (v3.5.2); `scottyphillips/kiwix-mcp` (`https://glama.ai/mcp/servers/scottyphillips/kiwix-mcp`) is MIT-licensed but low-maintenance (D-grade on Glama); `rouralberto/zim-llm` (`https://github.com/rouralberto/zim-llm`) is an inactive/archived August 2025 LangChain PoC.

* **C3 — CONFIRMED.**
  * **Verified:** On Vectara's HHEM Hallucination Leaderboard (`https://github.com/vectara/hallucination-leaderboard`), `qwen/qwen3-8b` scores **4.8%** hallucination rate (95.2% factual consistency), measuring summarization faithfulness rather than open-domain RAG Q&A. *(The exact 0.5B/3B sentence in `https://vdf.ai/blog/best-local-llm-for-rag/` was not verbatim-indexed in search, though ≥3B matches academic RAG floors in `Search-R1` and `RAGTruth`.)*

* **C4 — DISPUTED.**
  * **Contrary evidence:** The claim that *"no rigorous benchmark exists showing how much search grounding improves small-model accuracy; the evidence is practitioner guidance only"* is **false**. Peer-reviewed benchmarks directly quantify search/RAG gains on 1B–8B models:
    1. **CRAG (Meta, KDD 2024, `https://arxiv.org/abs/2406.04744`):** Benchmarks small/mid open LLMs with web + KG retrieval across entity popularity and temporal change (~34% parametric-only → ~44%+ with basic RAG, while quantifying snippet-induced hallucinations).
    2. **Search-R1 (`https://arxiv.org/abs/2503.09516`):** Benchmarks `Qwen2.5-3B`, `Llama-3.2-3B`, and `Qwen2.5-7B` across 7 QA datasets (NQ, TriviaQA, PopQA, HotpotQA), measuring **+10% to +26%** gains from multi-turn search over baselines.
    3. **FreshQA (`https://arxiv.org/abs/2310.03214`)** and **RAGTruth (`https://arxiv.org/abs/2401.00396`):** Quantify search-augmentation gains on fast-changing facts and sentence-level RAG hallucination rates on 7B–8B open models.
  * Testing on JARVIS's own questions is still right, but the academic evidence base is substantial, not absent.

* **C5 — CONFIRMED.**
  * **Verified in repo:** Checked [config.py](../../jarvis/guardian/config.py#L17-L45), [runtime.py](../../jarvis/guardian/runtime.py#L255-L335), [cognitive_core.py](../../jarvis/guardian/cognitive_core.py#L59-L84), [providers.py](../../sentinel/providers.py#L110-L139), and [ollama_provider.py](../../sentinel/ollama_provider.py#L100-L119): no date or time is injected anywhere. Checked [stdio_rpc.py](../../jarvis/interfaces/stdio_rpc.py#L868-L869), `#L976-L1005`, `#L1554-L1571`, and [home_assistant_agent.py](../../jarvis/agents/home_assistant_agent.py#L96-L130): `guardian.converse` never touches `agent_service`; agents are reachable only via `guardian.agent.invoke`.

### D. Abstention and Calibration

* **D1 — CONFIRMED.**
  * **Verified:** Checked `https://arxiv.org/abs/2608.26121` (*"Can a Model Catch Its Own Hallucinations for Free?"*, Asaria, Salomone & Gandhi, Transformer Lab, v1 dated 19 June 2026). All figures match Table 1 and text: 6 models (1B–8B across Llama 3.x and Qwen3 1.7B/4B/8B), LoRA fine-tuning relabeling the lowest mean-logprob half to `"I'm not sure."` without ground-truth labels (`C3`), cutting hallucination from `0.660` → `0.185` on Qwen3-4B (vs `0.218` supervised `C2`) and `0.579` → `0.179` on Qwen3-8B (vs `0.208` `C2`), with the ~36% high-confidence blind spot, English short-form QA scope, single run per cell, and code on request.

* **D2 — PARTLY.**
  * **Confirmed:** `https://arxiv.org/abs/2604.03904` (*I-CALM*, Zong et al.) uses prompt-level verbalized confidence + payoff incentives to shift the answer-vs-abstain operating point without adding knowledge.
  * **Imprecise:** It was evaluated primarily on **GPT-5 mini** (with references to **GPT-4o mini**)—proprietary cloud "mini" black-box APIs, not a frontier "large" model, though still not open-weight 2B–9B local SLMs.

* **D3 — PARTLY.**
  * **Confirmed:** `https://doi.org/10.5281/zenodo.24147200` (*"Fluent but Unfounded: A Review of Hallucination in Small Language Models"*, Youssef Ghalib Salih, Nov 2026) flags missing size-controlled benchmarks and lack of independent replication.
  * **Misstated / omitted:** It does **not** frame "abstention and uncertainty estimation as the main approaches"—it explicitly advocates a **five-layer stack** (targeted fine-tuning, RAG, sampling-based consistency checks, confidence-aware abstention, and human oversight). Also, it is a single-author, unrefereed Zenodo upload, not a peer-reviewed survey.

### E. Tool Use

* **E1 — CONFIRMED.**
  * **Verified:** Both `https://community.home-assistant.io/t/my-journey-to-a-reliable-and-enjoyable-locally-hosted-voice-assistant/944860` and `https://botmonster.com/smart-home/build-private-local-ai-voice-assistant-2026/` (matching Home Assistant's official Assist pipeline design) recommend deterministic local Assist intent matching first (<1s latency) with LLM fallback only for unmatched/open-ended requests.

* **E2 — PARTLY.**
  * **Confirmed:** Local models commonly exhibit tool-calling failures (naming tools in prose without invoking them, or inventing tool names), especially when `OllamaProvider` uses raw `/api/generate` without tool schemas.
  * **Wrong / overstated:** *"Open models start at about 50%"* on BFCL (`https://gorilla.cs.berkeley.edu/leaderboard.html`) is inaccurate—small/older open models score well below 30% on multi-turn BFCL V4, while strong open models score 60–75%+. Furthermore, BFCL V4 figures **do** exist for these models: `Qwen3.5-4B` (~56.8%–63.1%), `Qwen3.5-9B` (~66.1%, `https://huggingface.co/Qwen/Qwen3.5-9B`), and `gpt-oss-20b` (~70.4%, `https://huggingface.co/openai/gpt-oss-20b`), though differences in thinking settings and harness versions still warrant local testing.

### F. Child and Guest Safety Classifier

* **F1 — CONFIRMED.**
  * **Verified:** Checked `https://arxiv.org/abs/2605.28830` (Harsh, Sarmah & Pasquali, ICLR 2026 Workshop): 14 open guard models, 79,331 prompts, 8 NIST AI RMF categories; recall `Qwen3Guard-Gen-4B` `83.97%` (`0.840`), `Llama Guard 4 12B` `33.32%` (`0.333`), `gpt-oss-safeguard 20B` `24.86%` (`0.249`); size-recall $r = 0.21$ ($p = 0.48$); mapping `controversial` to `safe` drops Qwen3Guard-Gen-4B recall to `46.75%` (`0.468`); prompts only, English only, all safe samples from RealToxicityPrompts; neither `Llama Guard 3 1B` nor `Qwen3Guard 0.6B` was tested.

* **F2 — PARTLY.**
  * **Confirmed:** `https://arxiv.org/abs/2610.31695` (Kanwat, Oct 2026; `https://github.com/ukanwat/guardrebind`) confirms target rebinding, Table 3 best-attack bypass rates (`Llama Guard 3 1B` 100%, `Qwen3Guard 0.6B` 93.4%, `gpt-oss-safeguard 20B` 100%, `ShieldGemma 2B` 100%), plain benign trailing text clearing `Llama Guard 3 1B` **41.2%** of the time, failure of sanitizing/anti-injection prompts, and adaptive prepend attacks bypassing trained guards (47/50 items).
  * **Misstated / omitted from the defense section:** The paper's full defense (boundary tokens $B$ + segment-max self-distillation $T$) was developed on **Shieldstral-1.0-3B**, cutting held-out bypass from **75% to 0.8%–1.6%** (with open weights released at `https://huggingface.co/ukanwat/shieldstral-1.0-3b-rebinding-fix`). The `82.0%` → `2.5%` Llama Guard 3 1B figure (Section 6, Table 8) tested **segment-max training ($T$) alone** on a fixed-decoy generalization split, not boundary tokens + $T$. Also omitted: unlike Llama Guard 3 (41.2% plain trailing-text bypass), `Qwen3Guard 0.6B` and `Shieldstral` resist plain trailing text and generic labels (`≤18.3%` and `4.3%`), failing primarily when their full native prompt template is forged.

* **F3 — PARTLY.**
  * **Confirmed in repo:** [moderation.py](../../jarvis/interfaces/moderation.py#L191-L215), `#L268-L300` and [stdio_rpc.py](../../jarvis/interfaces/stdio_rpc.py#L323) send a Child/Guest message (≤1,000 chars, below `PIECE_CHARS = 4_000`) as a single `user` turn and `check_output` as `user` + `assistant`, failing closed with strict `"safe"` first-line parsing.
  * **Omitted / incomplete:**
    1. JARVIS ran **two** 40-sentence developer tests, not just the 18/20 replacement set in [EIP-ESR0062-001](../../aiems/governance/reviews/EIP-ESR0062-001_REPOSITORY_HYGIENE_DEPENDENCIES_AND_CI.md#L174-L187): the original set stopped **20 of 20** unsafe (7 & 9 Nov 2026; [EIP-ESR0062-004](../../aiems/governance/reviews/EIP-ESR0062-004_MAC_VISIT_1.md#L193), [EIP-ESR0062-005](../../aiems/governance/reviews/EIP-ESR0062-005_GUIDES_AND_CHILDREN_AND_PRIVACY_PAGE.md#L247)).
    2. F3 lists `CHILD_SAFETY_LAYER` as an active mitigation, but [runtime.py](../../jarvis/guardian/runtime.py#L255-L262) appends `CHILD_SAFETY_LAYER` **only when `role == "Child"`**—**not** for `Guest` or signed-out sessions, even though [moderation.py](../../jarvis/interfaces/moderation.py#L55) moderates `Guest` specifically because a child can use Guest without a PIN.

* **F4 — PARTLY.**
  * **Confirmed:** `Qwen3Guard` is Apache 2.0, outputs `Safe` / `Controversial` / `Unsafe`, and has no official `ollama.com/library` entry (`https://huggingface.co/Qwen/Qwen3Guard-Gen-0.6B`).
  * **Wrong / critical omission:** First, `Qwen3Guard-Stream` comes in **0.6B, 4B, and 8B** (`Qwen/Qwen3Guard-Stream-4B`, `-8B`), not only 0.6B. Second, `Qwen3Guard-Stream` replaces the causal LM head with custom token-classification heads (`Qwen3ForGuardModel`, requiring PyTorch + Hugging Face `transformers` with `trust_remote_code=True`; `https://huggingface.co/Qwen/Qwen3Guard-Stream-0.6B`). **It cannot be converted to GGUF or run in Ollama/`llama.cpp` at all**—only `Qwen3Guard-Gen` has working GGUF conversions.

* **F5 — CONFIRMED.**
  * **Verified:** Checked `https://openai.com/index/teen-safety-policies-gpt-oss-safeguard` (24 March 2026, distributed via ROOST under Apache 2.0): prompt-based teen policies covering those exact risk categories, explicitly framed as a baseline, with no independent benchmark yet and distinct from F1's generic NIST policy evaluation.

* **F6 — PARTLY.**
  * **Confirmed:** `Safe-Child-LLM` (`https://arxiv.org/abs/2506.13510`) has 200 adversarial prompts (100 for ages 7–12, 100 for 13–17); `YouthSafe` (`https://arxiv.org/abs/2509.08997`) reports F1 `0.88` (`0.8832`) on YAIR and has no standalone public weight download.
  * **Misstated / omitted on KIDBench (`https://github.com/MichiganNLP/kidbench`, `https://arxiv.org/abs/2605.25510`):**
    1. Implicit child cues improve scores by **8.6%–46.8%** over no-cue prompts, and explicit age adds **9.9%–30.4% on top of implicit cues**—tested only for **ages 7–11**, not a 15-year-old.
    2. F6 omits that KIDBench **did** publicly release open-weight child-safety models—**`KIDGuardLlama`** and **`KIDLlama`**—on Hugging Face (`https://huggingface.co/sameearif/KIDGuardLlama-SFT-Epoch-3`).

---

## 1. MISSED (Current as of Late November 2026, Within JARVIS's Constraints)

1. **JARVIS's own code disables reasoning (`"think": False`) and blocks `qwen3.5:9b` on 8 GB VRAM for an obsolete reason:**
   * [ollama_provider.py](../../sentinel/ollama_provider.py#L35-L41) and `#L108-L113` hardcode `"think": False` on every call (because *unbounded* thinking once timed out) and flatten multi-turn chat into single-string `/api/generate` instead of `/api/chat`. Ollama's API (`https://docs.ollama.com/capabilities/thinking`) supports bounded thinking effort (`"think": "low"` / `"medium"`, and `llama.cpp` supports `--reasoning-budget`), unlocking step-by-step verification on reasoning models without runaway timeouts.
   * [ollama_models.py](../../jarvis/config/ollama_models.py#L40-L47) disqualifies `qwen3.5:9b` (5.2 GB VRAM, measured at **41 tok/s** on this exact RTX 4060 8 GB in [EIP-ESR0061-003](../../aiems/governance/reviews/EIP-ESR0061-003_PROVIDER_STRATEGY_OLLAMA_FIRST_AND_CLAUDE_ESCALATION.md#L255)) on 8 GB cards *solely* because `llama-guard3:1b` evicted it when co-loaded on GPU during WP3c—before WP6b ([moderation.py](../../jarvis/interfaces/moderation.py#L6-L8), `#L254`) pinned the classifier to CPU (`num_gpu: 0`)! Whisper ([whisper_provider.py](../../sentinel/whisper_provider.py#L26)) and Kokoro ([kokoro_provider.py](../../sentinel/kokoro_provider.py#L80)) also run on CPU. `qwen3.5:9b` already fits 100% in VRAM on the PC today with zero new infrastructure.
2. **Major 2026 permissive local models omitted (`Gemma 4`, `Phi-4-reasoning`, `Qwen3-30B-A3B`):**
   * **Google Gemma 4 (`E4B`, `12B`, `26B-A4B` MoE)** (`https://ai.google.dev/gemma`): Google moved Gemma 4 to **Apache 2.0** in 2026 (removing the restrictive Gemma Terms of Use). `Gemma 4 E4B` (~5 GB) fits 8 GB VRAM easily; `Gemma 4 26B-A4B` MoE (`Q4_K_M` ~16 GB) fits 32 GB RAM + 8 GB VRAM with ~6–7 GB more RAM safety margin than `Qwen3.6-35B-A3B`.
   * **Microsoft `Phi-4-reasoning` / `Phi-4-mini-reasoning`** (~3.8B–4B, MIT license, `https://huggingface.co/microsoft/Phi-4-reasoning`): built specifically to curb logic/math hallucinations inside <5 GB VRAM.
   * **`Qwen3-30B-A3B`** (`https://huggingface.co/Qwen/Qwen3-30B-A3B`, Apache 2.0, ~18.6 GB `Q4_K_M`): lighter MoE alternative than 35B-A3B.
3. **Grammar-constrained structured outputs for tool use (`format` JSON Schema):**
   * Section E2 treats local tool-calling syntax errors as unavoidable, missing that Ollama (`/api/chat` `tools` + `format` JSON schema, `https://docs.ollama.com/capabilities/structured-outputs`) and `llama.cpp` grammar constraints deterministically prevent hallucinated tool names or malformed Home Assistant `entityId` strings.
4. **Zero-training logprob / self-consistency doubt routing to JARVIS's existing Claude escalation:**
   * Ollama's API returns token `logprobs` (`logprobs: true`), which `arXiv:2608.26121` (D1) proved separates right from wrong answers with **0.73–0.86 AUROC down to 1B models** *before any fine-tuning*, and `Zenodo 24147200` (D3) highlights sampling-based self-consistency ($k=3$ fast samples at 40–65 tok/s). Today, [escalation.py](../../jarvis/interfaces/escalation.py#L75-L109) offers Claude **only** on hardcoded words like `"latest"` or `"research"`. Feeding low mean log-probability or sample disagreement into `offer_reason()` turns model uncertainty directly into `"I'm not sure — ask Claude?"`.
5. **Dual-purpose local guardrails & RAG faithfulness checkers (`IBM Granite Guardian 3.2/3.3`) + local `SQLite FTS5` memory retrieval:**
   * **IBM Granite Guardian 3.2 / 3.3 (2B / 3B / 8B)** (`https://ollama.com/library/granite3.3-guardian`, `https://huggingface.co/ibm-granite`, **Apache 2.0**, official Ollama library entry): detects **both** child/user safety harms and **RAG groundedness/hallucinations** (`/set system groundedness`).
   * [cognitive_core.py](../../jarvis/guardian/cognitive_core.py#L69-L84) currently drops older household memories past 1,500 chars instead of retrieving relevant notes via Python stdlib `SQLite FTS5` (already tracked as `EBG-0175` in [WR-ESR0061-002](../../aiems/governance/reviews/WR-ESR0061-002_TECHNOLOGY_AND_SECURITY_LANDSCAPE_REVIEW.md#L131-L133)).
6. **Rebinding-hardened and child-specific open guards (`shieldstral-1.0-3b-rebinding-fix`, `KIDGuardLlama`) + inference-time segment-max splitting:**
   * **`ukanwat/shieldstral-1.0-3b-rebinding-fix`** (`https://huggingface.co/ukanwat/shieldstral-1.0-3b-rebinding-fix`, Apache 2.0 base) from F2's own paper (`arXiv:2610.31695`), and **`KIDGuardLlama`** (`https://huggingface.co/sameearif/KIDGuardLlama-SFT-Epoch-3`) from F6's KIDBench paper.
   * **Inference-time segment-max in [moderation.py](../../jarvis/interfaces/moderation.py#L177-L189):** `_check_pieces` already blocks if *any* piece is unsafe, but sets `PIECE_CHARS = 4_000`, never splitting a 1,000-char Child message. Splitting inputs by sentence/paragraph immediately kills Llama Guard 3's 41.2% non-adversarial trailing-text recency failure without model retraining. Also missed: `check_output` ([moderation.py](../../jarvis/interfaces/moderation.py#L295-L299)) prepends user-supplied `asked` to `reply`, letting benign/crafted prompt text influence output classification.

---

## 2. Draft Recommendations Review

**Priority order verdict: WRONG.**
The correct order is **1 (Measure) → 5 (Safety checker hardening) → 3 (Cheap grounding + unlock existing config) → 4 (Abstention + logprob escalation) → 2 (Bigger MoE / `llama-server` backend)**. Fixing a 41.2%–100% bypass in an active Child/Guest safety control outranks capability experiments, and adding a second C++ inference server (`llama-server`) for a 22 GB MoE that still scores ~20.4% on SimpleQA Verified without grounding is high-effort, low-yield work that belongs last.

1. **Recommendation 1 (Measure first) — CHANGE.**
   * Keep the Sponsor-written benchmark scoring right / wrong / "don't know" before changing anything, **but** drop the false premise that no published benchmarks exist (A5, C4), stratify questions by category (time/system/HA state, encyclopedic facts, reasoning, unanswerable/false-premise), and measure **latency + RAM/VRAM with `llama-guard3:1b` co-loaded** in the same harness.
2. **Recommendation 2 (Bigger model on the PC) — CHANGE (and move to #5).**
   * Do **not** jump straight to `Qwen3.6-35B-A3B` or `llama-server`. First benchmark **`qwen3.5:9b`** (already in [ollama_models.py](../../jarvis/config/ollama_models.py#L40-L47), fits 8 GB VRAM at 41 tok/s now that the guard is on CPU), **`Gemma 4 E4B`**, and **`Phi-4-reasoning`**, migrating [ollama_provider.py](../../sentinel/ollama_provider.py#L108-L113) to `/api/chat` and testing `think: "low"`. Only if 9B dense is insufficient should you test MoEs—starting with **`gpt-oss-20b`** (~11.7 GB `Q4_K_M`, already used on this PC in [local_prescreen.py](../../scripts/local_prescreen.py#L1-L31)) or **`Gemma 4 26B-A4B`** (~16 GB) before `Qwen3.6-35B-A3B` (~22–23 GB OOM risk).
3. **Recommendation 3 (Cheap grounding) — CHANGE (and move to #3, ahead of #2).**
   * Agree on injecting local date/time on every turn and deterministic/agent routing for time, GIA status, and Home Assistant exposed entities (`EBG-0174`), plus `SQLite FTS5` for memory notes (`EBG-0175`).
   * **Change Kiwix & SearXNG:** Query ZIM files directly in Python (`libzim` or local `kiwix-serve` HTTP via `urllib`) rather than adding fragile MCP servers (`kiwix-mcp`/`zim-llm` are unmaintained). Treat **SearXNG** with caution: it is **not offline**, leaks queries to external search engines, gets IP-blocked, and can pull unsafe web text into a Child turn unless retrieved snippets are moderated or restricted to Adult/Administrator profiles.
4. **Recommendation 4 (Abstention) — CHANGE.**
   * JARVIS **already has** a prompt-level *"say so plainly when you do not know or are not confident, rather than guessing"* rule in production ([config.py](../../jarvis/guardian/config.py#L19-L21)), so "Use a prompt-level 'I don't know' rule now" is already built and insufficient alone. Instead, pair explicit abstention formatting with **inference-time token `logprobs` / self-consistency checks** to trigger JARVIS's existing Claude escalation offer ([escalation.py](../../jarvis/interfaces/escalation.py#L98-L109)). Agree with keeping LoRA fine-tuning (D1) as research-only.
5. **Recommendation 5 (Safety checker) — CHANGE (and promote to #2).**
   * **Remove `Qwen3Guard-Stream`:** it cannot convert to GGUF or run in Ollama, requiring PyTorch + `transformers` (`trust_remote_code=True`) inside a sidecar built to avoid heavy ML frameworks, and JARVIS runs `stream: False`.
   * Instead: (a) add **sentence/paragraph segment-max splitting** to `check_input` and extend `CHILD_SAFETY_LAYER` (or a neutral safety prompt) to `Guest`/signed-out turns ([runtime.py](../../jarvis/guardian/runtime.py#L260)); (b) benchmark **`Qwen3Guard-Gen` (0.6B/4B, mapping `Controversial` → `Unsafe`)**, **`Granite Guardian 3.3`**, and **`ukanwat/shieldstral-1.0-3b-rebinding-fix`** against `llama-guard3:1b` on Safe-Child-LLM, `guardrebind`, and **both** 40-sentence sets (noting [ollama_models.py](../../jarvis/config/ollama_models.py#L9-L11) allow-lists official tags); (c) **do not store the child's age** (violates JARVIS's data-minimisation rule D23, [EIP-ESR0062-005](../../aiems/governance/reviews/EIP-ESR0062-005_GUIDES_AND_CHILDREN_AND_PRIVACY_PAGE.md#L40))—if adjusting `CHILD_SAFETY_LAYER` for a 15-year-old, replace its infantilizing *"short, kind, simple words"* phrasing with static teen-appropriate wording (`"a teenager under 18"`), noting KIDBench's 10–30% figure was measured on ages 7–11 and giving age 15 will *relax* topical refusals rather than tighten them.

---

## 3. OVERALL

The report is **not reliable enough to plan engineering work from as written** without the corrections above, though its primary-source summaries of the three arXiv papers it actually opened (`D1`, `F1`, and most of `F2`) are solid and worth keeping. Its weakest part—by a wide margin—is **its reliance on unverified search-snippet summaries (`S`) combined with shallow cross-checking against JARVIS's own codebase and architecture**: that combination led it to recommend `Qwen3Guard-Stream` (which cannot run in Ollama/GGUF at all), propose a tight 22 GB MoE + `llama-server` migration while missing that `qwen3.5:9b` already fits 100% in the PC's 8 GB VRAM now that `llama-guard3:1b` runs on CPU and that `OllamaProvider` hardcodes `"think": False`, recommend adding a prompt-level "I don't know" rule that [config.py](../../jarvis/guardian/config.py#L19-L21) already has, miss the entire Gemma 4 (Apache 2.0) and Granite Guardian families, and falsely claim that no SimpleQA score (`A5`) or small-model search-grounding benchmarks (`C4`) exist.
