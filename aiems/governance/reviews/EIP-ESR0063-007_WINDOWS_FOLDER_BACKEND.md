# EIP-ESR0063-007 - Windows Backend as a Folder, No Files Left Behind

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-007 |
| Title | Engineering Implementation Package: WP7 Windows Backend Packaged as a Folder (EBG-0202) and Ollama Reached by Address (EBG-0204) |
| Version | 0.8 |
| Status | Approved and implemented (`0b022ec`, follow-up WP7b `c1a10c2`); post-commit reviews Pass; CI green; on-PC checks at the 0.2.3 install |
| Session | ESR-0063 |
| Work Package | WP7 |
| Risk class | Standard, with both reviewers for the design and the built result: it changes the installer, the release workflow and a start-up step that deletes folders. |

---

# 2. Purpose

* **EBG-0202** (High, before go-live): every ordinary close on Windows leaves 71 to 232 MB in the temporary folder. The packaged backend is a PyInstaller one-file program that unpacks about 305 MB at each start; its clean-up takes 6 to 10 s and the 3-second closing limit stops it part way.
* **EBG-0204** (new, found while measuring this): JARVIS calls Ollama at `localhost`. On the PC each connection loses about **1 second** before reaching Ollama. It accounts for nearly all of the backend's own closing time, and is also added to every chat and safety-check call.

---

# 3. Repository Context Investigated

## 3.1 Measured on the PC, 16 December 2026

Prototype built from `5c299f7` outside the repository, with throwaway data and a separate temporary folder. Ollama running.

| | One file (today) | Folder |
|---|---|---|
| First reply | 7.3 to 8.6 s; 26.4 s the first time | **0.8 to 1.3 s** |
| Unpacked to the temporary folder | 305 MB | **0** |
| Processes | 2 | 1 |
| Close, 3 s limit | forced, 231 to 232 MB left | clean (exit 0), **nothing left** |
| Time to close | stopped at 3 s | 2.1 to 2.7 s with `localhost`; **0.06 to 0.19 s** with `127.0.0.1` |
| Installer | 135 MB (v0.2.2 as released) | **93 MB** |
| Installed backend | 132 MB | 322 MB, 2,360 files |

Allowing the one-file clean-up 6 s instead of 3 still left 213 MB. WP5 recorded the backend's own exit as 0.1 to 0.2 s without noting whether Ollama was running; with it running at the default address the figure is about 2.1 s, so EBG-0202's text is corrected.

| Ollama request | `localhost` | `127.0.0.1` |
|---|---|---|
| Version request | 1.02 to 1.06 s | 0.00 to 0.02 s |
| Request to a model already loaded | 1.02 to 1.03 s | 0.00 to 0.02 s |

The likely cause is that Windows tries the IPv6 address first and Ollama listens only on IPv4 (`127.0.0.1:11434`, checked).

## 3.2 How the parts fit

* A PyInstaller folder build is `jarvis-backend.exe` with an `_internal` folder beside it. Tauri installs an `externalBin` program beside the application, and on Windows installs `resources` relative to the same folder. A trial installer built this way put all 2,359 `_internal` files and the program where the backend expects them. **So the launch code and the PIN reset command in the user guide do not change.**
* The voice self-check passes on the folder build, including under the name with the target triple, as CI runs it. The mistyped-recovery-command message and exit code are also right.
* The Tauri installer **overwrites but never clears**: files that a newer version no longer has would stay in `_internal`. Its uninstaller deletes exactly the files it installed. Its pre-install hook runs **before** its check that JARVIS is closed.
* The installer's own check looks only for the JARVIS app, **not** for `jarvis-backend.exe`, which the PIN reset command runs on its own.
* **Proxies:** Python's web requests follow the computer's proxy settings. The usual Windows "bypass for local addresses" setting covers `localhost` but not `127.0.0.1`, and without that setting even `localhost` goes to the proxy. On such a computer a conversation could leave it. The PC has no proxy set.
* The longest installed path is about 185 characters for a 20-letter Windows user name, under the 260 limit.
* Windows refuses to rename a one-file program's unpacked folder while that program runs (tested), because the program holds files in it open. It does allow it for a folder with no file open, such as one between two files while unpacking, **and, found during the build, for a folder a program is running from that holds no other file open**. So the rename alone is not enough (Section 9A).
* macOS: a bundle's `Contents/MacOS` may not hold data files or folder names with dots without breaking its signature (PyInstaller's own bundle code splits and links them). The Mac runner's whole smoke test on `5c299f7` - three starts and two clean-ups checked for leftovers - took under 6 s, so the one-file clean-up there is probably within the limit. It has not been timed on its own.

---

# 4. Scope

## 4.1 Changes

| # | Change |
|---|--------|
| F1 | **Folder build on Windows.** `scripts/build_backend_sidecar.py` uses `--onedir` for a Windows target and `--onefile` otherwise; the other options are unchanged. The folder is **named for the version** (`--contents-directory _internal-0.2.2`, from `VERSION`), so two versions never share files. It first clears its own earlier output and every `_internal*` folder in `src-tauri/binaries/`. A missing folder is a build error. |
| F2 | **Installed beside the app.** A new `src-tauri/tauri.windows.conf.json` (Tauri merges it on Windows only) maps `binaries/_internal-<version>/` to `_internal-<version>/` and names the installer hooks. `scripts/sync_product_version.py` gains this file, so a version change or a mismatch is caught as for the others. The shared and macOS configurations are unchanged. |
| F3 | **Safe upgrades**, through Tauri's hooks (`src-tauri/installer-hooks.nsh`). **Before installing:** Tauri's own "is JARVIS open" check, then wait up to 10 s for `jarvis-backend.exe` to be free; if it is still in use, stop with a plain message before changing anything. This also covers 0.2.2 with the PIN reset command open. **After installing:** delete other versions' `_internal-*` folders. **On uninstall:** the same checks, then delete every `_internal-*` folder. Only a folder holding PyInstaller's `base_library.zip` is ever deleted. An install that is interrupted before the new backend program is copied leaves the old program and its folder working. |
| F4 | **Old leftovers removed.** When the packaged Windows backend starts, a background thread clears JARVIS's own old unpacked folders (Section 4.2). |
| F5 | **Ollama by address, never through a proxy** (EBG-0204). The default becomes `http://127.0.0.1:11434` in `jarvis/interfaces/ollama_setup.py`, `sentinel/ollama_provider.py` and the two measuring scripts; `JARVIS_OLLAMA_ENDPOINT` still overrides it. One shared helper, used by every call to Ollama (chat, safety check, set-up, downloads, loading), **ignores proxy settings when the address is this computer**. On closing, the models are unloaded at the same time within 1 s overall, not 1 s each. `docs/user/DATA_MAP.md` names the new address. |
| F6 | **Proof in CI.** A new `scripts/smoke_windows_packaged.py`, in `rust-windows` and the Windows release job. **Backend:** one process; answers; closes within 3 s with exit 0; a busy one is still ended by force. **Clean-up:** with `TEMP` and `TMP` set to its own folder, it plants an old JARVIS-shaped folder, a new one, another program's and one in use: only the first may go. **Installer:** installs silently, installs again over an older version's folder, checks the installed backend, uninstalls, and checks that nothing is left. It **refuses to run where JARVIS is already installed**. `rust-windows` therefore also builds the installer, and runs `clippy --tests` on the Windows-only code. |
| F7 | **macOS timed.** `scripts/smoke_unix_sidecar.py` prints each step with its time and requires the **graceful** stop within the app's 3 s instead of 20 s; the orphan check keeps its limit. If the runner cannot meet it, that is a finding to bring back, not a limit to raise quietly. |
| F8 | **The Rust side.** Comments that describe a two-process backend on Windows are corrected, and the manual packaged-backend test stops requiring two processes. No behaviour change: the job object and the 3-second limit stay. |

## 4.2 The clean-up of old folders (F4)

It deletes folders on a household's computer, so it is deliberately narrow. It runs only in the packaged Windows backend. A folder is removed only if **all** of these hold:

1. It is directly inside this user's temporary folder and its name is `_MEI` followed only by ASCII letters and digits. Links and junctions are skipped, and none inside it is followed.
2. It holds `kokoro_onnx`, `faster_whisper` **and** `espeakng_loader`: JARVIS's voice, its hearing and their speech data together. Other PyInstaller programs use the same `_MEI` name. All three were present in every leftover examined (213 to 232 MB).
3. It was both created and last changed more than **one hour** ago, so a program still unpacking or cleaning up is not touched.
4. No running program has its program file or a loaded library inside it, as Windows reports them, compared by real long-form paths (TEMP often holds an 8.3 short name); if the list of programs cannot be read, the folder counts as in use. The list is read once per start, and only if a candidate is found. *(Added during the build, 18 December 2026: see Sections 9A and 9C.)*
5. Windows allows it to be renamed to `jarvis-old-` and its name, where nothing of that name exists.

Then it is deleted. If JARVIS closes part way, the next start finishes any folder named exactly `jarvis-old-_MEI` and letters and digits: only step 5 creates that name, so rules 2 and 3 are not asked again; rule 4 is. Any error skips that folder. The log gets a count and a size, not paths. It never delays start-up or closing.

A leftover that has already lost one of the three is left alone: some space is not worth the risk of deleting another program's files.

## 4.3 Considered and not chosen

| Option | Why not |
|---|---|
| Keep one file and wait for its clean-up | Closing would take 6 to 10 s, or a hidden helper would have to outlive the app. Start-up stays at 7 s or more. A crash or a forced stop still leaves 305 MB |
| Keep one file and only clear leftovers at the next start | Up to 305 MB always left, and the slow start stays |
| A plain `_internal` folder, renamed aside and restored if an install fails (this design's v0.1) | An install interrupted at the wrong moment leaves JARVIS unable to start. A folder per version avoids the problem instead of repairing it |
| Folder build on macOS too | The signing layout needs real work and a Mac to prove it. To be reconsidered if F7 or Mac visit 1 (C12) shows a problem |

## 4.4 Decisions for the Programme Sponsor

| # | Decision | Recommendation |
|---|---|---|
| **D-1** | How Windows is packaged | **A folder** (F1 to F3). The cost is about 190 MB more on disk once installed, less than a single leftover today. Going back to 0.2.2 by installing over the top leaves that folder behind; uninstalling first removes it |
| **D-2** | macOS | **Keep one file, now timed in CI** (F7), and check it at Mac visit 1 with Ollama running and its models loaded. A forced stop or a crash still leaves about 305 MB there |
| **D-3** | Old leftovers | **Clear them automatically** under Section 4.2's rules. Otherwise the user guide would have to ask each household to do it |
| **D-4** | The Ollama address (EBG-0204) | **Include it here**: one default value. Without it, closing takes 2 to 3 s of the 3-second limit, because each of up to three models waits a full second to be unloaded, and reaching the limit means a forced stop. The proxy rule also closes a privacy gap that exists today |
| **D-5** | Reaching the household | **Release 0.2.3 after this Work Package**, as its own step with its own approval |
| **D-6** | Testing the installer before commit | **Turn on Windows Sandbox on the PC**, a throwaway Windows built into Windows 11 Pro (one setting and a restart). The installer can then be tested in full without touching the installed JARVIS, and the same tool serves the clean-machine first run (go-live WP9). Otherwise: test on the PC's own JARVIS, after a backup |

## 4.5 Related backlog

* **EBG-0133** (packaged-app proof in CI): F6 installs the real installer and gets a real `platform.status` from the installed backend, which the entry accepts as proof. Proposed: Completed by this Work Package once CI is green.
* **EBG-0190** (host compromise): a folder is no easier to tamper with than today, when the program and its unpacked files are both writable by the same Windows account. A fixed set of installed files could later be checked, which the one-file build does not allow. WP4 decides.
* **EBG-0197** (Ollama's port reserved by Windows): a different fault, unchanged.

---

# 4A. Commit Contents (expected)

**Build and CI:** `scripts/build_backend_sidecar.py`, `scripts/sync_product_version.py`, `scripts/smoke_windows_packaged.py` (new), `scripts/smoke_unix_sidecar.py`, `scripts/measure_moderation.py`, `scripts/measure_ollama.py`, `scripts/jarvis_backend_entry.py`, `scripts/tests/test_build_backend_sidecar.py`, `scripts/tests/test_sync_product_version.py`, `.github/workflows/ci.yml`, `.github/workflows/release.yml`.

**App:** `src-tauri/tauri.windows.conf.json` (new), `src-tauri/installer-hooks.nsh` (new), `src-tauri/src/lib.rs`.

**Backend:** `jarvis/interfaces/leftover_cleanup.py` (new), `jarvis/interfaces/ollama_setup.py`, `jarvis/interfaces/moderation.py`, `jarvis/interfaces/model_warmup.py`, `sentinel/endpoints.py` (the shared helper `open_url`), `sentinel/ollama_provider.py`; tests `jarvis/tests/test_leftover_cleanup.py` (new), `jarvis/tests/test_ollama_address_and_proxy.py` (new), and one added line each in `jarvis/tests/test_child_consent.py` (two places), `test_child_disclosure.py`, `test_claude_key_rpc.py`, `test_escalation_rpc.py`, `test_moderation.py` and `test_stdio_rpc.py`: their fake network replaced `urlopen`, which requests to this computer no longer use, so they also replace the direct opener. The clean-up starts from `scripts/jarvis_backend_entry.py` (packaged-only) rather than `stdio_rpc.py`.

**Documents:** `docs/user/DATA_MAP.md` (1.3), `aiems/governance/reviews/EIP-ESR0063-007_WINDOWS_FOLDER_BACKEND.md`, `aiems/governance/sessions/ESR-0063_ENGINEERING_SESSION_REPORT.md`, `aiems/governance/status/PST-0001_PROGRAMME_STATUS.md`, `aiems/governance/registers/EBR-0001_ENGINEERING_BACKLOG_REGISTER.md`, `aiems/governance/registers/REG-0001_CONTROLLED_ARTEFACT_REGISTER.md`; and, disclosed separately, WP5's outcome record in `aiems/governance/reviews/EIP-ESR0063-005_DEPENDENCIES_AND_REVIEWER_FIXES.md`.

Every file is listed by exact path here before commit. Not included: the WP4 drafts.

---

# 5. Evidence Pack

No new dependency. The installer uses only Tauri's documented hooks. The build was tried with PyInstaller 6.22.3 and Tauri CLI 2.12.4. Rollback: revert the commit; a household uninstalls and installs 0.2.2, and its data stays.

---

# 6. Explicitly Out of Scope

- The release itself (D-5), and the Children and privacy page.
- Any change to the 3-second limit or the process-tree handling.
- Checking the installed files' integrity (WP4).
- The development PC's own setup.

---

# 7. Validation Requirements

1. **Clean-up (F4):** a test for each rule, including another voice program's `_MEI` folder, one under an hour old, a link or junction as the folder and inside it, a locked file, an interrupted run finished at the next start, and nothing done from source or on macOS. Windows-only rules run in F6, because CI's Python tests run on Linux and macOS. On the PC: a real leftover of the one-file build goes, and a running one-file program's folder does not.
2. **Build (F1, F2):** folder for Windows, one file for macOS and Linux, old output cleared, a missing folder refused, the version check catching a mismatch.
3. **On the packaged Windows app:** idle close and a close during a reply, with `_MEI` counted before and after; first reply; voice; saving and reading the Claude key; the PIN reset command, on throwaway data. *(Corrected 18 December 2026: the command has no confirmation; it acts at once.)*
4. **Installer (F3), before commit, where D-6 decides:** a fresh install; 0.2.2 upgraded with data kept; an upgrade from an older folder version; the PIN reset command open, which must stop the install with nothing changed; an install cancelled part way, after which the old version still starts; uninstall, leaving no `_internal-*`.
5. **Ollama (F5):** with a proxy set for the test and no bypass list, no request to this computer reaches the proxy, for each of the call sites; other addresses still follow it. Close time and one question's time before and after. The models are unloaded after closing, including a close while they are loading.
6. Full pytest (Windows; Linux in Docker), ruff, the Rust checks, the validator, `pip-audit` on a fresh install, and a green CI run with both macOS jobs and the new Windows steps.

---

# 8. Questions for the Engineering Reviewer

1. Is there any way Section 4.2's rules could delete another program's files, or be steered into deleting something else?
2. Is F3 safe if the installer is interrupted part way, at any step?
3. Does moving from `localhost` to `127.0.0.1` break any supported household set-up?
4. Is keeping one file on macOS sound on this evidence?
5. Does anything in the packaged backend rely on being unpacked to a temporary folder?

---

# 9. Review Record

**Design review v0.1 (16 December 2026): Copilot Conditional Pass** (two High, five Medium, four Low); **Antigravity Conditional Pass** (three Medium, three Low). Neither could check the prototype's measurements. Both found nothing in the packaged backend that relies on a temporary folder.

| Finding | Disposition |
|---|---|
| Copilot H1, Antigravity M1: several of the eight folder names come from one speech library, so another voice program could match; an interrupted clean-up would never finish | **Adopted**: three named folders that together mean JARVIS; unfinished folders are trusted by their exact name; creation and change times; packaged Windows only; links inside not followed |
| Antigravity M1 (part): check that the temporary folder itself is not a link | **Not adopted**: people move their temporary folder to another drive that way, and a program able to change it could already delete the same files |
| Copilot H2, Antigravity M2: v0.1's installer step could leave JARVIS unable to start, contradicted Section 3.2 on order, missed an open recovery command, and left files after uninstall | **Adopted**, through Copilot's folder per version (F1 to F3) |
| Copilot M3, Antigravity L3: proxies | **Adopted and treated as a privacy matter**: proxies ignored for this computer's own address (F5). An Ollama set to listen only on IPv6 needs `JARVIS_OLLAMA_ENDPOINT` |
| Copilot M4, Antigravity M3 (b): `DATA_MAP.md` names the old address | **Adopted** (F5). The published page does not name the address |
| Copilot M5 and M6, Antigravity M3 (c, d): the installer and the clean-up are not proven in CI | **Adopted** (F6) |
| Copilot M7: models unloaded one after another | **Adopted** (F5) |
| Antigravity M3 (a): a manual Rust test requires two processes | **Adopted** (F8) |
| Copilot L8, Antigravity L2: the macOS evidence is thin; limit only the graceful stop | **Adopted** (F7, D-2) |
| Copilot L9 to L11, Antigravity L1: path lengths, rollback wording, tool versions, exact resource map | **Adopted** (Sections 3.2, 4.1, 4.4 and 5) |

**Design approval (18 December 2026):** the Programme Sponsor approved the design with D-1 to D-6 as recommended.

---

# 9A. Found During the Build

| # | Finding | Change |
|---|---|---|
| B1 | The CI clean-up test ran a copied `PING.EXE` from a planted old folder: Windows **allowed** the folder to be renamed, and the deletion then removed everything but the running program. The design had relied on the rename failing (rule 4 of v0.3). The old one-file JARVIS was protected only because it keeps files open in its folder | **Narrowed:** a new rule 4 asks Windows for every running program's file and loaded libraries and leaves any folder one of them is inside; an unreadable list counts as in use. Asked again before finishing a half-done removal. The scan takes about 3 s, on the background thread, only when a candidate exists. Proven by the F6 test with a program running from the folder |

---

# 9B. Results on the PC (18 December 2026)

| Check | Result |
|---|---|
| Build | Folder build in 87 s; voice self-check passes; installer 89 MB (0.2.2: 135 MB) |
| F6 backend part | One process; first answer 0.8 s; exit 0 in 1.06 s; nothing in its temporary folder |
| F6 clean-up part | All eight checks pass, including a program running from a planted folder (after B1) and a junction |
| F6 installer part | Correctly **refused** on the PC, where JARVIS is installed; passes on GitHub's machine (Section 9D) |
| PIN reset command and Claude key status (built backend, throwaway data) | The reset removes the PIN, says so and exits 0; the packaged backend reads Windows' credential store. Both leave nothing in the temporary folder |
| Live Rust test, busy backend | 1 process in the job; ended at the 3 s limit by force, as designed |
| Real Ollama, models loaded (isolated data) | **0.2.2 installed:** first answer 10.4 s, close 8.95 s (the app would force it at 3 s). **WP7:** 1.3 s and **1.01 s**, exit 0; both models unloaded within 2 s |
| Real Ollama, close during loading | Exit 0 in 0.05 s; nothing left loaded 30 s later |
| Before this test the checker was loaded in Ollama **with no expiry**, though JARVIS was closed | Consistent with EBG-0204: 0.2.2's unload requests timed out at `localhost` |
| Rust | clippy `--tests` clean on Windows; 19 tests pass |
| Python | 1,773 passed, 6 skipped (Windows), before B1; the B1 tests pass |
| Linux (`python:3.12-slim` in Docker, with B1) | ruff clean; version check passes; **1,775 passed, 7 skipped**; validator 0 errors; `pip-audit` no known vulnerabilities |

---

# 9C. Implementation Review Record

**18 December 2026: Copilot Conditional Pass** (three Medium, four Low); **Antigravity Conditional Pass** (one High, one Medium, three Low, one Info). Both confirmed the v0.1 design findings were dealt with as Section 9 says; Antigravity checked the hook order against the generated installer.

| Finding | Disposition |
|---|---|
| Antigravity H1, Copilot M1: the running-program check compared paths as typed; Windows often gives TEMP an 8.3 short name (`RUNNER~1` on GitHub's runner) while it lists programs by long names, so the check would miss a running program and fail CI | **Adopted:** both sides compared as real long-form paths, the backend's own folder too; tests through a junction, one with a real program running; the F6 test now gives the backend its temporary folder by its short name |
| Copilot M1 (part): a program this user may not inspect is skipped, not counted as in use | **Not adopted:** some such programs always exist, so counting them would stop every clean-up for good; rule 5's rename is still refused while a program holds a file in the folder open, as the old one-file JARVIS does. Stated in the code |
| Copilot M2, Antigravity M1: the uninstall check waited only for the first file to go | **Adopted:** waits for the registry entry and the install folder |
| Copilot M3: when upgrading, Tauri's installer may first run the old version's uninstaller; 0.2.2's has no wait, so with 0.2.2's PIN reset command open, 0.2.2's app could be removed before the new installer refuses | **Partly adopted:** the message no longer says "Nothing has been changed". The household's data is never touched, and closing the command and running the installer again completes the upgrade. From 0.2.3 the old uninstaller has the same wait and refuses first. To be run in Windows Sandbox, not silent, upgrading 0.2.2 |
| Antigravity L1: the message showed `${PRODUCTNAME}` literally, as the hooks are included before Tauri defines it | **Adopted:** plain "JARVIS" |
| Copilot Low: one process scan per candidate, about 3 s each | **Adopted:** once per start, only if a candidate exists |
| Copilot Low: sizing could enter a junction | **Adopted:** never enters a link or junction; tested |
| Copilot Low: `0.0.0.0` and `127.1` not treated as this computer | **Adopted;** tested |
| Antigravity L2: the measuring scripts still followed a proxy | **Adopted:** they use `open_url` |
| Copilot Low, Antigravity L3: stale records; `DATA_MAP` names 0.2.3 | **Adopted:** records brought up to date; `DATA_MAP` 1.3 is written for 0.2.3, the release after this Work Package (D-5) |
| Antigravity Info: the manual Rust live test does not isolate TEMP | **Not adopted:** the folder build unpacks nothing there |

---

# 9D. Installer Tests on a Clean Machine (18 December 2026)

**Change to D-6.** Windows Sandbox was turned on but does not start on the PC: Windows' own first-run preparation of it freezes (error 0x80370108). The Programme Sponsor approved instead a temporary branch, `wp7-installer-test`, pushed to GitHub, **committed outside the approval gate as a one-off exception and never merged**. It holds WP7's code at `ea3328b`, a test script and a test workflow, and no governance record. It is deleted after this Work Package is committed.

Run 50314940213, `windows-latest` and `macos-latest`: **every check passed.**

| Check | Result |
|---|---|
| F6, all three parts | Pass, with the temporary folder given by its 8.3 short name, the case both reviewers raised |
| Published 0.2.2 upgraded to a 0.2.3 test build | Profile kept; a real 0.2.2 leftover removed at the first start; nothing new left behind |
| Upgrade stopped part way, with 0, 301, 1,340 and 2,024 new files copied | Each time the backend still answered, and installing again completed |
| Install and uninstall while 0.2.3's backend runs | Both refused after 10 s with nothing changed; uninstalling afterwards leaves nothing |
| Copilot M3: 0.2.2's command left open, following the installer page's own steps | As predicted: 0.2.2's app is removed, then the new installer refuses. Closing the command and installing again works, with the profile kept |
| Live Rust test; clippy `--tests` | One process, ended at 3.05 s; clean |
| macOS (F7) | Graceful close in **0.33 s** against the 3 s limit, nothing left. No Ollama on that machine, so Mac visit 1 still checks it with models loaded |
| Linux in Docker, with the Section 9C changes | 1,782 passed, 8 skipped; ruff, validator and `pip-audit` clean |

**Not covered, and where it will be:**

* The moment the program files themselves are overwritten: the four stops above all came before it. A stop inside it could leave a damaged program, as with any version so far; installing again repairs it.
* How the "still running" message looks on screen, and the whole app closing while idle and during a reply, with voice and saving the Claude key: on the PC when 0.2.3 is installed (D-5).

---

# 9E. Commit, CI and Post-Commit Reviews (19 December 2026); Follow-up WP7b

WP7 was approved on 18 December 2026 and committed as `0b022ec`.

**CI run 50464725172: failed, on one test.** `python-macos`: 1,782 passed, 1 failed. The clean-up's scan of running programs asks for their loaded libraries, which `psutil` cannot list on macOS, and its test called the scan on every system. **The app is not affected:** the clean-up runs only in the packaged Windows backend. Missed because the macOS part of Section 9D did not run the Python tests. Every other required job passed, including `rust-windows`, which for the first time built the installer from a commit on `main`, then installed, checked and uninstalled it. The advisory `playwright-webkit` failed on its five known microphone tests only; two others passed on retry.

**Post-commit reviews of `0b022ec`: Copilot Pass** (six Low, two Info), **Antigravity Pass** (two Low, one Info). Both checked the Section 9C fixes, found the tested branch's product code identical to the commit, and the commit to hold exactly Section 4A's files. Neither saw the macOS failure.

| Finding | Disposition in WP7b |
|---|---|
| CI: the scan raises an error on macOS | **Fixed:** where libraries cannot be listed, every folder counts as in use. The scan's own test is skipped on macOS; a new test covers such a system everywhere |
| Antigravity L1: if Windows refuses to describe every program, the list was empty and the folder counted as free | **Fixed:** an empty list counts as unreadable, so the folder stays; tested |
| Copilot L1: some systems' `inet_aton` ignores text after a space character, so such an address could pass as this computer | **Fixed:** shorthand must be digits and dots only; tested |
| Copilot L2: a virus scan of the new file can cause a false "still running" refusal | **Adopted:** the message adds that, if nothing is open, waiting a minute and trying again is enough |
| Copilot L6: the smoke script's tidy-up could hide the first error | **Fixed** |
| Antigravity Info: the manual Rust live test used the real temporary folder | **Adopted:** it now gets its own |
| Copilot L3, Antigravity L2: Section 9D's gaps are incomplete | **Added below** |
| Copilot L4: the counts of copied files are in the run's log, not in the repository | **Noted:** the script stops at 0, 300, 1,200 and 2,000 files or just after; the counts are from run 50314940213's log |
| Copilot L5: PST-0001 3.59 says "approved" for a design approval | **Corrected** |
| Copilot Info: `*.localhost` may be looked up by DNS on Windows; a short gap between the running-program check and the rename | **No change:** the first only skips a proxy for a hand-set address; the rename is the real guard |

**Further gaps in Section 9D:**

* Every installer run was silent (`/S`). The interactive pages were followed by script, not clicked.
* The upgrades were interrupted by ending the installer, not by its Cancel button or a power cut.
* An upgrade from one real folder version to the next has not been done; old-folder removal was proven with a planted folder. The first real one is the release after 0.2.3.
* **Section 4.1 F3 holds for a silent upgrade only.** In an ordinary click-through upgrade Tauri's page may remove the old version first; stopping after that leaves JARVIS uninstalled, with the household's data untouched, until the installer is run again.

**WP7b implementation review (Antigravity, 19 December 2026): Pass** (one Low, four Info). Two stale lines corrected: the comment in the installer hooks and PST-0001's "Next Work Package Candidate". **Not adopted (Low):** in a tightly restricted Windows session, where a program may inspect only itself, the scan sees only itself and its own test fails. JARVIS does not run that way, the case is the one already stated in Section 9C, and the rename still protects a folder with open files. **Checks:** Linux in Docker 1,786 passed, 8 skipped; ruff, `clippy --tests` and validator clean. The macOS fix is proven by a simulated system without the call; CI on macOS confirms it after the push.

**WP7b commit contents:** `jarvis/interfaces/leftover_cleanup.py`, `jarvis/tests/test_leftover_cleanup.py`, `sentinel/endpoints.py`, `jarvis/tests/test_ollama_address_and_proxy.py`, `scripts/smoke_windows_packaged.py`, `src-tauri/installer-hooks.nsh`, `src-tauri/src/lib.rs`, and the records: this file, ESR-0063, PST-0001, EBR-0001 and REG-0001.

**WP7b outcome:** approved 19 December 2026 (14:04 UTC), committed as `c1a10c2`. **CI run 50502730250: every required job passed**, `python-macos` and `rust-windows` included, which also confirms EBG-0133's completion. Advisory `playwright-webkit`: the five known microphone tests, and the animation scheduler's throwing-subscriber test, which allows only 100 ms for a first frame and needed a retry on the run before; its code has not changed since ESR-0035. **Copilot post-commit review: Pass** (one Low: EBG-0133 waited for a green CI, now met; two Infos: PST-0001's "for approval", updated; the restricted session, above). Nothing found that should stop release 0.2.3.

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.8 | 19 December 2026 | Claude Engineering Implementer | WP7b committed (`c1a10c2`), CI green on macOS too, Copilot post-commit review Pass. |
| 0.7 | 19 December 2026 | Claude Engineering Implementer | WP7 committed (`0b022ec`); CI and post-commit reviews recorded; follow-up WP7b described (Section 9E). |
| 0.6 | 18 December 2026 | Claude Engineering Implementer | Installer tests on a clean GitHub machine in place of Windows Sandbox, all passed (Section 9D); the PIN reset command's missing confirmation corrected in Section 7. |
| 0.5 | 18 December 2026 | Claude Engineering Implementer | Implementation reviews recorded and addressed (Section 9C): paths compared in real long form, one process scan per start, uninstall check, installer message. |
| 0.4 | 18 December 2026 | Claude Engineering Implementer | Build finding B1 (Section 9A): a folder a program runs from can be renamed, so a running-program check is added to Section 4.2. |
| 0.3 | 18 December 2026 | Claude Engineering Implementer | Programme Sponsor's design approval recorded (D-1 to D-6 as recommended); stale review question corrected. |
| 0.2 | 16 December 2026 | Claude Engineering Implementer | Both design reviews addressed: a folder per version, a narrower clean-up rule, no proxy for this computer's address, the installer tested in CI; D-6 added. |
| 0.1 | 16 December 2026 | Claude Engineering Implementer | First draft, with measurements from a prototype. |
