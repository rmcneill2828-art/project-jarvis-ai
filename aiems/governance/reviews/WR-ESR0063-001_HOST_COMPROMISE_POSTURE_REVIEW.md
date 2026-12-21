# WR-ESR0063-001 - JARVIS Host-Compromise Posture Review

---

# 1. Document Control

| Field | Value |
|-------|-------|
| Artefact ID | WR-ESR0063-001 |
| Title | JARVIS Host-Compromise Posture Review (EBG-0190) |
| Version | 0.6 |
| Status | Decided by the Programme Sponsor, 20 December 2026 (Section 8); committed `6b49e4b`; post-commit reviews Conditional Pass from both, addressed |
| Session | ESR-0063, WP4 |
| Plan | EIP-ESR0063-004 |
| Code checked at | `666b736` (release 0.2.3) |

---

# 2. Summary

**JARVIS's controls live inside a computer account, and whoever uses that account can get round them.** The PIN, the Child role and the safety checker guide and protect a person who uses JARVIS as intended. They do not hold against someone determined who is signed in to the same account. Such a person can also talk to the local AI directly, outside JARVIS, with no checks. JARVIS cannot prevent that, and the parents' guide should say so.

So this review does not recommend building ever stronger locks inside JARVIS. It recommends:

1. **Correcting the guides now** (B0). They recommend a separate computer account for a child, which does protect the parent's JARVIS. They do not say that JARVIS in that account is a new household with no PIN, so the parent must set it up there **before** the child opens it.
2. **Closing the ways in from outside the account** before go-live: the home network and websites (B1), and the plain gaps (B2, B5, B6).
3. **Designing a child's own account as a project of its own** (B3). Two reviews showed it is larger than it first looked, above all on Windows.

---

# 3. Scope and Method

In the plan, EIP-ESR0063-004. Actors: A1 a child or other household member using a computer account, A2 malware in the session, A3 another device on the network, A4 a visitor, A5 someone at an unlocked session, A6 remote tooling.

This repository is public, so findings describe how something happens, not the steps. A separate private note holds the state of the Programme Sponsor's own computer.

---

# 4. Findings

| # | Finding | Severity | Proposal |
|---|---------|----------|----------|
| P1 | **Ollama can be opened to the home network.** It has no sign-in, so any device there could then replace the safety checker. JARVIS does not notice | High | B1, B6 |
| P14 | **Ollama can be opened to websites** by one of its settings, with the same result. Its defaults refuse websites | High | B1, B6 |
| P2 | **One JARVIS household per computer account.** In an account of her own, a child starts with a new household, no PIN, and may become its Administrator. **The published guides do not say so** | High | B0 now; B3 |
| P4 | **The PIN can be removed from the command line** by whoever uses the account (shown to everyone for 30 days since EBG-0195). In her own account the child could do this to her own household unseen | High in a child's own account; Medium otherwise | B3; D-1 |
| P16 | **Everyday use of an administrator account:** anything running there can take over the computer | High | H1 |
| P22 | **Models may be kept on a drive that every account can change,** so a separate account would still be able to replace the checker. JARVIS also looks in the wrong place for them when the folder was chosen in Ollama's own settings, so its free-space figure can be for the wrong drive | High once a second account exists | B6, H2 |
| P10a | **Settings outside JARVIS can move the safety checker's address** | High | B2 |
| P10b | **Settings outside JARVIS can make the engineering status run a script from a chosen folder.** Whoever can do this can already run programs in the same account | Medium | B2 |
| P10c | **Settings outside JARVIS can start it with an empty data folder,** which has no PIN. The computer's own home-folder setting does the same, as does deleting the data. It reveals nothing of the parent's household; it gives unchecked use of the local AI, which that person has anyway | Medium | B2 (made visible); otherwise accept |
| P10d | **Others change** the chat model, voice models, log and backup folders, and Claude's monthly limit | Low | Accept |
| P19 | **Ollama on Windows belongs to one account.** In a child's own account she either runs her own copy, and can stop or replace it at will, or both accounts share one unprotected address | Medium; High in a child's own account | B3 |
| P3 | **The Home Assistant token is kept in an environment variable**, readable by every program in the account, and usually carries all its owner's rights, cameras included | High (privacy), only where it is set up | B4 |
| P18 | **A Claude key saved in a child's own account can be read there** and used outside JARVIS | Medium | D-3: accepted, with a separate key |
| P15 | **The Claude key can also come from an environment variable,** which programs in the account can read. Settings keeps it in the operating system's store, which the same programs can also ask | Low | Keep as a fallback; the guide recommends Settings |
| P12 | **JARVIS installs into the user's own folder, unsigned,** so anything running as that user can replace it. There is no updater | Medium; High in a child's own account | B3; signing stays with EBG-0146 |
| P20 | **Agent, engineering-status and knowledge calls check no role in the backend.** A Child and a Guest have no screen for them, but the app itself asks for the knowledge graph and the agent list at start for everyone | Low today; Medium before agents can do more | B5 |
| P5 | **An Administrator stays signed in for 15 idle minutes,** and hiding JARVIS or locking the computer does not end the session | Medium | B5 |
| P11 | **Files are written with the folder's default permissions.** On macOS other accounts can often read new files. The logs hold kinds and times, not conversations, but an unexpected error writes its text to the backend's log | Medium (macOS); Low (Windows) | B5 |
| P21 | **Backups and exports are not encrypted,** so one saved in a cloud folder leaves the computer readable | Medium | B6 |
| P13 | **On a Mac** the app is signed afresh at each build, so the Keychain cannot tie a key firmly to JARVIS until it is properly signed. Its backend still unpacks into the account's temporary folder at each start | Medium | Mac visit 1; EBG-0146 |
| P7 | **Engineering tools on a family computer,** including the approval service with **both** its tokens in one account (the exception accepted at ESR-0051). Nothing here reaches other households | Medium | H3; D-5 |
| P6 | **The guides say to delete the whole data folder to remove JARVIS.** Another program can use the same folder name | Low | B0 |
| P17 | **Other programs left listening or with access,** such as remote-desktop tools and file sharing | Household matter | H4 |
| P8 | **JARVIS does not encrypt its data on the disk** (accepted at ESR-0061) | Low | Accept; B6 recommends disk encryption |
| P9 | **Sound already:** the backend opens no network port; the app's own permissions are only its core and file dialogs; its page rules are strict; keys entered in Settings go through one module; voice model downloads are checked by checksum; erased data is really removed; with a PIN set, an Adult or Administrator is signed out when JARVIS restarts; on Windows the backend no longer unpacks into the temporary folder (ESR-0063 WP7) | - | Keep |

---

# 5. A Child's Own Account (B3): what the design must solve

**Decided (8 December 2026):** one household per computer account, the child's set up by the parent with a setup code. **The setup code does not work as imagined:** JARVIS is open source, so anyone can read how a code is checked, and everything JARVIS writes in the child's account belongs to her. The household rule stands; the means must change.

**Direction:** a settings file that only an administrator of the computer can write, holding nothing secret, that makes JARVIS a Child-only JARVIS in a named account. A design has to answer, on both systems:

1. **Where the file lives and who owns it.** On Windows the usual shared folder lets any account create files in it, so a child could make the file first. JARVIS must check the owner and permissions itself, refuse links, and treat a doubtful file as "Child only".
2. **Which account this is,** asked of the operating system, never read from a setting the user can change.
3. **Child only, in everything:** the role is held to Child whatever the profile database says, and the PIN-reset and add-an-Administrator commands refuse to run.
4. **The installed app,** in a folder she cannot change. Every update then needs an administrator's password, and an earlier installation must be tidied up.
5. **The local AI.** On Windows, Ollama would have to run as a service of the computer, not of her account; otherwise she can stop it and start something else in its place. This is the hardest part and is **not proven possible**.
6. **Updating, removing and repairing** the file, and what the child sees when it is wrong.

**What it would still not stop:** other programs, or the local AI used directly. Parental controls in Windows and macOS, which can limit which programs run, are part of the answer and should be compared first.

---

# 6. Recommended Builds

Each is its own Work Package with its own design.

| # | Build | Size | When |
|---|-------|------|------|
| B0 | **Guide corrections** (done: ESR-0063 WP9, `f848c15`, and the separate Claude key with this report): the parent sets JARVIS up in a child's own account first, and what that does not stop; delete JARVIS's own folders, not the whole data folder | Small | Done |
| B1 | **Notice a changed safety checker.** The code holds the known digests of `llama-guard3:1b`. JARVIS compares the one Ollama reports before the checker is loaded and before each moderated turn. **Match:** carry on. **Different:** no Child or Guest conversation, an Administrator is told, and Settings offers to download the checker again. **Cannot tell:** treated like a missing checker today. Adults are not affected. This catches replacement over the network or from a website, which changes the digest. It does not catch someone editing the model file itself or running a false Ollama; they already control the account | Medium | Before go-live |
| B2 | **Two outside settings closed, one made visible,** in the installed app only. The safety checker always uses `http://127.0.0.1:11434`. The engineering status is available only from source. If JARVIS is not using its usual data folder, the screen says so. Everything else stays, because the release checks and real features use it | Small | Before go-live |
| B5 | **Small locks.** Role checks on the agent, engineering-status and knowledge calls, with the app asking for them only after an allowed person signs in; an Administrator locked after 5 idle minutes, or 1 minute after JARVIS is hidden; private file permissions on macOS; error text kept out of the log. Locking together with the computer needs separate work on each system, so it is left for later | Medium | Before go-live |
| B6 | **Setup checks.** A warning if Ollama answers on the network or to websites; Ollama's real model folder used for free space, with a warning if other accounts can change it; the guides advise on backups in cloud folders and disk encryption | Medium | Before go-live |
| B3 | **A child's own account** (Section 5) | Large | Design after go-live (D-2) |
| B4 | **The Home Assistant token in the operating system's store,** entered in Settings | Small | Before a household connects Home Assistant |

**To prove in B1's design:** that the digest Ollama reports is the same on Windows and macOS and across Ollama versions, and what happens when the publisher updates the model under the same name. EBG-0200 (a stronger checker) changes the same list.

**Considered and not proposed:**

- **Checking the 1.6 GB model file itself.** It took several seconds on one PC, and only guards against someone who can already change files in the account. It belongs in B3 if anywhere.
- **Ignoring every outside setting.** The release run tests the very installer that households receive, using those settings. Removing them would weaken that test and break Home Assistant, for little gain.

---

# 7. Household Recommendations

| # | Recommendation |
|---|----------------|
| H1 | Everyday accounts are standard accounts. An administrator's account has a password and is locked when left |
| H2 | **Before creating a child's account:** close drives and folders holding Ollama's models or any work to other accounts |
| H3 | Engineering tools and the approval service only in an account nobody else uses |
| H4 | Switch off what is not used: file sharing, old firewall rules, remote tools |
| H5 | **Where secrets live.** For JARVIS while it runs, the operating system's own store: a password manager is no stronger here, because an unlocked one answers any program in the same session. For master copies, a password manager with two-factor sign-in; Bitwarden's free plan is enough. A spending limit on the Claude key, and a separate key for JARVIS |
| H6 | Compare the parental controls built into Windows and macOS |

---

# 8. Decisions of the Programme Sponsor

**Decided 20 December 2026: as recommended, with D-3 changed to a separate key.** No reviewer saw the final D-2 and D-3 before the decision; both reviewed them after the commit (`6b49e4b`) and found them recorded honestly.

| ID | Question | Decision |
|----|----------|----------|
| D-1 | A recovery code for the command-line PIN reset? | **No.** In a shared account the same person can edit the data directly. In a child's own account, B3 removes the need |
| D-2 | A child's own account (B3)? | **After go-live.** Until then the parent sets JARVIS up in the child's account first, with the parent's PIN and a Child profile (B0). The PIN and the Child profile then work as they do in a shared account, where the same reset can be run, and the parent's files and keys are out of reach. **To accept:** a determined child can undo them or use the local AI directly, and the parent must look in that account to notice |
| D-3 | Claude for a Child, in a child's own account? | **Allowed, with a separate key** that has its own low spending limit, never the parent's key. The recommendation had been local AI only; it was changed because a small local model is not dependable for schoolwork (a judgement, not measured here). Claude stays off until the Administrator turns it on for that child. **Accepted:** the child can find that key and use it outside JARVIS, without its safety checks. The limit is set at Anthropic, not enforced by JARVIS; it caps the cost, and the parent can cancel the key. A PIN reset withdraws the consent, so it turns Claude off in JARVIS |
| D-4 | Are B1, B2, B5 and B6 required before go-live? | **Yes** |
| D-5 | Change the approval service to keep only a fingerprint (hash) of the approving token? | **Yes, after go-live.** Small. It narrows the exception of ESR-0051 and does not close it |
| D-6 | The Programme Sponsor's own computer in this public report? | **No.** Its details stay in the private note |

---

# 9. Version History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 0.6 | 21 December 2026 | Claude Engineering Implementer | Post-commit reviews: the decisions' review status stated; a figure generalised. |
| 0.5 | 20 December 2026 | Claude Engineering Implementer | The Programme Sponsor's decisions recorded; D-3 changed to a separate key. |
| 0.4 | 20 December 2026 | Claude Engineering Implementer | D-2 and B0 changed: set up by the parent first, rather than not used in the child's account. |
| 0.3 | 20 December 2026 | Claude Engineering Implementer | Both reviewers' findings on v0.2 addressed: the guides' gap (B0); B3 reduced to what its design must solve; B1 and B2 made smaller; P10 split; B5 and B6 sized Medium; findings described without steps. |
| 0.2 | 20 December 2026 | Claude Engineering Implementer | Reworked after Antigravity's design review and checked against 0.2.3; P18 to P22 new. Not committed. |
| 0.1 | 8 December 2026 | Claude Engineering Implementer | First draft. Not committed. |
