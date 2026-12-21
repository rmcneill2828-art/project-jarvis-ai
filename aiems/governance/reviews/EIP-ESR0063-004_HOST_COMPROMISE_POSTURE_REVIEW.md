# EIP-ESR0063-004 - JARVIS Host-Compromise Posture Review

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | EIP-ESR0063-004 |
| Title | Engineering Implementation Package: WP4 JARVIS Host-Compromise Posture Review (EBG-0190) |
| Version | 0.10 |
| Status | Decided (20 December 2026); committed `6b49e4b`; post-commit reviews Conditional Pass from both, addressed in WP4b |
| Session | ESR-0063 |
| Work Package | WP4 |
| Risk class | Review (documentation only; no code). Both reviewers, because it sets the security work before go-live |

---

# 2. Purpose

EBG-0190 (High). JARVIS runs on family computers that children may use. This Work Package asks what someone, or some program, on that computer can do to JARVIS, and decides for each finding: fix before go-live, fix after, or accept. It comes before JARVIS is given any power to act (EBG-0192, EBG-0194). It also settles the recovery code for the command-line PIN reset (EIP-ESR0063-002 D-2).

The deliverable is the report [[WR-ESR0063-001_HOST_COMPROMISE_POSTURE_REVIEW|WR-ESR0063-001]], with a proposal for every finding.

---

# 3. Repository Context Investigated

Checked by the Engineering Implementer at `666b736` (release 0.2.3), 20 December 2026:

| Subject | Where |
|---|---|
| Environment overrides | `jarvis/interfaces/stdio_rpc.py` (`_clean_env`, `_checked_env_url` and their callers), `jarvis/repository.py`, `jarvis/interfaces/ollama_setup.py`, `jarvis/interfaces/claude_key.py`, `jarvis/tools/reset_admin_pin.py` |
| The safety checker | `jarvis/interfaces/moderation.py` (`DEFAULT_CLASSIFIER_MODEL`), `model_warmup.py`, `jarvis/config/ollama_models.py` (no digest) |
| Repository scripts run by the backend | `jarvis/gia/engineering_observability.py` (`_script_interpreter`, `repository_validation`) |
| Role checks | `stdio_rpc.py` (`_require_role`), `src/roles.js`, `src-tauri/src/lib.rs` (`invoke_agent`) |
| The idle lock | `src/App.jsx`, `stdio_rpc.py` |
| Installation | `src-tauri/tauri.conf.json`, `tauri.windows.conf.json`, `tauri.macos.conf.json` |
| Ollama's own answers | `/api/tags` and `/api/show` on 127.0.0.1, read only |

---

# 4. Scope

1. **Assets:** the Child-safety controls and the checker's files; household data, with its backups, exports and logs, including copies synchronised to a cloud folder; credentials; the home's devices through Home Assistant; the installed app and its backend; downloaded voice models; the engineering tools on the same computer.
2. **Actors:** A1 the child, with use of a computer account, including talking to Ollama directly; A2 malware in the signed-in session; A3 another device on the home network; A4 a visitor; A5 someone at an unlocked session; A6 the Programme Sponsor's remote tooling.
3. **Method:** for each pair, what is reachable, what it yields, what JARVIS already does, and the gap. Claims about JARVIS are checked against the code. Claims about a computer are checked on it, read only.
4. **Private details stay private:** this repository is public. The report describes the weaknesses of JARVIS and of a typical household set-up. Addresses, account names and the state of the Programme Sponsor's own computer are in a private note outside the repository (decision D-6).

# 4A. Commit Contents

- `aiems/governance/reviews/EIP-ESR0063-004_HOST_COMPROMISE_POSTURE_REVIEW.md` (new)
- `aiems/governance/reviews/WR-ESR0063-001_HOST_COMPROMISE_POSTURE_REVIEW.md` (new)
- `docs/user/PARENTS_GUIDE.md` (1.6: the separate Claude key, D-3; two clarifications)
- `aiems/governance/reviews/EIP-ESR0063-008_RELEASE_0_2_3.md` (the page and the first on-PC checks)
- `aiems/governance/reviews/EIP-ESR0063-009_GUIDE_CORRECTIONS.md` (WP9's outcome)
- `aiems/governance/registers/EBR-0001_ENGINEERING_BACKLOG_REGISTER.md` (EBG-0190; EBG-0212 and EBG-0213 from the on-PC checks; the builds the Programme Sponsor approves)
- `aiems/governance/registers/REG-0001_CONTROLLED_ARTEFACT_REGISTER.md`
- `aiems/governance/sessions/ESR-0063_ENGINEERING_SESSION_REPORT.md`
- `aiems/governance/status/PST-0001_PROGRAMME_STATUS.md`

---

# 5. Evidence Pack

In the report, finding by finding, with file references. No code is changed, so there are no tests.

---

# 6. Explicitly Out of Scope

- Any code change: each build is its own Work Package.
- Security monitoring and self-lockdown (EBG-0191, EBG-0192), except where a finding changes their design.
- Changing permissions or settings on any computer: those are recommended to the Programme Sponsor.

---

# 7. Validation Requirements

`validate_repository.py` with 0 errors; every claim about the code given a reference; both reviewers; no secret, test sentence, attack pattern, address or account name in the text.

---

# 8. Questions for the Engineering Reviewer

1. Does each corrected finding in the report now match the code?
2. Is the managed-account design (report Section 5) sound, and are its limits stated honestly?
3. Is the order of the builds right, and is anything there not worth doing before go-live?
4. Does anything in the public text help an attacker more than it helps a household?

---

# 9. Review Record

**Copilot, design review of v0.1 (8 December 2026): Conditional Pass.** Every addition taken in v0.2: environment overrides, file permissions, the update path, the macOS host, actors A5 and A6.

**Antigravity, design review of v0.4 (11 December 2026): Conditional Pass**, two High, four Medium, three Low. Each claim was checked against the code before it was taken:

| Finding | Disposition |
|---|---|
| H1(a): a Claude key saved in the child's computer account can be read by her | **Accepted.** Report P18, decision D-3 |
| H1(b): the PIN reset works on whichever account runs it, so a separate account does not put it out of her reach | **Accepted.** The report's earlier reason for refusing a recovery code was wrong. Report P4 and Section 5 |
| H1(c): Ollama on Windows is installed and run per account | **Accepted.** Report P19 |
| H1(d): a code checked only by the app can be made by anyone who reads the source | **Accepted.** Report Section 5 gives the direction that replaces it |
| H2(a): `JARVIS_OLLAMA_MODEL` does not redirect the checker | **Accepted**, P10 corrected |
| H2(b): more overrides, one of which runs Python from a chosen folder | **Accepted**, P10. Rated below the reviewer's High: whoever can set that variable can already run programs in the same account |
| H2(c): four gaps in the checker's integrity | **Accepted**, B1, with the limits stated in the report |
| M1: the approval token is in the same account | **Accepted**, P7 and P9 corrected |
| M2: agent, GIA and knowledge calls have no role check | **Accepted**, P20. No Child or Guest screen uses them, but the app asks for two of them at start for everyone |
| M3: per-account installation; the one-file backend unpacking to the temporary folder | **First part accepted**, P12 and B3. **Second part fixed on Windows** by ESR-0063 WP7; macOS still unpacks (P13) |
| M4: cloud folders, exception text in the log, commit contents | **Accepted**, P11 and P21, Section 4A |
| L1 to L3 | **Accepted**, P5, P13 and household advice |

**Re-review of v0.5 and the report's v0.2 (20 December 2026): Copilot Conditional Pass** (three High, four Medium), **Antigravity Conditional Pass** (three High, four Medium). Nearly all agreed with each other. The main claims were checked against the code, the guides and Windows' own permissions:

| Finding (both reviewers unless marked) | Disposition |
|---|---|
| The shared Windows settings folder lets any account create files; the account name can be faked; the role must be held to Child everywhere | **Accepted.** Report Section 5, points 1 to 3 |
| A child's own account on Windows has no workable Ollama as described | **Accepted.** Section 5, point 5: not proven possible. B3 becomes a design of its own |
| Ignoring all outside settings breaks the release checks and real features | **Accepted.** B2 reduced to the two that matter for safety, and one made visible |
| Antigravity: the computer's own home-folder setting gives an empty household too | **Accepted as a fact** (checked), P10c. **The proposed fix is not taken:** the same person can delete the data or use the local AI directly |
| The knowledge graph and agent list are asked for at start for every role | **Accepted** (checked), P20; the app's part added to B5 |
| B1 could lock households out, and Settings has no way to repair the checker | **Accepted.** Three outcomes, a repair action, and points to prove |
| Antigravity: check the model file before the first moderated turn | **Not taken.** The file check is left out of B1; the report gives the reason |
| Antigravity: the published guides advise a child's own account without its catch | **Accepted** (checked). B0, drafted as WP9 |
| Household details in the public text; steps that help a bypass | **Accepted.** Removed here. The session report's earlier entry is already public; it is shortened in this commit |
| P10 in one row; B5 and B6 sized too small; macOS still unpacks; a reference to a build that does not exist | **Fixed** |

**Copilot re-check of v0.6 and the report's v0.3 (20 December 2026): Pass.** The smaller B1 and B2 were challenged and found defensible. Low notes only; the commit boundary (Section 4A) is confirmed at commit time. Antigravity has not seen v0.6. The report's D-2 and B0 changed after this re-check (report v0.4), and D-3 by the Programme Sponsor's decision (v0.5).

**Copilot, pre-commit review (20 December 2026): Conditional Pass** (one Medium), together with the post-commit review of WP9 (**Pass**, Lows only).

| Finding | Disposition |
|---|---|
| M1: the parents' guide says no Claude key in the child's account, while D-3 allows a separate one | **Fixed** in the guide (1.6) |
| WP9: how to find the PIN prompt from the Child profile; the separate account protects only under conditions | **Fixed** in the guide |
| The limit is Anthropic's, not JARVIS's; a PIN reset withdraws consent; B0 is done | **Fixed** in the report |
| REG-0001 gives EIP-ESR0063-009 0.5 as committed at `f848c15`, which holds 0.4 | **Fixed** |
| The report's limits could be put more generally | **Kept:** no steps are given, and households need the limits to decide |

Antigravity has not seen the report since v0.2; it reviews the commit.

**Post-commit reviews of `6b49e4b` (21 December 2026): Copilot Conditional Pass** (one Medium, Lows) **and Antigravity Conditional Pass** (one Medium, three Lows). Both confirmed the findings against the code, the cause of EBG-0213, the honesty of D-2 and D-3, and that no household detail is exposed. Addressed in WP4b:

| Finding | Disposition |
|---|---|
| Copilot M: no reviewer saw the final D-2 and D-3 before the decision | **Stated** in the report's Section 8; both have now reviewed them |
| Antigravity M1: the guide's steps leave the Administrator signed in after the Child; spending limits belong to a workspace, not a key; the signs to look for were unclear | **Fixed** (guide 1.7): the key before the final switch to the Child profile; a separate workspace with its own limit (confirmed in Anthropic's documentation, 21 December 2026); all three signs named |
| Copilot: say how to make the key and what a standard account is; on Windows the child can stop or replace the local AI | **Fixed** (guide 1.7) |
| Antigravity L1: `gia.status` has no role check either; B2 must keep the unload and the release smoke test right | **Added** to EBG-0207 and EBG-0206 |
| Antigravity L2: the 30 days cover the notice; the last reset stays on the prompt for 12 months | Noted; the decided report is not changed |
| Copilot and Antigravity: stale statuses (this EIP, REG-0001, PST-0001's Current Phase) | **Fixed** |
| Copilot: figures that hint at the PC's hardware | **Generalised** |
| Copilot: EBG-0205 and EBG-0206 High while sized Medium and Small | **Kept:** priority is how much they matter before go-live, size is the work |

---

# 10. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.10 | 21 December 2026 | Claude Engineering Implementer | Post-commit reviews recorded and addressed (WP4b). |
| 0.9 | 20 December 2026 | Claude Engineering Implementer | The Programme Sponsor's decisions recorded (D-1 to D-6 as recommended, D-3 changed to a separate key); the builds registered as EBG-0205 to EBG-0211. |
| 0.8 | 20 December 2026 | Claude Engineering Implementer | The report's D-2 changed; noted. |
| 0.7 | 20 December 2026 | Claude Engineering Implementer | Copilot re-check Pass recorded. |
| 0.6 | 20 December 2026 | Claude Engineering Implementer | Both re-reviews addressed; dispositions in Section 9. |
| 0.5 | 20 December 2026 | Claude Engineering Implementer | Reworked to the template after Antigravity's design review. Findings moved to the report; household details moved out of the public text. Versions 0.1 to 0.4 were working drafts of 8 December 2026 and were never committed. |
