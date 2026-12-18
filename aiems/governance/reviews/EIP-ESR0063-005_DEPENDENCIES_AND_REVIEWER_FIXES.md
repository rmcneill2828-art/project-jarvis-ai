# EIP-ESR0063-005 - Dependency Updates and Reviewer-Runner Fixes

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-005 |
| Title | Engineering Implementation Package: WP5 Dependency Updates (EBG-0184) and Reviewer-Runner Fixes (EBG-0196, EBG-0170) |
| Version | 0.6 |
| Status | Design approved (D-1 to D-6 as recommended); built; approved and committed (`5c299f7`); CI green; post-commit reviews Copilot Pass and Antigravity Pass |
| Session | ESR-0063 |
| Work Package | WP5 |
| Risk class | Standard for the low-risk updates; the shell plugin, `av` and the release action need care (Section 4.1). Both reviewers for the built result, because it touches the release workflow and the backend's start-up. |

---

# 2. Purpose

* **EBG-0184**: ten open Dependabot pull requests (Programme Sponsor decision, 21 November 2026: one gated batch, applied locally - a GitHub merge would put commits on `main` outside `submit-response` - then each pull request closed with a comment naming the commit).
* **EBG-0196**: `scripts/run_reviewer.py` looks for its failure phrases in the reviewer's whole output before checking whether a verdict was recorded, so a review that quotes them is reported as a failure; and it knows only Copilot's quota wording, so Antigravity's quota error shows as "no verdict". Both cost time on 8 December 2026 (ESR-0063 WP1 and WP2).
* **EBG-0170** (folded in, same script): two reviewers started in the same second write to the same output file name.

---

# 3. Repository Context Investigated

| Pull request | Change | Files |
|---|---|---|
| #41 | `softprops/action-gh-release` 3.0.2 → 3.0.4: **shipped** in `66e6ccf` (ESR-0063 WP6), release run 48831362353 success | `release.yml` |
| #42 | `actions/setup-python` 7.0.0 → 7.1.0 | `ci.yml`, `release.yml` |
| #43 | `@vitejs/plugin-react` 6.1.1 → 6.2.1 | `package.json`, lock |
| #44 | `tauri-build` 2.7.1 → 2.7.2 | `Cargo.lock` |
| #46, #50 | `tauri-plugin-shell` 2.4.0 → 2.6.0 (Rust crate and npm package) | `Cargo.lock`; `package.json`, lock |
| #47 | `@playwright/test` 1.63.0 → 1.64.1 | `package.json`, lock |
| #48 | `lucide-react` 1.52.0 → 1.69.0 | `package.json`, lock |
| #51 | `av` requirement `<19` → `>=19.0.2,<20` | `pyproject.toml` |
| #54 | `ruff` 0.17.1 → 0.17.6 (superseding #45, #52, #53) | `pyproject.toml` |
| #56 (new) | `actions/setup-node` 7.1.0 → 7.2.0, six uses | `ci.yml`, `release.yml` |
| #57 (new) | `piper-tts` floor 1.8.0 → 1.9.0 (the provider is not registered in production, only kept buildable) | `pyproject.toml` |
| #58 (new) | `tauri-plugin-dialog` 2.8.4 → 2.9.0, Rust crate only; also moves native Linux toolkit crates | `Cargo.lock` |
| #59 (new) | `softprops/action-gh-release` 3.0.4 → 3.0.6 (replaces #41 and #55; its diff leaves the version comment saying 3.0.4) | `release.yml` |

* **`av` was capped below 19 on purpose** at ESR-0062 WP3 (EIP-ESR0062-003): PyAV 19 broke `faster-whisper`'s audio decoding on fresh installs, including the CI-built sidecars.
* The release workflow's actions are pinned to **commit** SHAs (ESR-0062 WP1 found a pin to a tag object and fixed it); an update must keep that.
* The backend is started through `tauri-plugin-shell`'s sidecar API, and its graceful shutdown was verified at ESR-0060 (EBG-0154, EBG-0158).
* `run_reviewer.py` `run()`: writes the output, then `QUOTA_MARKER in output` → exit 3, `REFUSED_MARKER in output` → exit 4, and only then looks for a new `sender: reviewer` transcript entry. Output files are named by session, WP and a timestamp to the second.

---

# 4. Scope

## 4.1 Changes

| # | Change |
|---|--------|
| U1 | **Low risk, applied together**: #42, #43, #44, #47, #48, #54, #56, #57. `actions/setup-python` replaced in **all seven uses** (five in `ci.yml`, two in `release.yml`) and `actions/setup-node` in all six (four and two), each with a verified **commit** SHA and a correct version comment. Ruff 0.17.6 pinned in `pyproject.toml` only; new findings fixed, or a rule wrong for this code recorded. `piper-tts` 1.9.0: its provider tests pass. **`lucide-react` jumps 17 minor versions** (Copilot M1): icons can be renamed or removed, so `npm run build` and the full Playwright run must both be green (browsers reinstalled locally for Playwright 1.64.1), and the WebKit job must still fail only the known five microphone tests. `Cargo.lock` must still hold a single `windows-sys` 0.61 copy. |
| U2 | **The shell plugin, crate and npm package together** (#46 with #50): range and both lock files moved to 2.6.0 together; the 2.5 and 2.6 changelogs read. `src-tauri/capabilities/default.json`, the only capability file, has no shell permission and stays byte-identical. **What the plugin actually does here** (Antigravity M2): only **packaged Windows** starts and stops the backend through it; macOS uses `std::process::Command` directly. So: (a) read in the 2.6.0 source that `CommandChild` still solely owns the backend's input pipe, so dropping it closes the pipe; (b) on the real packaged Windows app, an **idle close finishes well under the 3-second grace**, proving a graceful stop and not the forced kill that would otherwise hide a regression; (c) replies and notifications arrive, and a busy close is still forced; (d) macOS: the CI `.app` build and its backend smoke test, with opening the app at Mac visit 1. |
| U3 | **`av` (#51): declined** (`faster-whisper` 1.2.1 still passes the `metadata_errors` argument that PyAV 19 removed). #51 closed with that reason; a Dependabot ignore for `av` 19 and above under `pip`; the comments in `.github/dependabot.yml` and `pyproject.toml` name each other, so lifting the cap also removes the ignore; the `faster-whisper` version and the date checked recorded. **No voice self-check change**: `jarvis/interfaces/voice_self_check.py` already decodes through `faster_whisper.audio.decode_audio` (Antigravity L1; Copilot M3 was accepted at v0.2 without reading it). |
| U4 | **Not in this WP**: **#59** (release action 3.0.6) waits for the next release commit, like #41 before it, because only a real release run proves it; its version comment must be corrected when applied. **#58** (dialog plugin) waits for the next batch: it moves native toolkit crates, its npm half has no pull request yet, and it needs the backup folder picker checked by hand. Both stay open. |
| U5 | **Two small screen defects** found on the installed app (D-5): **EBG-0201**, the PIN forms laid out one label and box per line; **EBG-0199**, the Claude status read again after a key is saved, removed or tested. A Playwright test for each. |
| U6 | **User guide**: Section 1 still names the `0.2.1` installer files; corrected to `0.2.2` (Antigravity's WP6 review, L1). The softer wording it suggests for "the tricks published so far" goes with the next edit of the public page, under EBG-0200, so the page and the parents' guide change together. |
| R1 | **EBG-0196**: under a lock, `run_reviewer.py` counts the transcript's `sender: reviewer` entries **before** the run and accepts only entries added after it (not a timestamp to the second, which could claim an earlier run's verdict). **A new verdict means success** (exit 0) whatever the output quotes; a warning only if Antigravity's own refusal banner appears. With no new verdict, failure phrases are looked for in **both** the error and the standard output: Copilot's quota phrase (case-insensitive), or **either** `RESOURCE_EXHAUSTED` **or** "Individual quota reached" for Antigravity, exit 3; a refused tool, exit 4; anything else, exit 5. The fixture is the real output of 8 December 2026. `TimeoutExpired`: partial output handled as bytes, text or nothing, the transcript checked before exit 5. **The lock is an operating-system file lock** (`msvcrt` / `fcntl`, standard library), released if the run is killed, so it can never go stale; a second run refuses (exit 2). The success message names the tool. Tests for each case. |
| R2 | **EBG-0170**: prompt and output file names gain the tool name, microseconds and the process id, so two runs cannot collide; a test. |
| R4 | **Antigravity's reasoning level (D-4)**: `gemini-4-carbon-medium` by default; `--level medium` or `--level high`, a **closed choice**, never a free model name, so it cannot select a Claude or orchestrator model. Both are tested against that guard. The constant's comment says the Gemini 4 models share one allowance, so medium slows its use and is not a fallback once it has run out. One live review on medium. PST-0001's reviewer note updated. |
| R3 | **Records**: each applied pull request closed with a comment naming the commit, after the commit is pushed; #51 closed with its reason; EBR-0001 (EBG-0184, EBG-0196, EBG-0170, EBG-0199, EBG-0201). |

## 4.2 Programme Sponsor decisions

| ID | Decision | Recommendation |
|----|----------|----------------|
| D-1 | `av` 19 (#51) | **Decline** (confirmed by the design review: `faster-whisper` 1.2.1 still passes an argument PyAV 19 removed), with an ignore rule so it is not re-proposed every week. |
| D-4 | Antigravity's reasoning level (Programme Sponsor's suggestion, 8 December 2026: four reviews on `gemini-4-carbon-high` used up the account's quota) | **`gemini-4-carbon-medium` by default**, `--level high` for a High-risk review (R4). |
| D-5 | Fold in the two small screen defects, EBG-0199 and EBG-0201 (U5). This widens the WP beyond dependencies. | **Yes**: both are small, and the full Playwright run this WP needs anyway covers them. |
| D-6 | The four newer pull requests | **Take #56 and #57; hold #58 and #59** (U4). |
| D-3 | The release action (#41) | **Done**: shipped with `0.2.2`, its release run a success. |
| D-2 | Fold EBG-0196 and EBG-0170 into this WP | **Yes**: same script, small, and both cost reviewer time and quota today. |

---

# 4A. Commit Contents (expected)

`.github/workflows/ci.yml`, `.github/workflows/release.yml`, `.github/dependabot.yml`, `package.json`, `package-lock.json`, `src-tauri/Cargo.lock`, `pyproject.toml`, `scripts/run_reviewer.py`, `scripts/tests/test_run_reviewer.py`, `src/App.jsx`, `src/FirstRun.jsx`, `src/SettingsView.jsx`, `src/shell.css`, `tests/e2e/app.spec.js`, `docs/user/USER_GUIDE.md`, `aiems/governance/reviews/EIP-ESR0063-005_DEPENDENCIES_AND_REVIEWER_FIXES.md`, `aiems/governance/sessions/ESR-0063_ENGINEERING_SESSION_REPORT.md`, `aiems/governance/status/PST-0001_PROGRAMME_STATUS.md`, `aiems/governance/registers/EBR-0001_ENGINEERING_BACKLOG_REGISTER.md`, `aiems/governance/registers/REG-0001_CONTROLLED_ARTEFACT_REGISTER.md`; and, disclosed separately as WP6's outcome record, `aiems/governance/reviews/EIP-ESR0063-006_RELEASE_0_2_2.md`. Any further file the build needs (for example one ruff 0.17.6 requires) is added here by exact path before commit. Not included: the WP4 drafts.

---

# 5. Evidence Pack

No new dependency. CI changes: the two action versions (pinned). The Linux check in Docker before commit; CI on the commit; the shell plugin on a packaged build.

---

# 6. Explicitly Out of Scope

- Any other dependency move; React or other major versions held by ignore rules.
- Reviewer prompt or allow-list changes beyond R1 and R2.

---

# 7. Validation Requirements

Full pytest (Windows; Linux in Docker), the full Playwright run (Chromium, and WebKit unchanged), ruff 0.17.6 clean, `cargo check`/`clippy --tests`/`fmt`, `npm run build`, `npm audit` (production), `pip-audit`; `cargo test`; the packaged app on Windows (U2 b, c); a green CI run including `python-macos` and `rust-macos`; the reviewer-runner tests (R1, R2) and one real reviewer run through the fixed script.

---

# 8. Questions for the Engineering Reviewer

1. Is any of U1 riskier than it looks?
2. Is U2's check of the shell plugin enough?
3. Is U3's handling of `av` right?
4. Does R1 close the false reports without hiding a real quota failure?

---

# 9. Review Record

**Design review v0.1 - Copilot** (bridge `ESR-0063`/`WP5`, 8 December 2026): **Conditional Pass**, no High, four Medium, several Low. `gh pr view` was refused to the reviewer, so it checked the pull requests' files against the repository and EBG-0184.

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | `lucide-react` is a 17-minor jump; Playwright and the build must be green, WebKit unchanged | **Accepted**: U1, Section 7 |
| Medium M2 | The shell plugin's npm range and lock must move together; packaged start and stop on Windows **and macOS**; changelogs; capabilities byte-identical | **Accepted**: U2 |
| Medium M3 | The CI voice self-check decodes with PyAV directly, so it would not have caught the `av` 19 break | **Accepted**: U3 |
| Medium M4 | Verdict-first lets one reviewer report the other's verdict on the same WP; R2 renames files but does not stop that | **Accepted**: R1 - a lock enforces one reviewer at a time, and the message names the tool |
| Lows | All nine setup-python uses; ruff pinned once; failure phrases on error output, case-insensitive, unmatched stays exit 5; a real Antigravity quota fixture; warn on a late refusal; timeouts; tool, microseconds and process id in file names; `pip-audit`, macOS CI and #41's rollback in validation; #41 as its own commit | **Accepted**: U1, R1, R2, Section 7; #41 to the release commit (D-3) |

**Design review v0.2 - Antigravity** (bridge `ESR-0063`/`WP5`, 16 December 2026): **Conditional Pass**, no High, three Medium, five Low. Every finding was checked against the code and found correct.

| Finding | Summary | Disposition |
|---|---|---|
| Medium M1 | R1 could still hide a quota failure (error output only; both phrases needed; whole-second start time) and leave a stale lock | **Accepted**: R1 |
| Medium M2 | U2 misread the plugin's use: macOS does not use it, and a slow forced kill on Windows could pass as a graceful stop | **Accepted**: U2 |
| Medium M3 | D-4 was missing from the changes and validation; the option must be a closed choice | **Accepted**: R4 |
| Low L1 | The voice self-check already decodes through `faster-whisper` | **Accepted**: U3, change removed |
| Low L2 | Seven `setup-python` uses, not nine; one capability file, no shell permission | **Accepted**: U1, U2 |
| Low L3 | Timeout output types; the transcript checked before exit 5; warn on the real refusal banner only | **Accepted**: R1 |
| Low L4 | Cross-reference the two `av` comments; record #41 as shipped | **Accepted**: U3, D-3 |
| Low L5 | Exact paths in Section 4A; `cargo test`; local Playwright browsers | **Accepted**: Sections 4A and 7, U1 |

**Design approved** by the Programme Sponsor, 16 December 2026 (direct chat, "approve the WP5 design as recommended"), on v0.3, D-1 to D-6 as recommended.

**Added after the reviews** (not seen by either reviewer at design; both will see them in the implementation review): #56 to #59 (D-6), U5 (D-5) and U6.

---

# 9A. Build Record (16 December 2026)

| # | Built | Evidence |
|---|---|---|
| U1 | All eight updates, the lock files changed by Dependabot's own diffs, not by a wider re-resolve | `npm ci`, `npm run build`, `npm audit --omit=dev` clean; ruff 0.17.6 clean with no code change; `cargo check --locked`, `fmt`, `clippy --tests`, `cargo test` (19 passed, 1 ignored); one `windows-sys` 0.61 copy; Playwright Chromium **210 passed**, 5 skipped |
| U2 | Shell plugin 2.6.0, crate and npm | **Source read:** `CommandChild` still solely owns the input pipe; the new `kill_on_drop` is off by default; `kill()` now waits for the child, which JARVIS uses only when it has no job to hold the process. Capability file unchanged. **Packaged Windows app:** platform status "Operational", so replies and heartbeats arrive. **Closing:** see below |
| U3 | `av` 19 declined: ignore rule, the two comments naming each other. `faster-whisper` 1.2.1 is still the latest, checked 16 December 2026 | - |
| U5 | EBG-0201: the PIN forms share the Claude key form's layout. EBG-0199: the Claude status read again after save, remove or test, in Settings and first-run setup | A Playwright test for each |
| U6 | User guide 1.4: the 0.2.2 installer names | - |
| R1, R2, R4 | As designed | 81 tests in `test_run_reviewer.py`, including a lock held by a killed process |

**Windows pytest:** 1714 passed, 6 skipped. **Linux (Docker):** 1714 passed, 6 skipped, with ruff and the version check clean; this also runs the Linux (`fcntl`) lock. **Validator:** 0 errors.

**`pip-audit`:** no known vulnerabilities in the 91 packages a fresh Windows install resolves to today, the kind of install CI and release builds use. The development PC's own environment is older and **does** report some (`certifi`, `filelock`, `msgpack`, `pip`, `setuptools`, and a leftover `pillow` nothing needs); it is not shipped, and is to be refreshed after this commit.

**Closing the packaged app (U2 b, c), the installed 0.2.2 (plugin 2.4.0) beside this build (2.6.0), with throwaway data:**

| | Backend ended | Unpacker ended |
|---|---|---|
| 0.2.2, idle | 0.20 s, exit 0 | 3.09 s, by force |
| This build, idle | 0.10 s, exit 0 | 3.05 s, by force |
| This build, backend frozen | 3.05 s, by force | 3.05 s, by force |

The backend still ends gracefully, so the plugin passes. But U2's test as written, the whole idle close well under 3 seconds, **fails, and failed before this change**: the packaging's unpacker needs 6 to 10 seconds to delete its files and is stopped part way, leaving 71 to 232 MB behind at every close. Registered as **EBG-0202** (High), for its own Work Package.

**Deviations for approval:**

1. U2 (b) is judged by the backend's own clean exit, not the whole close, for the reason above.
2. The file list: `src/shell.css` and `src/FirstRun.jsx` instead of `src/panels.css` (the form style lives there, and first-run setup has the same key form).
3. The user guide's version and date moved to 1.4.

**Packaged backend timings** (run alone, throwaway data): first reply after 10.6 s and 12.3 s; after its input closes, gone in 6.2 s and 10.5 s, against 0.07 s to 2.1 s from source - the difference is unpacking and clean-up.

---

# 9B. Implementation Review Record (16 December 2026)

Both ran through the fixed `run_reviewer.py`, the live run Section 7 asks for: exit 0 each, the tool named, separate files; Antigravity on `gemini-4-carbon-medium` in 15 minutes, no quota failure.

**Copilot: Conditional Pass**, no High. **Antigravity: Pass.** No code change was needed.

| Finding | Disposition |
|---|---|
| Copilot M1: records claim completion before the Linux result and a live run | **Resolved**: both are now in hand. The two held pull requests have their own entry, EBG-0203, so EBG-0184 covers only its own ten |
| Copilot M2, Antigravity I2: keep the WP4 drafts out of the commit | **Accepted**: staged by Section 4A's exact paths; the commit message names the WP6 outcome records |
| Copilot L1: a reviewer started by hand, or a child process outliving a timeout, could still add a verdict a later run claims; the timeout itself may return late on Windows | **Accepted as a known limit**: both tools are run only through the script, and Antigravity's own 40-minute limit ends it before the script's 45 |
| Copilot L2: a refused run quoting a quota phrase reports as quota | **Accepted**: rare, and still reported as a failure |
| Copilot L3: the Linux lock untested on Windows | **Resolved**: the Linux run |
| Copilot L4: busy close tested only with a frozen backend; first-reply time without evidence | Timings added above. A frozen backend is the harder case; a busy one that finishes in time is covered by the Rust tests |
| Copilot on EBG-0202: High only as a go-live gate, Medium on impact | **Kept High** as a go-live gate: it fills a household's disk with every use. Antigravity agreed with High |
| Copilot L5, Antigravity I1 and L1: a stray space and a missing link; EIP-ESR0063-006's section order and history date | **Fixed** |

---

# 9C. Outcome (16 December 2026)

Committed as `5c299f7` and pushed. **CI green**, both required macOS jobs included; the advisory WebKit job fails on the same five microphone tests as at `66e6ccf`. **Post-commit reviews: Copilot Pass, Antigravity Pass**; the one Low, these records still saying "awaiting approval", is fixed here. Dependabot pull requests closed: #42, #44, #46 and #50 by hand, naming the commit; #43, #47, #48, #54, #56 and #57 by Dependabot itself; #51 by Dependabot once the ignore rule landed, with the reason added. It has since opened #60 to #65 for newer versions: next batch.

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.6 | 16 December 2026 | Claude Engineering Implementer | Outcome (Section 9C): committed, CI green, both post-commit reviews Pass, pull requests closed. |
| 0.5 | 16 December 2026 | Claude Engineering Implementer | Linux result; implementation reviews Copilot Conditional Pass and Antigravity Pass, dispositioned (Section 9B); EBG-0203 registered for the held updates. |
| 0.4 | 16 December 2026 | Claude Engineering Implementer | Design approved; built; build record and three deviations (Section 9A); EBG-0202 found. |
| 0.3 | 16 December 2026 | Claude Engineering Implementer | Antigravity design review Conditional Pass addressed: verdicts counted under an operating-system lock and both outputs searched (M1); the shell plugin checked where it is really used (M2); the reasoning level as a closed choice (M3); the voice self-check change dropped (L1). #41 shipped with 0.2.2. Four newer pull requests assessed (D-6); EBG-0199 and EBG-0201 proposed (D-5); the user guide's installer names. |
| 0.2 | 8 December 2026 | Claude Engineering Implementer | Copilot design review Conditional Pass addressed: full build and Playwright for lucide-react (M1); the shell plugin moved together and checked packaged on Windows and macOS (M2); the CI voice self-check through faster-whisper (M3); one reviewer at a time, enforced by a lock, and the tool named (M4); #41 moved to the 0.2.2 release commit with a rollback (D-3). |
| 0.1 | 8 December 2026 | Claude Engineering Implementer | Drafted at ESR-0063 WP5 while WP3 and WP4 awaited their second design reviews (D22): the ten Dependabot updates in three risk groups, `av` 19 declined unless proven fixed; `run_reviewer.py` fixed to trust a recorded verdict first and to know Antigravity's quota (EBG-0196), and to stop same-second collisions (EBG-0170). |
