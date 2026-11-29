# Research findings, part 2: threat detection, protective action and approved remediation for JARVIS

Date: 29 November 2026. Researcher: Claude (Opus 5.5). For independent confirmation by Antigravity (Gemini).

**Sponsor requirement (verbatim intent):** "If there is a breach or a potential cyber attack, JARVIS should be able to act to protect the systems it is connected to, and at least recommend remediation that can be approved by me via a text message or pop-up."

Context: same as part 1 (FINDINGS.md). Repository at the repository root. Relevant JARVIS rules:
- GAM-0001 Section 8A.3 (`aiems/models/GAM-0001_GUARDIAN_AUTHORITY_AND_BOUNDARY_MODEL.md`) permanently forbids these local-agent actions: installing or uninstalling software, force-terminating applications, OS or firmware changes, "disabling or weakening security controls", and smart-home commands touching locks or alarms.
- GAM-0001 Section 8A.2 sets the ceiling for any local-agent action at approval-required (never autonomous). Section 8A.4 requires Administrator approval.
- GAM-0001 Section 9.3 describes "Trusted Mobile Approve/Deny" as a future capability. A remote channel can only exercise authority the role already has, and each approval is scoped to one action.
- Sentinel denies `LOCAL_AGENT_ACTION` today. Read-only GIA observability (CPU, memory, disk, process presence) exists. EBG-0177 covers home cameras via Home Assistant (backlog, after go-live).

Status key as in part 1: **V** = read at the primary source; **S** = search summary only; **R** = checked in the repository.

---

## G. Threat detection and response

**G1 (S).** Free, self-hosted detection tools are rule-based, heuristic or crowd-sourced, not AI. Wazuh (GPLv2) covers host and log monitoring, with a heavy manager (estimates of 8 GB+ RAM). Suricata covers network IDS/IPS. CrowdSec is a lightweight behaviour-based blocker with a shared blocklist (about 100 MB). The usual advice for small setups is to start with CrowdSec and add the others as needed. I found no mature open-source "AI threat detection" for home use. Sources: https://ossalt.com/guides/wazuh-vs-crowdsec-vs-suricata-2026, https://www.decryptiondigest.com/blog/zero-budget-security-stack-free-tools

**G2 (S).** Windows Defender can be read and driven locally through the PowerShell Defender module: `Get-MpComputerStatus` (protection state), `Get-MpThreat` and `Get-MpThreatDetection` (threat history), `Start-MpScan` (quick, full or custom scan), and `Remove-MpThreat` (removes active threats). Source: https://learn.microsoft.com/en-us/defender-endpoint/use-powershell-cmdlets-microsoft-defender-antivirus

**G3 (S).** macOS security state can be read from the command line: `fdesetup status` (FileVault), `socketfilterfw --getglobalstate` (firewall; reportedly unreliable on newer macOS), `spctl --status` (Gatekeeper), `csrutil status` (SIP), and the XProtect version via `system_profiler SPInstallHistoryDataType`. There is no clean command for whether XProtect is enabled, and no public remediation API. SilentKnight/silnite are free tools that cover these checks. Sources: https://eclecticlight.co/2025/10/15/check-your-mac-is-secure/, https://mondoo.com/docs/cnspec/os/mac

**G4 (S).** Network containment: AdGuard Home has a documented REST API and can block a specific client device (DNS-level, so a device using its own DNS or a VPN can bypass it). Pi-hole blocks domains, not devices. I found no documented client-quarantine API for UniFi in these results. Real device isolation depends on the household's router. Sources: https://raw.githubusercontent.com/AdguardTeam/AdGuardHome/master/README.md, https://openwrt.org/docs/guide-user/services/dns/adguard-home

**G5 (S).** In consumer products, Firewalla (2025-2026) auto-blocks domains registered in the last 14 days, learns each device's normal behaviour, and auto-isolates Wi-Fi devices on its own access-point hardware (beta). Its AI only explains an alarm when the user asks. The AI does not take the action. Sources: https://itbrief.co.uk/story/firewalla-app-1-69-adds-ai-threat-analysis-phishing, https://securitybrief.co.uk/story/firewalla-app-1-66-brings-zero-trust-ai-insights-new-parental-tools

## H. Risks of AI that acts on security events

**H1 (S).** Attackers can write the content that an AI security agent reads (log fields, filenames, emails), and can steer it through indirect prompt injection. Reported success rates vary widely (about 27% to 83%) and are not comparable. Detection filters caught few injections in one study. A gate on approval limits what a fooled agent *does*, not what it *concludes*: it can still recommend the wrong thing, or reassure you falsely. Recommended designs remove write and shell access from any model that reads raw logs, never let one agent both detect and suppress alerts, and put a deterministic allow-list between the model's suggestion and any action. Sources: https://secjuice.com/attackers-write-your-logs-your-socs-ai-assistant-reads-them/, https://simbian.ai/blog/indirect-prompt-injection-ai-soc-agents, https://www.riskinsight-wavestone.com/en/2026/11/agentic-soc-ready-to-hand-over-the-keys-to-ai/

**H2 (V, abstract only).** arXiv 2610.09906 (IEEE CSR 2026, 7 Oct 2026), "Constrained-Action AI Remediation for SIEM/XDR". The LLM may only choose an intent from a closed vocabulary. Each intent maps to a templated command run by a thin endpoint agent, with an argument validator as a backstop. A NeMo-Guardrails proxy raised injection recall from 25.0% to 94.5% at a 0.1% false-positive rate. In a red-team exercise, the closed vocabulary and validator contained the LLM's failures before any command crossed the trust boundary. The authors say the loop "is best run human-in-the-loop or delayed". Not measured in a real deployment.

**H3 (V, abstract only).** arXiv 2609.21081 ("Loopjacking", 17 Sep 2026). A human approves operation A, but the system executes B. This happens either because B was hidden or misrepresented at approval time, or because B was swapped in after approval. The paper reproduced this in Agno AgentOS (7 releases) and LangGraph Agent Server (12 versions). The OpenAI Agents SDK, which binds each approval exactly to its call, resisted it. The defence is a complete, canonical rendering of the action at approval, plus an exact comparison at execution time, or preventing the pending action from being changed.

**H4 (V).** NCSC "Managing the cyber risk of agentic AI" (interim blog, 20 Aug 2026). The NCSC says approvals must be "guaranteed and gated". It recommends least privilege with the shortest-lived credentials, "always run AI agents within a sandboxed environment", deny-by-default networking, protected (ideally immutable) logs, and that "you should always be able to 'pull the plug'". It does not cover consumer or home use, and does not specifically address AI for cyber defence. Source: https://www.ncsc.gov.uk/blogs/managing-the-cyber-risk-of-agentic-ai

## I. The approval channel (text message or pop-up)

**I1 (S).** ntfy (self-hostable, free) supports up to three action buttons per notification, each of which can send an HTTP request, so it can carry an approve or deny. Action buttons were reported as limited on the iOS app (as of May 2025; current state unverified). Because the button is a plain HTTP callback, the receiving end must authenticate the tap and bind it to one specific pending action. Sources: https://www.home-assistant.io/actions/ntfy.publish/, https://community.home-assistant.io/t/ntfy-sh-with-actions/578603

**I2 (inference, not researched).** Real SMS needs a paid gateway (for example Twilio), which conflicts with the no-recurring-spend constraint. Free alternatives include a desktop pop-up in the existing Tauri app, ntfy, or a messaging-app bot such as Telegram (free, but messages pass through a third party). The Sponsor already uses Tailscale for the Sponsor Approval Service, which could carry the approval callback to a phone without exposing JARVIS to the internet.

**I3 (R).** JARVIS already contains an approval-binding pattern that meets H3's requirements: `EscalationOffers` in `jarvis/interfaces/escalation.py`. It issues a random one-time token, bound to the profile and to the exact message held on the server (the client cannot swap the text after agreeing), which expires after 10 minutes and works once. The same shape could bind a remediation approval to one exact, canonical action.

---

## Draft assessment (for the Sponsor; not yet decided)

1. **Feasible shape: "detect with code, explain with AI, act from a fixed list, a human approves each action."** Deterministic sources gather the facts (Defender status and threat history, Mac security status, CrowdSec, the router or AdGuard client list). The LLM only explains and proposes, choosing from a closed list of templated actions (H2). Each action is shown in full and bound to a one-time, expiring, single-use token (H3, I3). The Administrator approves it by pop-up or phone notification (I1, I2, GAM-0001 9.3).
2. **Candidate first actions, all reversible:** start a Defender scan; quarantine a threat Defender has already found (Defender's own remediation); block a device or domain in AdGuard Home; show step-by-step guidance for anything else.
3. **Conflicts with existing rules that need a Sponsor decision:** "act to protect" means local-agent actions, which GAM-0001 8A denies today. Some candidate actions (for example `Remove-MpThreat`, firewall changes) arguably fall under 8A.3's permanently forbidden "OS-level changes" or "security controls" tiers. Others (an AdGuard client block) fall under its "conditionally eligible" tier. Either way, this needs a GAM-0001 amendment, Sentinel policy work, and the Action faculty that EBG-0021 gates.
4. **No autonomous action, even in an emergency.** The research (H1, H4, G5) and GAM-0001 8A.2 agree: a model that reads attacker-written content must not act alone. The only automatic protection should come from the deterministic tools themselves (Defender, CrowdSec, the router), not the LLM.
5. **Scope:** this is a new faculty (security monitoring plus the Action faculty plus mobile approval), not a feature tweak. It would come after go-live, alongside or after the EBG-0176/0177 camera work.
