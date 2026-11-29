# Research findings: raising the accuracy of local LLMs in JARVIS

Date: 29 November 2026. Researcher: Claude (Opus 5.5). For independent confirmation by Antigravity (Gemini).

Context: JARVIS is a household assistant (repository at the repository root). Its default local model is `qwen3.5:2b` via Ollama (`jarvis/interfaces/stdio_rpc.py`, `DEFAULT_OLLAMA_MODEL`); the catalog is qwen3.5 0.8b/2b/4b/9b (`jarvis/config/ollama_models.py`). Claude API is an opt-in escalation. Child and Guest chats are moderated by `llama-guard3:1b` (`jarvis/interfaces/moderation.py`). Hardware: Ryzen 5 5600, 32 GB RAM, RTX 4060 8 GB (Windows PC); M1 Pro MacBook (macOS). Constraints: free and self-hosted, offline-first, legally usable in an app a 15-year-old uses, UK household.

Status key: **V** = read at the primary source; **S** = search-result summary only (secondary, not opened); **R** = checked against the JARVIS repository.

---

## A. Model choice

**A1 (S).** On 8 GB VRAM + 32 GB RAM, the setup most often recommended in late 2026 is a mixture-of-experts (MoE) model, such as Qwen3.6-35B-A3B, run with llama.cpp `--n-cpu-moe N`. That keeps attention and shared weights on the GPU and the expert weights in system RAM. Sources: https://llmhardware.io/guides/moe-hybrid-gpu-cpu-offloading-guide, https://aliteq.com/n-cpu-moe-llama-cpp-what-it-actually-does, https://pinggy.io/blog/small_llms_that_fit_in_8gb_memory/

**A2 (S, anecdotal).** One user report says `--n-cpu-moe 28` took Qwen3.6-35B-A3B from 4.02 to 32.82 tokens per second on a 32 GB laptop. It is a single report. Source: https://aliteq.com/ollama-moe-offload-cpu

**A3 (V).** Ollama has no user setting to keep only MoE expert weights on the CPU. Release notes for v0.40.1 to v0.40.20-rc0 do not mention one. PR #16688 (`num_cpu_moe`) was closed unmerged on 29 June 2026, and a maintainer said the option is "hardware dependent" and should be automatic. The latest release is v0.40.19 (26 Nov 2026). Sources: https://github.com/ollama/ollama/releases, https://github.com/ollama/ollama/pull/16688. *Implication:* JARVIS runs on Ollama, so getting the best MoE performance on the PC would mean either Ollama's automatic whole-layer split (slower) or a llama.cpp `llama-server` backend.

**A4 (S).** For the 16 GB M1 Pro, sources recommend Qwen3.5 9B. For 32 GB, they recommend Qwen3.6-35B-A3B. The M1 Pro's 200 GB/s memory bandwidth limits speed. The tokens-per-second figures are calculator estimates, not measurements. Sources: https://www.insiderllm.com/guides/best-local-llms-mac-2026/, https://llmrun.dev/device/macbook-pro-16-m1-pro-32gb

**A5 (S).** I found no SimpleQA (short factual-recall) score for Qwen3.6-35B-A3B. The model card reports SimpleVQA 58.9, a vision benchmark. Published benchmarks therefore do not settle factual accuracy for this model. Source: https://huggingface.co/Qwen/Qwen3.6-35B-A3B

**A6 (R).** JARVIS chose its default `qwen3.5:2b` for latency when Ollama was only the fallback (comment at `jarvis/interfaces/stdio_rpc.py` around line 190). Ollama is now the default answerer. Accuracy has never been measured. `scripts/measure_ollama.py` measures only speed and memory.

## B. Speed techniques (headroom for a bigger model)

**B1 (S).** llama.cpp merged multi-token prediction (MTP) support on 16 May 2026 (PR #22673). Community reports show about 2x decode speed on dense Qwen 27B-class models, but mixed or no gain on MoE models such as the 35B-A3B. Sources: https://github.com/ggml-org/llama.cpp/pull/22673, https://bayesiansapien.github.io/cere-bro/inference-efficiency/2026-05-17-mtp-llama-cpp-merge-strix-halo-benchmarks

## C. Grounding (supplying facts instead of relying on recall)

**C1 (S).** The common self-hosted pattern is to run SearXNG as a local metasearch engine and expose it to the model as a tool. Ollama also offers a web search API, but its search requests go to ollama.com, so it is not offline. A vendor-affiliated source says SearXNG can be blocked under sustained use. Sources: https://www.howtogeek.com/self-hosted-tool-lets-local-llm-search-web/, https://grounder.dev/guides/local-llm-web-search, https://scavio.dev/blog/local-llm-web-search-beyond-searxng

**C2 (S).** Offline Wikipedia via Kiwix ZIM files is a working pattern, with several open-source MCP servers (for example openzim-mcp, MIT) and a vector-RAG project (zim-llm). Maturity and maintenance are unverified. Sources: https://pypi.org/project/openzim-mcp/, https://glama.ai/mcp/servers/scottyphillips/kiwix-mcp, https://raw.githubusercontent.com/rouralberto/zim-llm/master/README.md

**C3 (S).** One RAG guide says models of about 0.5B cannot summarise retrieved documents reliably and recommends at least 3B. On Vectara's summarisation hallucination leaderboard (September 2026), Qwen3-8B scores 4.8%. That measures summarisation, not grounded Q&A. Sources: https://vdf.ai/blog/best-local-llm-for-rag/

**C4 (S).** I found no rigorous benchmark showing how much search grounding improves small-model accuracy. The evidence is practitioner guidance only, so the gain should be measured on our own questions.

**C5 (R).** JARVIS does not give the model the current date or time. Chat does not route to the existing Home Assistant agent: agents are reached only through a separate panel (`guardian.agent.invoke`).

## D. Abstention and calibration (saying "I don't know")

**D1 (V).** arXiv 2608.26121 ("Can a Model Catch Its Own Hallucinations for Free?", 19 June 2026) fine-tunes models from 1B to 8B (Llama 3.x, Qwen3 1.7B/4B/8B) with LoRA. The training target "I'm not sure." is given to the questions where the base model's own mean log-probability is lowest. The method uses no correctness labels. Hallucination fell from 0.660 to 0.185 for Qwen3-4B and from 0.579 to 0.179 for Qwen3-8B. That is on par with label-supervised training, at the cost of answering fewer questions. Limits: about 36% of errors are confidently wrong and not caught; English short-form QA only; one run per cell; code not public (available on request).

**D2 (S).** Prompt-only abstention incentives (I-CALM, arXiv 2604.03904) shift answers toward abstaining. The authors say this is a trade-off, not better knowledge, and it was tested on a large model, not a small one.

**D3 (S).** A survey of hallucination in small models was published in November 2026 (Zenodo 24147200). It lists abstention and uncertainty estimation as the main approaches, and says size-controlled benchmarks and independent replication are missing.

## E. Tool use

**E1 (S).** Home Assistant users report that its built-in deterministic Assist handles device questions "flawlessly, instantaneously", while routing the same questions through an LLM is "slower, and sometimes incorrect". Recommended practice is local-first deterministic handling, with the LLM as a fallback. Sources: https://community.home-assistant.io/t/my-journey-to-a-reliable-and-enjoyable-locally-hosted-voice-assistant/944860, https://botmonster.com/smart-home/build-private-local-ai-voice-assistant-2026/

**E2 (S).** Open models start at about 50% on the Berkeley Function Calling Leaderboard (secondary claim). Tool-calling failures with local models are common: the model names a tool but never calls it, or calls a tool that doesn't exist. I found no clean BFCL comparison of qwen3.5 4b/9b against gpt-oss-20b.

## F. Child and Guest safety classifier

**F1 (V).** arXiv 2605.28830 (ICLR 2026 workshop) evaluated 14 open guard models on 79,331 prompts across 8 NIST-aligned categories. Recall: Qwen3Guard-Gen-4B 0.840 (highest), Llama Guard 4 12B 0.333, gpt-oss-safeguard 20B 0.249. "Larger is not safer" (r = 0.21). Qwen3Guard's recall falls to 0.468 if its "controversial" label is treated as safe. Limits: prompts only, not responses; English only; all safe samples come from RealToxicityPrompts. **Llama Guard 3 1B (JARVIS's checker) was not evaluated, and neither was Qwen3Guard 0.6B.**

**F2 (V).** arXiv 2610.31695 ("Fooling LLM Safety Guards into Judging the Wrong Text", 20 October 2026) describes "target rebinding". The attacker adds a forged copy of the guard's own task structure after the harmful request, containing a benign decoy, and the guard grades the decoy instead. Best-attack bypass rates: **Llama Guard 3 1B 100%**, Qwen3Guard 0.6B 93.4%, gpt-oss-safeguard 20B 100%, ShieldGemma 2B 100%. Simply appending benign text, without a forged structure, cleared **Llama Guard 3 41.2%** of the time. In these tests, input escaping, sanitising and anti-injection instructions did not help. The authors' training defence (boundary tokens plus segment-max training) reportedly cut the Llama Guard 3 1B bypass from 82% to 2.5%, but adaptive attacks still succeed. Their advice is not to act on a guard's verdict alone. (The defence details come from a summary of the paper's later sections.) Code: https://github.com/ukanwat/guardrebind

**F3 (R).** JARVIS's `ModerationService.check_input` sends a Child's whole message (up to 1,000 characters) to Llama Guard as one `user` turn. `check_output` sends the question plus the reply. So the "benign text appended" weakness in F2 applies as written. The mitigations already in place are fail-closed handling, a strict verdict parser, checking both input and output, and the chat model's own refusal training plus a child-safety prompt layer. JARVIS's own 40-sentence test stopped 18 of 20 unsafe requests (EIP-ESR0062-001 Section 11.3). It is a small set, written by the developer, and contains no adversarial cases.

**F4 (S).** Qwen3Guard-Gen (0.6B/4B/8B) and Qwen3Guard-Stream (0.6B, which checks token by token as the reply is generated) are Apache 2.0. There is no official Ollama library entry, only community GGUF uploads. The model outputs Safe, Controversial or Unsafe. Sources: https://huggingface.co/Qwen/Qwen3Guard-Gen-0.6B, https://huggingface.co/Qwen/Qwen3Guard-Stream-0.6B

**F5 (S).** OpenAI released open-source teen-safety policies on 24 March 2026, written as prompts for gpt-oss-safeguard and similar reasoning models and distributed via ROOST. Categories include graphic violence, sexual content, unhealthy body image, dangerous challenges, romantic or violent roleplay, and age-restricted goods. The policies are described as a baseline only. No independent evaluation was found. Note F1's low recall for gpt-oss-safeguard 20B, which was measured with that paper's policy setup, not these policies. Source: https://openai.com/index/teen-safety-policies-gpt-oss-safeguard

**F6 (S).** Child-specific benchmarks exist. KIDBench (ages 7-11, EMNLP 2026 Findings) uses an LLM judge. It finds developmental fit and boundary-setting the weakest dimensions, and that giving the model the child's age improves scores by 10-30%. Safe-Child-LLM provides 200 adversarial prompts covering ages 7-12 and 13-17. YouthSafe is a youth-centric guard model (F1 0.88 on its own test set), but its weights could not be located. Sources: https://github.com/MichiganNLP/kidbench, https://arxiv.org/abs/2506.13510, https://arxiv.org/abs/2509.08997

---

## Draft recommendations (for the Sponsor; not yet decided)

1. **Measure first.** Build a fixed, Sponsor-written question set and score right, wrong and "don't know" for each catalog model and each change below. Nothing published settles accuracy for our use (A5, C4).
2. **Bigger model on the PC.** Test Qwen3.6-35B-A3B or gpt-oss-20b with expert offload. Because of A3, test both Ollama's automatic split and a llama.cpp backend before choosing.
3. **Cheap grounding.** Put the date and time in every turn. Route time, system and Home Assistant questions to code or agents (E1, C5). Then try offline Wikipedia (C2) and SearXNG (C1).
4. **Abstention.** Use a prompt-level "I don't know" rule now. Treat label-free abstention fine-tuning (D1) as a research option, not a default.
5. **Safety checker.** Open a review of the moderation layer in light of F2 and F3. Test Qwen3Guard-Gen and Qwen3Guard-Stream against Llama Guard 3 1B on a larger and adversarial set (Safe-Child-LLM, the guardrebind attacks, Sponsor-written cases). Consider giving the chat model the child's age (F6). Keep the stance of not acting on a guard's verdict alone.
