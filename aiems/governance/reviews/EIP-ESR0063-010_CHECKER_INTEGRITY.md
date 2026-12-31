# EIP-ESR0063-010 - Notice a Changed Safety Checker; Close Two Outside Settings

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-010 |
| Title | Engineering Implementation Package: WP10 Notice a Changed Safety Checker; Close Two Outside Settings |
| Version | 0.8 |
| Status | **Design approved** (21 December 2026; D-1 to D-5 as recommended); **implementation approved** (22 December 2026); committed `ec2d183`; post-commit reviews Pass and Conditional Pass, addressed in WP10b (`4ebcdba`, CI green); Antigravity's owed post-commit review Pass |
| Session | ESR-0063 |
| Work Package | WP10: EBG-0205 (B1) and EBG-0206 (B2), required before go-live (WR-ESR0063-001, D-4) |
| Risk class | High-risk (a Child-safety control): both reviewers |

---

# 2. Purpose

If the model behind Child and Guest moderation is replaced, JARVIS today carries on and trusts its answers. After this Work Package it notices, refuses those conversations, and tells an Administrator how to repair it (EBG-0205).

It also closes the two outside settings that matter for safety in the installed app, and makes a third visible (EBG-0206). These settings could point the checker at another machine, make the engineering status run a script from a chosen folder, or start JARVIS on an empty household.

---

# 3. Repository Context Investigated

- `jarvis/interfaces/moderation.py`: every check goes through `ModerationService._run` and `_ask`, and "could not check" (`UNCHECKED`, `checked=False`) already refuses the turn with `UNAVAILABLE_TEXT`. `check_input` returns early for empty text and for text that only imitates the checker, and `check_output` allows an empty reply. `prewarm()` loads the checker at start, at sign-in and on `ollama.useModel`.
- `jarvis/runtime.py`: every Child or Guest answer, local (`converse`) or from Claude (`escalate`), goes through `GuardianRuntime._moderate`. Voice only fills the message box or reads out a reply that has already been checked.
- `jarvis/interfaces/ollama_setup.py`: `status()` and `recommendation()` read `/api/tags` at the **setup** address and say only whether the checker's **name** is there. `PullManager` downloads there too.
- `jarvis/config/ollama_models.py`: `CLASSIFIER` has no identity.
- `src/LocalAiPanel.jsx` and `src/FirstRun.jsx` hide the download button once the name is there. `src/ChildrenSafety.jsx` (`checkerText`) says "installed and ready" on the name alone.
- `jarvis/interfaces/stdio_rpc.py`: one setting (`JARVIS_OLLAMA_ENDPOINT`) serves chat, setup and moderation. `ModelWarmup(setup.endpoint, ...)` unloads the checker at the setup address. `_ollama_pull` allows Adults as well as Administrators (`MODEL_MANAGER_ROLES`).
- Tests that move the address: `scripts/smoke_windows_packaged.py` (`127.0.0.1:9`), and the Rust live test in `src-tauri/src/lib.rs` (`10.255.255.1:11434`, an address that never answers, **not on this computer**).
- No code tells the installed app from a source run, except `leftover_cleanup.py` (`sys.frozen`).
- The engineering status (`jarvis/gia/engineering_observability.py`, `gia-engineering` agent) and the knowledge graph (`jarvis/interfaces/knowledge_graph.py`) follow `JARVIS_REPOSITORY_ROOT` (`jarvis/repository.py`).
- The data folders follow `JARVIS_IDENTITY_DB_PATH`, `JARVIS_MEMORY_DB_PATH`, `JARVIS_MEMORY_BACKUP_DIR`, `JARVIS_LOG_DIR` and the home folder, which `Path.home()` takes from `USERPROFILE` on Windows and `HOME` elsewhere.

---

# 4. Scope (design)

## 4A. Which checker: the model's own identity, not Ollama's label

**Measured 21 December 2026 (v0.2's plan corrected):** the fingerprint that `/api/tags` reports is **not** stable. For the same files, Ollama 0.40.6 reports `494147e0…` (the publisher's manifest, which it records when it rewrites the stored manifest), and Ollama 0.9.0 reports `3ba52c2f…` (the stored file as it is now). Relying on it would have refused every Child and Guest after an Ollama change, the lock-out Copilot warned of.

**What is the same on both:** `/api/show` names the weights file by its SHA-256, `f2380ab40b82d64d967cf72371d75148736573895fe93d935bdd05c783667a83`; the instructions template hashes to `c66236bd…`, the name of its stored file; and the parameters are `temperature 0`. Ollama names stored files by their SHA-256 and checks them on download.

**The same weights can be given other behaviour** (Copilot re-check, High): a hidden instruction (`SYSTEM`), example messages (`MESSAGE`), an add-on (`ADAPTER`), an image part, or other parameters. Ollama writes every one of these into the model's description (`modelfile`), which it builds from the stored settings. On both versions the checker's description has only `FROM` (one weights file), `TEMPLATE`, `PARAMETER temperature 0` and `LICENSE`; `system`, `messages` and `projector_info` are absent. The two versions differ in fields that only describe the model: 0.9.0 adds `tensors`. So checking every field strictly would lock households out after an ordinary Ollama update, and ignoring unknown settings would let one through.

**The identity, therefore:**
1. The `modelfile` is read with a parser that follows Ollama's own syntax: a setting starts a line, and `"""` encloses text over several lines. These settings must appear: exactly one `FROM` naming a stored file `sha256-<64 hex>`, whose digest must match; exactly one `TEMPLATE`, whose exact bytes must hash to the known value; and `PARAMETER` lines that, as a sorted set of name and value with spaces normalised, must equal the known set exactly. `LICENSE` is ignored.
2. **Different:** any `SYSTEM`, `MESSAGE`, `ADAPTER` or extra `FROM`, or a non-empty `system`, `messages` or `projector_info` field.
3. **Unknown, "JARVIS needs an update":** any other setting JARVIS does not recognise, or a reply that cannot be read. This keeps the check closed and tells the Administrator what to do.
4. Every other top-level field (`details`, `model_info`, `tensors`, `capabilities`, `modified_at`, `license` and future ones) describes the model and is ignored. `details` is never trusted.

| # | Change |
|---|--------|
| C1 | `CatalogModel` gets `identities`: a **list** of known good (weights SHA-256, template SHA-256, parameters) for the checker. A release can add a new identity while keeping the old one (Copilot M-3) |
| C2 | `ModerationService.identity()` calls `/api/show` at moderation's own address, through `sentinel.endpoints.open_url`, and applies 4A. Its limit is measured in the build with the checker running on the processor under load, set to a few seconds inside the turn's deadline, with one quick retry; a reply of 200 with missing or empty fields is **unknown**, never a match. It answers: **match**; **different**; or **unknown**, with a reason (Ollama not answering, checker not downloaded, or its details unreadable) |
| C3 | It runs **first** in `check_input` and `check_output`, before any early return, and at the start of `prewarm()`. It is never remembered from one turn to the next. With no `ModerationService`, a Child or Guest turn is still refused, as today |
| C4 | **Different** or **unknown:** the turn is refused as `UNCHECKED`, so the Child or Guest sees the existing `UNAVAILABLE_TEXT` and is told nothing about the checker. A **different** checker is not loaded, and is recorded as a new kind of safety event, "Safety checker changed", at most once an hour through `SafetyEventStore`, for local and Claude turns alike. The label is added wherever the kinds are listed: `ALL_LABELS`, `LABEL_NAMES`, `CATEGORY_NAMES` and the data map, and the test that keeps them equal |
| C5 | **The screens.** Settings, AI models (`LocalAiPanel`), first run (`FirstRun`) and Children and safety (`ChildrenSafety`) all show one of three states, each with its own wording for an Administrator. **Different:** "The safety checker on this computer is not the one JARVIS knows. Children and guests get no answers until it is downloaded again", with a **Download again** button. **Unknown:** what is wrong (Ollama not running, not downloaded, or details unreadable). The button follows identity, not the name. An Administrator also sees the warning at sign-in, and at start when already signed in with no PIN set |
| C6 | **After a download:** only when a download of the checker **completes** is it checked again. If it still differs, the publisher has changed it: "JARVIS needs an update to use this safety checker." Download again is then not offered for this download, so it cannot loop. A failed or cancelled download changes nothing |
| C7 | **The checker stays on this computer.** In the installed app, moderation accepts an Ollama address only if its host is exactly `127.0.0.1`, `::1` or `localhost`, parsed with `urllib.parse` (no user name or password part), with any port. Otherwise it uses `http://127.0.0.1:11434`, and the screen says so. Moderation gets its own address, and the checker's status, its downloads, Download again, its identity and its unloading on closing all use that address, not the chat address (Antigravity H1). The chat setting still works for chat |
| C8 | **Installed or from source:** one function, `jarvis/packaging.is_installed_app()`, which reads `sys.frozen` and can be replaced in tests (Copilot H-1). In the installed app, `EngineeringStateObserver` refuses before running `git` or Python, so both `gia.engineeringStatus` and the `gia-engineering` agent answer "only available from source". The knowledge graph keeps `JARVIS_REPOSITORY_ROOT`, because it only reads documentation, and says so in the code. **Corrected in the build (5A):** the knowledge graph also runs `git ls-files` in that folder, to list the documents. **Changed by the Programme Sponsor (21 December 2026):** the knowledge graph is refused in the installed app too. `resolve_repository_root()` (`jarvis/repository.py`) refuses there, before any folder is chosen, so neither feature can run `git` in the installed app |
| C9 | **An unusual data folder is shown.** Settings says in one line, naming no path, when any of the four data folder settings is in use, or when the home folder differs from the account's own profile folder. That folder is asked of the operating system directly, not taken from `USERPROFILE` or `HOME`, and the two are compared after resolving links and letter case. The four settings ignore blank values in the same way everywhere, the PIN reset tool included. It is shown to Adults as well as Administrators (`platform.status`) |
| C10 | **D-2 in the backend:** downloading the checker is for Administrators only, in `_ollama_pull` and `_ollama_cancel_pull`, not only on the screen. Adults can still download chat models |

**Not changed, and why:** the voice and Home Assistant settings and Ollama's own `OLLAMA_MODELS` are not part of C9. They do not decide who JARVIS thinks the household is, and EBG-0208 (B6) handles the model folder. Home Assistant and agent calls are not moderated today (EBG-0207).

Adults and Administrators are not moderated, so nothing changes for them.

---

# 5. Evidence Pack

| Item | Content |
|---|---|
| Identity across Ollama versions | On 0.40.6 (the PC) and 0.9.0 (in Docker, given the PC's model folder read-only), 21 December 2026: the same weights, template and parameters; no `SYSTEM`, `MESSAGE`, `ADAPTER` or image part; the whole description, with the stored file's path replaced by its digest, hashes the same. Top-level fields differ (`tensors` on 0.9.0 only). The `/api/tags` fingerprint differs between them (4A) |
| Cost | One `/api/show` per check, on this computer; to measure in the build (`/api/tags` took 36 to 82 ms) |
| **Still to prove** | The same identity on the Mac, all of 4A's parts, which uses the same publisher files (Mac visit 1, one command). This must be done before the release that brings WP10 (D-4) |
| Lifecycle | No new thread or process; the calls run where the checks run now, inside the turn's deadline |

## 5A. Build record (v0.5, 21 December 2026)

**Built as designed**, C1 to C10, with these findings:

| Item | Result |
|---|---|
| The description's licence | Ollama writes a licence over several lines inside single double quotes **without escaping**, and Meta's licence text holds quotes. Ollama also gives the licence texts on their own (`license`), so the parser ends each licence where its text, as given there, ends (after the implementation review; see Section 9). Ending wrongly can only refuse, never match, and the licence texts read must equal the `license` field |
| Order of settings | `MESSAGE` lines come **after** `LICENSE` (measured with a made-up model), so the licence cannot be treated as "the rest of the text" |
| Windows line endings | Found by hand: a model made from a file with Windows line endings keeps `\r` in its stored text, which the description's lines lose. The template and licence are compared with line endings made alike, and only after the checks for **different**, so a changed checker is named as changed, not as unreadable. Lines split at `\n` only. Tests added |
| A parameter with a tab | Found by a test: name and value are now split at any spacing |
| C2's limit | **5 seconds, one retry**, always inside the turn's deadline. Measured on the PC with the checker classifying and `qwen3.5:4b` writing a long answer at the same time, and the whole test suite running: median 15 ms, slowest 47 ms |
| By hand, on the PC | A second Ollama (port 11500) with its own model folder, so the household's checker was not touched. A copy of the checker with one added instruction (`SYSTEM`), under the checker's name, through the real backend from source: the Administrator's status said **different** with **Download again**; the Child's two questions got the usual "I can't check" reply; one "checker changed" event was kept; the changed copy was never loaded. The genuine checker made there: **match**, the Child's questions passed the checker. That Ollama's `/api/tags` fingerprint for the same files was a third value (`55c17b5a…`), confirming 4A. Both removed afterwards |
| The screens | The screen is called **AI models** (a view of its own, no longer under Settings); first run shows it through the same panel. The guides said "Settings, Local AI", out of date since the redesign: corrected where touched. The wording lives in one file (`src/checkerState.js`) |
| The knowledge graph (C8) | It does run `git ls-files` in `JARVIS_REPOSITORY_ROOT`, so the design's "only reads documentation" is not exact. Raised with the Programme Sponsor, who decided (21 December 2026) to refuse it in the installed app too. Done in `resolve_repository_root()`, with tests that `git` never runs even when the setting names a checkout, and that a run from source is unchanged |
| Tests | Python: the whole suite passed (1,623; 5 skipped), with 102 new checker tests. Screens: the whole Chromium suite passed (216), with 6 new. Rust: the tests compile with the new listener |
| Download again after a restart | The "needs an update" flag (C6) is kept while JARVIS runs. After a restart, Download again is offered once more, and its completion sets the flag again: one more download, never a loop |
| A busy Ollama | An error 5xx from Ollama is asked once more, like no answer at all; then the turn is refused |
| The Ollama 0.9.0 reply and the Linux check (22 December 2026, after Docker was restarted) | The real 0.9.0 reply is saved as test data, with the model folder replaced, and matches the known identity; the test now fails, instead of skipping, if either version's data is missing. The CI Python steps in `python:3.12-slim`: ruff clean, versions agree, 1,894 tests passed and 8 skipped, the repository check passed with 0 errors; rerun after the Antigravity fixes, 1,902 passed and 8 skipped |

---

# 6. Explicitly Out of Scope

- A model file edited in place, or a false Ollama on this computer: both need control of the computer account (WR-ESR0063-001, Section 6). A false Ollama can claim any identity.
- Replacing the checker with a stronger one (EBG-0200), which adds its identity to C1's list.
- Between the check and the answer the model could still be swapped. The check of the reply narrows this but does not close it.
- **A future Ollama that fills the `system` or `messages` field by default** (Copilot post-commit L1). The genuine checker would then be named as changed. That fails closed and shows plainly: Download again, then "JARVIS needs an update", and a JARVIS update adds the new identity. Ollama's own `system`, `messages` and `projector_info` fields are empty on 0.40.6 and 0.9.0 (test data in `jarvis/tests/data/`).

---

# 7. Validation Requirements

- **Unit tests:**
  - Each state at the start of a check, before a question, before a reply, at prewarm (no load on different), and when the checker changes between question and reply.
  - The early-return paths: empty text and text that imitates the checker.
  - The Claude path for a Child.
  - A Guest who is not signed in.
  - Moderation absent.
  - The limit and the retry; a reply of 200 with missing or empty fields is unknown.
  - 4A's parser, on the real descriptions from both Ollama versions (stored as test data, licence text included) and on made-up ones: an added `SYSTEM`, `MESSAGE` or `ADAPTER`, a second `FROM`, a `FROM` naming another model or a path, a changed template byte, an extra or changed parameter, spacing and order of parameters, an unknown setting, and `system`, `messages` or `projector_info` present.
  - A list of two identities, and a release test that every identity has all its parts.
  - The safety event for a changed checker holds no child's words.
  - The once-an-hour event limit, with a fake clock, and the label lists kept equal.
  - C6 after completed, failed and cancelled downloads, and no loop.
  - C7: a table of addresses (`127.0.0.1@evil`, `localhost.evil.com`, `127.0.0.1.evil.com`, `0.0.0.0`, `127.0.0.2`, `[::1]` and others), and status, download, identity and unload at moderation's own address.
  - C8 and C9, with the installed-app function on and off.
  - C10: an Adult refused for the checker but allowed for a chat model.
- **The Rust live test** moves to a listener of its own on `127.0.0.1` that accepts and never answers, so it still hangs as it must, and nothing reaches the real Ollama. A switch to turn moderation off for tests is **not** added: it would be a way round a child-safety control (Copilot). The release smoke test (`127.0.0.1:9`) already stays on this computer.
- **Screen tests** for the three states on all three screens, for each role.
- **By hand on the PC:** a small harmless model copied under the checker's name in a **separate** Ollama store, so the household's own checker is not touched; the packaged-app checks; Linux in Docker.

---

# 8. Questions and Decisions

| ID | Decision | Recommendation |
|---|---|---|
| D-1 | The publisher changes the model under the same name: refuse until JARVIS is updated? | **Yes.** An unknown checker has not been measured with our own tests. It affects only a new download, and the guide tells households what to do meanwhile |
| D-2 | Who may download it again? | **Administrators only**, enforced in the backend (C10). With no Administrator signed in, the child gets the usual reply and the Administrator sees the warning at the next sign-in |
| D-3 | The checker's address, in the installed app | **This computer only** (C7), rather than one fixed address |
| D-4 | Build before the Mac proof? | **Yes, build now; prove it on the Mac before the release that brings it.** The identity is the publisher's own files. If the Mac differs, its identity is added to the list before release |
| D-5 | A setting in the model's description that JARVIS does not recognise | **Refuse as unknown**, telling the Administrator JARVIS needs an update, rather than ignore it. Fields that only describe the model are ignored, so an ordinary Ollama update does not lock out |

**Programme Sponsor (21 December 2026):** D-1 to D-3 approved in advance of the reviews, as recommended in v0.2. They are unchanged in substance. **Design approved, D-1 to D-5 as recommended** ("Approved as recommended", 21 December 2026).

**Commit contents (with the build):**
- the code and tests;
- the user guide, the parents' guide (what to do while JARVIS needs an update) and the data map (the new kind of event);
- this EIP;
- EBR-0001: EBG-0205 and EBG-0206. EBG-0176 records that its design was drafted and decided, and its "8 GB card" becomes general wording (Copilot's WP4b post-commit L2 and L3);
- ESR-0063, PST-0001 and REG-0001.

---

# 9. Review Record

**Design reviews of v0.2 (21 December 2026): Copilot Conditional Pass** (one High, three Medium, four Low) **and Antigravity Conditional Pass** on its higher setting (one High, four Medium, two Low). Both found that the design fails closed, and that no Child or Guest answer escapes the check (local, Claude, voice, prewarm).

| Finding | Disposition |
|---|---|
| Antigravity H1: the status, Download again and the re-check would use the chat address | **Adopted:** C7, moderation's own address for all of them |
| Copilot H-1: no way to tell the installed app | **Adopted:** C8's single function, replaceable in tests |
| Copilot: the Rust live test uses an address not on this computer; split unloading by address | **Adopted:** Section 7, a local listener that never answers; C7 |
| Copilot M-1: the check must come before any early return | **Adopted:** C3 |
| Copilot M-2: a different Ollama could lock everyone out; Download again could loop; give "unknown" its reasons; a short limit and a retry | **Adopted, and proved needed:** the `/api/tags` fingerprint differs between Ollama versions (4A), so v0.3 checks the model's own identity instead; C2, C5, C6 |
| Copilot M-3: keep a list so a release can add one | **Adopted:** C1 |
| Antigravity M1: Adults can download the checker in the backend | **Adopted:** C10 |
| Antigravity M2: Children and safety would still say "ready"; the reply must stay `UNAVAILABLE_TEXT`; the new event in every list, once an hour on both paths; warn an Administrator signed in at start | **Adopted:** C4, C5 |
| Antigravity M3: re-check only after a completed download; the button follows identity | **Adopted:** C5, C6 |
| Antigravity M4: ask the system for the account's own folder; blank values; Adults see it too | **Adopted:** C9 |
| Copilot L-1, Antigravity L2(b): parse addresses properly; exact host names | **Adopted:** C7 and its test table |
| Copilot L-2: other settings in C9 | **Answered** under "Not changed" in Section 4 |
| Antigravity L1: refuse in the observer, before running anything; the knowledge graph | **Adopted:** C8 |
| Copilot L-3, Antigravity L2(c): more tests | **Adopted:** Section 7 |
| Antigravity L2(d): commit contents | **Adopted:** Section 8 |
| Copilot L-4: D-2 with no Administrator signed in | **Adopted:** D-2 |

**Copilot re-check of v0.3 (21 December 2026): Conditional Pass.** Every earlier finding is addressed. New:

| Finding | Disposition |
|---|---|
| High: the same weights with a hidden instruction, example messages, an add-on or other parameters would match | **Adopted:** 4A reads the whole description; such a checker is **different** |
| Medium: list the fields allowed, rather than those refused, so a new one cannot slip through | **Adopted for settings** (4A, D-5). **Not for top-level fields:** measured, Ollama versions differ in fields that only describe the model, so a strict list would lock households out; the description holds every setting that changes behaviour |
| Medium: define how parameters are compared | **Adopted:** 4A, a sorted set with spaces normalised, exactly equal |
| Medium: record the other fields as empty on both versions | **Done:** Section 5 |
| Low: a 2 s limit may lock out under load; an empty reply must be unknown | **Adopted:** C2 |
| Low: no child's words in the event; the Mac proof covers every part; each identity complete | **Adopted:** Section 7, Section 5 |

**Implementation review (Copilot, 21 December 2026): Conditional Pass**, no High. Ran the checker, moderation, RPC and escalation tests (373 passed).

| Finding | Disposition |
|---|---|
| Medium 1: the licence's end was guessed from the text (a line ending in a quote, then a line in capitals), so an unusual licence could end early and lock out the genuine checker, which Download again cannot fix | **Fixed**, not only recorded: the parser ends each licence where Ollama's own licence text ends. Text in a licence that only looks like a setting is now read as licence text, which Ollama does not apply; a real hidden instruction still shows in Ollama's `system` field and makes the checker different. Tests added, including the reviewer's example |
| Medium 2: the Ollama 0.9.0 test data, the Linux check and the Mac check are missing | **Fixed (22 December 2026):** the 0.9.0 data is added and its test no longer skips; the Linux check passed (5A). The Mac check is D-4, before the release that brings WP10 |
| Low: Download again returns once after a restart | **Recorded** in 5A |
| Low: an error 5xx from a busy Ollama refuses the turn without a retry | **Fixed:** asked once more |
| Low: the parents' guide says "you are warned" | **Fixed:** "an Administrator is warned on signing in" |
| Low: the swap window between the check and the answer | Already out of scope (Section 6) |

**Implementation review (Antigravity, high level, 22 December 2026): Conditional Pass**, no High. Ran the repository check, ruff and the checker, moderation, RPC and escalation tests (384 passed). It found no Child or Guest turn that escapes the check and no reply the parser wrongly calls a match.

| Finding | Disposition |
|---|---|
| Medium 1: a changed checker with a message, hidden instruction or parameter over several lines is unreadable, not different, so it is recorded as unavailable and no Download again is offered; a future template over several lines with no `"` would not be read | **Fixed:** Ollama's `system`, `messages` and `projector_info` fields are checked before the description; if the description cannot be read but Ollama's own `parameters` field already differs, the checker is different (never a match); a template in single quotes ends where Ollama's template text ends, as a licence does. Tests added |
| Medium 2: the three screens wait for the conversation's Ollama to be running, but in the installed app the checker may be at another address | **Fixed:** the warning, Children and safety and the checker card follow the checker's own state; the card, with its address note and Download again, shows whether or not the conversation's Ollama is running. Test added |
| Medium 3: the data-location notice is hidden in first setup, before any profile exists, and C9's line in Settings is missing | **Fixed:** the notice is asked for and shown before any profile exists and during first setup; Settings says so in one line under Your data. Tests added; guides updated |
| Low 1: a blank or comment line after a licence, or a quoted weights path, would make the description unreadable | **Fixed:** both read; tests added |
| Low 2: an Adult is shown Cancel for the checker's download; missing tests | **Fixed:** the button is shown only to an Administrator for the checker; tests added for an Adult cancelling, the screens with the conversation's Ollama stopped, and first setup |
| Low 3: the guides say nothing about what to do while JARVIS needs an update; the role table; ESR and PST text out of date; REG-0001 line endings | **Fixed**, except the line endings: those are the working copy only; `.gitattributes` stores every text file with LF, as the index shows |

**Post-commit reviews of `ec2d183` (22 December 2026).** Copilot: **Pass**, no High or Medium, three Lows. Antigravity: no verdict; its weekly Gemini allowance was used up (resets 23 December). In its place, GitHub Copilot with OpenAI's `gpt-5.3-codex`: **Conditional Pass**, one Low. That run also showed that GitHub Copilot had been reviewing with its account default, **Claude Sonnet 5.5**, so Copilot reviews were not independent of the Claude implementer; WP11 makes the reviewer script name a non-Claude model. CI: Rust's formatting check failed on Linux and macOS (one test line in `src-tauri/src/lib.rs`, formatted in WP10b); WebKit's six failures were already there at `d5fe9f5` (EBG-0214).

| Finding | Disposition |
|---|---|
| Copilot L1: a future Ollama that fills `system` or `messages` by default would lock out the genuine checker | **Recorded** in Section 6; it fails closed and can be recovered |
| Copilot L2: Children and safety tells any reader to install the checker under AI models | **No change:** Children and safety is shown only to an Administrator (`SettingsView.jsx`, `canChangeHouseholdSettings`) |
| Copilot L3: REG-0001 revision 3.862 dated 21 December names this EIP's 0.6; EBG-0205 Completed while the Mac proof is open | **Fixed:** 3.862 names 0.5, the later versions have their own revision; EBG-0205 says the Mac proof is carried with Mac visit 1 |
| GPT reviewer L: PST-0001's Current Phase still says WP10 is in review | **Fixed** |
| CI: `cargo fmt --check` | **Fixed** (WP10b) |

**WP10b and the owed review.** WP10b was committed `4ebcdba` (22 December 2026); CI run 51035782693 green (WebKit's known failures, EBG-0214, aside). **Antigravity's owed post-commit review of `ec2d183` with `4ebcdba` (bridge `ESR-0063`/`WP10-post-agy`, 23 December 2026, Gemini, medium): Pass**, no High or Medium: no path reports a changed or non-genuine checker as genuine; the screens and the backend agree; the knowledge graph is refused in the installed app; nothing private in the committed files; 518 targeted tests passed. One Low, fixed with ESR-0063 WP12: EBG-0206's completion note did not name the Programme Sponsor's knowledge-graph extension or the commit.

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.8 | 24 December 2026 | Claude Engineering Implementer | WP10b's commit and CI, and Antigravity's owed post-commit review (Pass, one Low fixed with ESR-0063 WP12), recorded. |
| 0.7 | 22 December 2026 | Claude Engineering Implementer | Approved and committed (`ec2d183`); post-commit reviews and CI recorded and addressed (WP10b, Section 9); a risk added to Section 6. |
| 0.6 | 22 December 2026 | Claude Engineering Implementer | The Programme Sponsor's decision on C8: the knowledge graph is refused in the installed app too (Section 5A). The Ollama 0.9.0 test data and the Linux check added (Copilot Medium 2). Antigravity's implementation review addressed (Section 9). |
| 0.5 | 21 December 2026 | Claude Engineering Implementer | Copilot's implementation review addressed (Section 9). Built. Build record added (5A): the licence and line-ending rules of the description, the measured 5-second limit, the check by hand with a second Ollama, C8's knowledge-graph note corrected. |
| 0.4 | 21 December 2026 | Claude Engineering Implementer | Copilot re-check addressed: the whole model description is checked (no hidden instruction, examples or add-on), parameters compared exactly, unknown settings refused (D-5); proved on two Ollama versions. |
| 0.3 | 21 December 2026 | Claude Engineering Implementer | Both design reviews addressed. The `/api/tags` fingerprint found to change between Ollama versions; the check now uses the model's own identity (weights, template, parameters), proved the same on two versions. C8 to C10 added; D-4 added. |
| 0.2 | 21 December 2026 | Claude Engineering Implementer | WP4 decided (D-4 yes): EBG-0205 and EBG-0206; C7 allows this computer only, so the release smoke test still works; the checker is unloaded at its own address; C9 made precise. |
| 0.1 | 20 December 2026 | Claude Engineering Implementer | First draft. |
