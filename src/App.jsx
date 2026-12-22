import { useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { getVersion } from "@tauri-apps/api/app";
import { listen } from "@tauri-apps/api/event";
import {
  ChevronDown,
  CircleUserRound,
  Mic,
  SendHorizontal,
  Volume2,
} from "lucide-react";

import { STATUS } from "./platformStatus.js";
import { deriveCapabilityList, visibleToGuardianColumn } from "./capabilities.js";
import { AvailableColumn, CapabilityPanel } from "./CapabilityPanel.jsx";
import { canAskClaude, viewsForRole } from "./roles.js";
import { GuardianOrbGraph } from "./GuardianOrbGraph.jsx";
import { ActiveClustersPanel, KnowledgeMetricsPanel } from "./KnowledgeGraphPanels.jsx";
import { AgentFrameworkPanel } from "./AgentFrameworkPanel.jsx";
import { MemoryManagementPanel } from "./MemoryManagementPanel.jsx";
import { ClaudeBadge, ClaudeConfirmDialog, EscalationBar } from "./ClaudeEscalation.jsx";
import { LocalAiPanel } from "./LocalAiPanel.jsx";
import { VoicePanel } from "./VoicePanel.jsx";
import { PresenceOrb } from "./PresenceOrb.jsx";
import { FirstRun } from "./FirstRun.jsx";
import { PinDialog, PinNotices } from "./AdminPin.jsx";
import { CHECKER_ADMIN_ROLE, checkerState } from "./checkerState.js";
import { ChildAcknowledgementCard } from "./ChildConsent.jsx";
import { ChildFirstUse } from "./ChildDisclosure.jsx";

// Only a Child profile is ever held at the first-use explanation (WP6d, D1);
// everyone else goes straight to the conversation.
function ChildFirstUseGate({ active, profileId, children }) {
  if (!active) return children;
  return <ChildFirstUse profileId={profileId}>{children}</ChildFirstUse>;
}
import { SettingsView } from "./SettingsView.jsx";
import { deriveOrbState, isConnecting, isOffline, orbReadout } from "./orbState.js";
import { NavRail, TopBar, VIEWS } from "./Shell.jsx";

// The idle lock (ESR-0062 WP2, EIP-ESR0062-002 L2-L4): who may be signed out,
// what counts as a person's use, and how often the screen reports and asks.
const IDLE_LOCKED_ROLES = ["Adult", "Administrator"];
const IDLE_LOCK_DEFAULT_MINUTES = 15;
const ACTIVITY_EVENTS = ["pointerdown", "keydown", "wheel", "touchstart"];
const ACTIVITY_REPORT_MS = 60_000;
const IDLE_CHECK_MS = 30_000;

// Live overrides for platformStatus.js's static defaults, sourced from a real
// `platform.status` JSON-RPC call through the Tauri sidecar bridge
// (ADR-0019, ESR-0017 WP9). Per the WP9 design, a failed or not-yet-resolved
// call must show an honest connecting/offline state - never a silently
// retained mock "Operational" claim.
function derivePlatformIndicator(platformState, platformError) {
  if (platformError) return { label: "OFFLINE", status: STATUS.OFFLINE };
  if (!platformState) return { label: "CONNECTING", status: STATUS.CONNECTING };
  return platformState.state === "Running"
    ? { label: "JARVIS PLATFORM", status: STATUS.OPERATIONAL }
    : { label: platformState.state.toUpperCase(), status: STATUS.OFFLINE };
}

// System Health panel rows (JRM-0001 Track C Near-term): Guardian, Sentinel
// and Providers, sourced only from real `platform.status` fields. As of
// ESR-0023 WP6 (EBG-0073), SystemHealthPanel is these rows' sole owner -
// the capability list (src/capabilities.js) carries the rest.
// Must match MAX_MESSAGE_CHARS in jarvis/interfaces/stdio_rpc.py (EBG-0143,
// ESR-0059 WP8): the backend refuses longer messages, so the input stops
// accepting typing at the same limit instead of failing after send.
const MAX_MESSAGE_CHARS = 4000;
// A Child's or Guest's message is shorter, so the safety checker reads all of
// it (MODERATED_MESSAGE_CHARS, ESR-0061 WP6b); so is one sent with no profile
// signed in once the household has profiles.
const MODERATED_MESSAGE_CHARS = 1000;
const MODERATED_ROLES = ["Child", "Guest"];

const SYSTEM_HEALTH_LABELS = { guardian: "Guardian", sentinel: "Sentinel", providers: "Providers" };

function deriveSystemHealth(platformState, platformError) {
  if (platformError) {
    return ["guardian", "sentinel", "providers"].map((id) => ({
      id,
      label: SYSTEM_HEALTH_LABELS[id],
      state: STATUS.OFFLINE,
      detail: "JARVIS backend is unavailable",
    }));
  }
  if (!platformState) {
    return ["guardian", "sentinel", "providers"].map((id) => ({
      id,
      label: SYSTEM_HEALTH_LABELS[id],
      state: STATUS.CONNECTING,
      detail: "Connecting to the JARVIS backend...",
    }));
  }

  const running = platformState.state === "Running";
  const providers = Array.isArray(platformState.providers) ? platformState.providers : [];

  return [
    {
      id: "guardian",
      label: SYSTEM_HEALTH_LABELS.guardian,
      state: running ? STATUS.OPERATIONAL : STATUS.OFFLINE,
      detail: `Runtime: ${platformState.state}`,
    },
    {
      id: "sentinel",
      label: SYSTEM_HEALTH_LABELS.sentinel,
      state: running ? STATUS.OPERATIONAL : STATUS.OFFLINE,
      detail: running
        ? platformState.policyEngine
          ? `Trust gateway active (${platformState.policyEngine})`
          : "Trust gateway active"
        : "Not running",
    },
    {
      id: "providers",
      label: SYSTEM_HEALTH_LABELS.providers,
      state: providers.length > 0 ? STATUS.OPERATIONAL : STATUS.OFFLINE,
      detail: providers.length > 0 ? providers.join(" -> ") : "No providers connected",
    },
  ];
}

function SystemHealthPanel({ platformState, platformError, lastHeartbeatAt }) {
  const rows = deriveSystemHealth(platformState, platformError);

  return (
    <aside className="system-health-panel" aria-labelledby="system-health-heading">
      <h2 id="system-health-heading">System Health</h2>
      <div className="system-health-list">
        {rows.map((row) => (
          <article className="system-health-row" key={row.id}>
            <span className="system-health-label">{row.label}</span>
            <span className="system-health-value">
              <StateDot state={row.state} />
              <span>{row.detail}</span>
            </span>
          </article>
        ))}
      </div>
      {/* EIP-ESR0031-002: proves the streaming-notification plumbing works end
          to end with real, live data - not a decorative placeholder. Absent
          until the first heartbeat actually arrives, never a fabricated
          initial value. */}
      <p className="system-health-heartbeat">
        {lastHeartbeatAt
          ? `Backend heartbeat: ${lastHeartbeatAt.toLocaleTimeString()}`
          : "Backend heartbeat: waiting for first signal…"}
      </p>
    </aside>
  );
}

const stateClass = (state) => state.toLowerCase().replaceAll(" ", "-");

function StatusBadge({ state }) {
  return <span className={`status-badge status-${stateClass(state)}`}>{state}</span>;
}

function StateDot({ state }) {
  return <span className={`state-dot dot-${stateClass(state)}`} aria-hidden="true" />;
}

// GAM-0001 Section 8.1's Household Role Model - the only roles a profile may
// be created with (EIP-ESR0046-001).
const HOUSEHOLD_ROLES = ["Administrator", "Adult", "Child", "Guest"];

function ProfileCard({
  profiles,
  activeProfile,
  profileError,
  onCreateProfile,
  onSelectProfile,
  inTopBar = false,
  summaryRef,
}) {
  const [pickerOpen, setPickerOpen] = useState(false);
  const [newDisplayName, setNewDisplayName] = useState("");
  const [newRole, setNewRole] = useState(HOUSEHOLD_ROLES[0]);

  // Profiles exist but none is signed in (a fresh start): choose one. Choosing
  // an Adult or Administrator asks for the PIN when one is set (ESR-0061 WP6a);
  // only an Administrator can add profiles, so no create form is offered here.
  if (!activeProfile && (profiles ?? []).length > 0) {
    return (
      <section className="profile-card profile-card-create" aria-label="Choose a Guardian profile">
        <p>Who is using JARVIS?</p>
        <ul className="profile-picker profile-chooser" aria-label="Profiles">
          {profiles.map((profile) => (
            <li key={profile.id}>
              <button type="button" onClick={() => onSelectProfile(profile.id)}>
                <strong>{profile.displayName}</strong>
                <span>{profile.role}</span>
              </button>
            </li>
          ))}
        </ul>
        {profileError && (
          <p className="profile-error" role="alert">
            {profileError}
          </p>
        )}
      </section>
    );
  }

  if (!activeProfile) {
    return (
      <section className="profile-card profile-card-create" aria-label="Create a Guardian profile">
        <form
          className="profile-create-form"
          onSubmit={(event) => {
            event.preventDefault();
            const trimmed = newDisplayName.trim();
            if (!trimmed) return;
            onCreateProfile(trimmed, newRole);
            setNewDisplayName("");
          }}
        >
          <span className="avatar" aria-hidden="true">
            <CircleUserRound size={34} />
          </span>
          <div className="profile-create-fields">
            <input
              value={newDisplayName}
              onChange={(event) => setNewDisplayName(event.target.value)}
              placeholder="Your name"
              aria-label="New profile display name"
            />
            <select
              value={newRole}
              onChange={(event) => setNewRole(event.target.value)}
              aria-label="New profile household role"
            >
              {HOUSEHOLD_ROLES.map((role) => (
                <option key={role} value={role}>
                  {role}
                </option>
              ))}
            </select>
            <button type="submit" disabled={newDisplayName.trim().length === 0}>
              Create profile
            </button>
          </div>
        </form>
        {profileError && (
          <p className="profile-error" role="alert">
            {profileError}
          </p>
        )}
      </section>
    );
  }

  const otherProfiles = (profiles ?? []).filter((profile) => profile.id !== activeProfile.id);

  return (
    <section className={`profile-card${inTopBar ? " in-topbar" : ""}`} aria-label="Signed in profile">
      <button
        ref={summaryRef}
        type="button"
        className="profile-summary"
        onClick={() => setPickerOpen((open) => !open)}
        aria-expanded={pickerOpen}
        aria-label="Switch Guardian profile"
      >
        <span className="avatar" aria-hidden="true">
          {activeProfile.displayName.trim().charAt(0).toUpperCase() || "?"}
        </span>
        <div>
          <strong>{activeProfile.displayName}</strong>
          <span>{activeProfile.role}</span>
        </div>
        <ChevronDown size={16} aria-hidden="true" />
      </button>
      {pickerOpen && otherProfiles.length > 0 && (
        <ul className="profile-picker" aria-label="Other profiles">
          {otherProfiles.map((profile) => (
            <li key={profile.id}>
              <button
                type="button"
                onClick={() => {
                  onSelectProfile(profile.id);
                  setPickerOpen(false);
                }}
              >
                <strong>{profile.displayName}</strong>
                <span>{profile.role}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {profileError && (
        <p className="profile-error" role="alert">
          {profileError}
        </p>
      )}
    </section>
  );
}

// Guardian Orb Phase 2 (EBG-0121): a cluster counts as "active" for this
// long after its most recent recorded RPC activity before illumination
// fades. Deliberately short - this reflects genuinely current access, not a
// lingering decorative state. Pruned on a plain interval, checked this often.
const CLUSTER_ACTIVE_WINDOW_MS = 10000;
const CLUSTER_PRUNE_INTERVAL_MS = 2000;

function GuardianOrbit({ knowledgeGraph, knowledgeGraphError, activeClusters }) {
  return (
    <section className="guardian-stage" aria-label="Guardian">
      <div className="guardian-orb" role="img" aria-label="Repository knowledge graph">
        <GuardianOrbGraph
          graph={knowledgeGraph}
          loading={!knowledgeGraph && !knowledgeGraphError}
          error={knowledgeGraphError}
          activeClusters={activeClusters}
        />
      </div>
    </section>
  );
}

// Where a reply came from (WP4b, EIP item 6.6). Every reply from the platform
// carries one: the model on this computer, Claude, or "no model", for the
// platform's own messages. Claude is named only on a reply Claude gave, so a
// profile that cannot ask Claude never sees the word.
function ReplySource({ entry }) {
  if (entry.source === "claude") {
    return (
      <span className="reply-source">
        <ClaudeBadge /> answered over the internet
      </span>
    );
  }
  if (entry.source === "local") {
    return (
      <span className="reply-source">
        On this computer{entry.model ? ` · ${entry.model}` : ""}
      </span>
    );
  }
  if (entry.source === "none") return <span className="reply-source">No AI model answered</span>;
  return null;
}

// The permanent line above the composer: the person is told they are talking
// to an AI, and where the replies in this conversation come from.
function disclosureText(messages) {
  const lastLocal = [...messages].reverse().find((entry) => entry.source === "local" && entry.model);
  const fromClaude = messages.some((entry) => entry.source === "claude");
  const base = lastLocal
    ? `You are talking to JARVIS, an AI. Replies come from the AI model on this computer (${lastLocal.model}).`
    : "You are talking to JARVIS, an AI. Replies come from the AI model on this computer.";
  return fromClaude ? `${base} Some replies in this conversation came from Claude, over the internet.` : base;
}

function CommandPanel({
  messages,
  inputValue,
  onInputChange,
  onSubmit,
  sending,
  sendError,
  onSpeak,
  speakError,
  isRecording,
  onToggleRecording,
  transcribeError,
  transcriptionAvailable,
  claudeStatus,
  offer,
  escalating,
  onAskClaude,
  onReviewOffer,
  maxChars = MAX_MESSAGE_CHARS,
}) {
  const lastUserMessage = [...messages].reverse().find((entry) => entry.role === "user");
  return (
    <section className="command-panel" aria-labelledby="command-heading">
      <div className="conversation-area">
        {messages.length > 0 && (
          <div className="conversation-log" aria-live="polite" aria-label="Conversation with Guardian">
          {messages.map((entry) => (
            <p className={`conversation-message ${entry.role}`} key={entry.id}>
              <span>{entry.text}</span>
              {entry.role === "guardian" && (
                <button
                  type="button"
                  className="speak-button"
                  aria-label="Speak this response"
                  onClick={() => onSpeak(entry.text)}
                >
                  <Volume2 size={16} />
                </button>
              )}
              {entry.role === "guardian" && <ReplySource entry={entry} />}
            </p>
          ))}
          </div>
        )}
      </div>
      <div className="composer-area">
      <EscalationBar
        claudeStatus={claudeStatus}
        offer={offer}
        canAsk={Boolean(lastUserMessage) && !sending}
        busy={escalating}
        onAskClaude={onAskClaude}
        onReviewOffer={onReviewOffer}
      />
      {sendError && (
        <p className="conversation-error" role="alert">
          {sendError}
        </p>
      )}
      {speakError && (
        <p className="conversation-error" role="alert">
          {speakError}
        </p>
      )}
      {transcribeError && (
        <p className="conversation-error" role="alert">
          {transcribeError}
        </p>
      )}
      <p className="ai-disclosure" id="ai-disclosure">
        {disclosureText(messages)}
      </p>
      <form
        className="input-shell"
        aria-describedby="ai-disclosure"
        aria-label="Guardian conversation input"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <input
          value={inputValue}
          onChange={(event) => onInputChange(event.target.value)}
          maxLength={maxChars}
          placeholder="Ask Guardian anything..."
          disabled={sending}
        />
        {transcriptionAvailable && (
          <button
            type="button"
            className={`mic-button${isRecording ? " recording" : ""}`}
            aria-label={isRecording ? "Stop recording and transcribe" : "Speak a message"}
            aria-pressed={isRecording}
            disabled={sending}
            onClick={onToggleRecording}
          >
            <Mic size={20} />
          </button>
        )}
        <button type="submit" disabled={sending || inputValue.trim().length === 0} aria-label="Send">
          <SendHorizontal size={24} />
        </button>
      </form>
      </div>
    </section>
  );
}

export function App() {
  const [platformState, setPlatformState] = useState(null);
  const [platformError, setPlatformError] = useState(null);

  const [knowledgeGraph, setKnowledgeGraph] = useState(null);
  const [knowledgeGraphError, setKnowledgeGraphError] = useState(null);

  // Guardian Orb Phase 2 (EBG-0121, UAM-0001 Section 8.1): cluster
  // illumination. Map<cluster, lastActiveAtMs> - a cluster is "active" if it
  // has a recent enough entry (see CLUSTER_ACTIVE_WINDOW_MS below), never a
  // decorative default. Seeded from knowledge_graph's own active_clusters
  // pull field (real prior activity) once it loads, then kept live by
  // knowledge.cluster_activity notifications.
  const [activeClusterTimestamps, setActiveClusterTimestamps] = useState(() => new Map());

  // Which view of the app shell is showing (ESR-0061 WP4a).
  const [view, setView] = useState("guardian");

  const [messages, setMessages] = useState([]);
  const [inputValue, setInputValue] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState(null);
  const [speakError, setSpeakError] = useState(null);

  // Asking Claude (ESR-0061 WP3b, EIP-ESR0061-003 6.5-6.7). `claudeStatus` is
  // what the backend says about Claude for the active profile (configured,
  // whether this role may ask, the month's allowance); `offer` is the latest
  // offer, with the message it is for; nothing is sent until the dialog's
  // confirm button spends the offer's one-time token.
  const [claudeStatus, setClaudeStatus] = useState(null);
  // Bumped when a child says they understand (WP6c), so Claude appears at once.
  const [claudeStatusVersion, setClaudeStatusVersion] = useState(0);
  const [offer, setOffer] = useState(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [escalating, setEscalating] = useState(false);
  const [escalationError, setEscalationError] = useState(null);

  // Model download progress and completion, pushed by the backend as
  // notifications (ESR-0061 WP3c); the Local AI panel acts on them.
  const [pullProgress, setPullProgress] = useState(null);
  // The latest voice notification, for the Voice panel (ESR-0062 WP3).
  const [voiceEvent, setVoiceEvent] = useState(null);
  const [pullFinished, setPullFinished] = useState(null);
  // Which model the person asked to switch to once its download ends. Held here,
  // and acted on here when the download ends, so it works whichever view is
  // showing while a download that takes minutes runs (WP4a implementation
  // review, Low; post-commit review, High).
  const useWhenDoneRef = useRef(null);
  // The button that opened the Claude dialog, so focus can go back to it:
  // Safari and WebKit do not focus a button when it is clicked, so what had
  // focus at the moment of opening is not the opener (WP4d CI finding).
  const dialogOpenerRef = useRef(null);

  // Voice Faculty Increment B (EIP-ESR0047-001): push-to-talk speech input.
  // isRecording drives the mic button's visual state only - the actual
  // MediaRecorder instance and its bounded 30s auto-stop timer live in refs,
  // not state, since neither needs to trigger a re-render.
  const [isRecording, setIsRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  // The Orb's other real events (WP4b): reply audio playing, and whether the
  // last turn failed because no AI model answered.
  const [speaking, setSpeaking] = useState(false);
  const [lastTurnFailed, setLastTurnFailed] = useState(false);
  const audioRef = useRef(null);
  // A conversation belongs to the profile that had it. Every request notes the
  // epoch it started in, and its answer is dropped if the profile has changed.
  const conversationEpochRef = useRef(0);
  const previousProfileIdRef = useRef(null);
  const [transcribeError, setTranscribeError] = useState(null);
  const mediaRecorderRef = useRef(null);
  const recordedChunksRef = useRef([]);
  const recordingTimeoutRef = useRef(null);

  const [profiles, setProfiles] = useState([]);
  // First-run setup (ESR-0061 WP5d). `profilesLoaded` stops a household that
  // already has profiles being shown setup while the list is still on its way;
  // `setupSession` is "first" or "again" while the steps are open and "closed"
  // once finished. Which steps are done is read from real state, never stored.
  const [profilesLoaded, setProfilesLoaded] = useState(false);
  const [setupSession, setSetupSession] = useState(null);
  const [activeProfile, setActiveProfile] = useState(null);
  const [profileError, setProfileError] = useState(null);
  // The Administrator PIN (ESR-0061 WP6a): a switch waiting for the PIN, and the
  // notices an Administrator is shown once on signing in.
  const [pinPrompt, setPinPrompt] = useState(null);
  const [pinNotices, setPinNotices] = useState(null);
  const profileSummaryRef = useRef(null);
  // The idle lock (ESR-0062 WP2, EIP-ESR0062-002 L4): minutes, once signed out.
  const [lockNotice, setLockNotice] = useState(null);
  const activeProfileRef = useRef(null);

  // Agent Framework (EIP-ESR0050-001): agents null = connecting, [] = empty,
  // otherwise the real registered agent name list from guardian.agent.list.
  const [agents, setAgents] = useState(null);
  const [agentsError, setAgentsError] = useState(null);
  const [agentBusy, setAgentBusy] = useState(false);
  const [agentResult, setAgentResult] = useState(null);
  const [agentInvokeError, setAgentInvokeError] = useState(null);

  // Memory Management (EBG-0131, ESR-0058 WP6): recordCount null =
  // connecting, otherwise the real memory.status count.
  const [memoryRecordCount, setMemoryRecordCount] = useState(null);
  const [memoryStatusError, setMemoryStatusError] = useState(null);

  // The local model's status, read here for the capability list (ESR-0061 WP4c).
  // The AI models view reads its own copy; this one only feeds the honest list.
  const [ollamaStatus, setOllamaStatus] = useState(null);
  // Re-read every few seconds while the models load (EBG-0198).
  const [ollamaWarmTick, setOllamaWarmTick] = useState(0);
  const [ollamaStatusError, setOllamaStatusError] = useState(null);

  // EIP-ESR0031-002 (Streaming Notifications MVP): the UXP's first live-push
  // channel. platform_status/knowledge_graph above remain one-time mount
  // fetches, unchanged - this is a second, independent channel proving the
  // Python-to-Rust-to-React notification plumbing works, not a replacement.
  const [lastHeartbeatAt, setLastHeartbeatAt] = useState(null);

  // The app's own version, as the shell reports it (WP4d: the inventory's
  // footer row). Absent until read, and absent if it cannot be, never guessed.
  const [appVersion, setAppVersion] = useState(null);
  useEffect(() => {
    let cancelled = false;
    getVersion()
      .then((version) => {
        if (!cancelled) setAppVersion(version);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;

    invoke("platform_status")
      .then((status) => {
        if (!cancelled) setPlatformState(status);
      })
      .catch((error) => {
        if (!cancelled) setPlatformError(String(error));
      });

    invoke("knowledge_graph")
      .then((graph) => {
        if (!cancelled) {
          setKnowledgeGraph(graph);
          // Seed from real prior activity (EBG-0121) so a cluster active in
          // the moments just before the UXP mounted is not shown as falsely
          // idle - the same "now" all subsequent notification timestamps use.
          const activeAtMount = graph.active_clusters ?? [];
          if (activeAtMount.length > 0) {
            const now = Date.now();
            setActiveClusterTimestamps((current) => {
              const next = new Map(current);
              activeAtMount.forEach((cluster) => next.set(cluster, now));
              return next;
            });
          }
        }
      })
      .catch((error) => {
        if (!cancelled) setKnowledgeGraphError(String(error));
      });

    invoke("list_profiles")
      .then((result) => {
        if (cancelled) return;
        setProfiles(result.profiles ?? []);
        setProfilesLoaded(true);
      })
      .catch((error) => {
        if (!cancelled) setProfileError(String(error));
      });

    invoke("active_profile")
      .then((result) => {
        if (cancelled) return;
        const profile = result.profile ?? null;
        setActiveProfile(profile);
        // An Administrator already signed in at startup never switches in, so
        // the PIN notices are fetched here instead (WP6a review M1).
        if (profile?.role === "Administrator") {
          invoke("take_pin_notices")
            .then((taken) => {
              if (!cancelled && taken.pinNotices?.length) setPinNotices(taken.pinNotices);
            })
            .catch(() => {});
        }
      })
      .catch((error) => {
        if (!cancelled) setProfileError(String(error));
      });

    invoke("list_agents")
      .then((result) => {
        if (!cancelled) setAgents(result.agents ?? []);
      })
      .catch((error) => {
        if (!cancelled) setAgentsError(String(error));
      });

    invoke("memory_status")
      .then((result) => {
        if (!cancelled) setMemoryRecordCount(result.recordCount ?? 0);
      })
      .catch((error) => {
        if (!cancelled) setMemoryStatusError(String(error));
      });

    return () => {
      cancelled = true;
    };
  }, []);

  // Who may ask Claude depends on the active profile's role, so this is read
  // again whenever the profile changes. A failed read hides the controls
  // rather than guessing.
  useEffect(() => {
    let cancelled = false;
    setOffer(null);
    setConfirmOpen(false);
    invoke("provider_status")
      .then((result) => {
        if (!cancelled) setClaudeStatus(result.claude ?? null);
      })
      .catch(() => {
        if (!cancelled) setClaudeStatus(null);
      });
    return () => {
      cancelled = true;
    };
  }, [activeProfile?.id, claudeStatusVersion]);

  // ESR-0063 WP10 C9: whether JARVIS's data may not be where the household
  // expects. platform.status answers only for an Adult or Administrator, or
  // before any profile exists (first setup, where a redirected data folder
  // shows first; Antigravity M3), so it is asked again whenever the profile
  // changes. A yes or no, never the place.
  const [unusualDataLocation, setUnusualDataLocation] = useState(false);
  const [dataNoticeDismissed, setDataNoticeDismissed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    setDataNoticeDismissed(false);
    invoke("platform_status")
      .then((status) => {
        if (!cancelled) setUnusualDataLocation(Boolean(status?.unusualDataLocation));
      })
      .catch(() => {
        if (!cancelled) setUnusualDataLocation(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeProfile?.id]);

  // ESR-0063 WP10 C5: an Administrator is warned about the safety checker at
  // sign-in, and at start when already signed in (the status below is re-read
  // on both). Dismissed until the profile changes.
  const [checkerWarningDismissed, setCheckerWarningDismissed] = useState(false);
  useEffect(() => setCheckerWarningDismissed(false), [activeProfile?.id]);

  // Re-read when the profile changes and when a download ends, so the list says
  // Ready as soon as the chosen model is there.
  const pullFinishedAt = pullFinished?.at ?? null;
  useEffect(() => {
    let cancelled = false;
    let warmTimer;
    invoke("ollama_status")
      .then((result) => {
        if (cancelled) return;
        setOllamaStatus(result);
        setOllamaStatusError(null);
        if (result?.warming) {
          warmTimer = setTimeout(() => setOllamaWarmTick((value) => value + 1), 3000);
        }
      })
      .catch((error) => {
        if (cancelled) return;
        setOllamaStatus(null);
        setOllamaStatusError(String(error));
      });
    return () => {
      cancelled = true;
      clearTimeout(warmTimer);
    };
  }, [activeProfile?.id, pullFinishedAt, ollamaWarmTick]);

  // Switching profile clears the on-screen conversation, any open offer or
  // dialog, and anything in flight (WP4b, EIP item 6.2): the backend keeps each
  // profile's history separate, so the screen must not show the previous
  // profile's messages - or its Claude labels - to the next person.
  useEffect(() => {
    const previous = previousProfileIdRef.current;
    previousProfileIdRef.current = activeProfile?.id ?? null;
    // From none to a profile clears too (ESR-0062 WP2, review L-3): anything
    // typed before anyone signed in must not carry into the next person's.
    if (previous === (activeProfile?.id ?? null)) return;
    conversationEpochRef.current += 1;
    setMessages([]);
    setInputValue("");
    setSending(false);
    setSendError(null);
    setSpeakError(null);
    setTranscribeError(null);
    setEscalating(false);
    setEscalationError(null);
    setLastTurnFailed(false);
    setOffer(null);
    setConfirmOpen(false);
    setAgentBusy(false);
    setAgentResult(null);
    setAgentInvokeError(null);
    if (audioRef.current) {
      audioRef.current.pause?.();
      audioRef.current = null;
    }
    setSpeaking(false);
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      // Recording belongs to the previous person too: stop it; its onstop
      // releases the microphone and drops the audio.
      mediaRecorderRef.current.stop();
    }
    if (recordingTimeoutRef.current) {
      clearTimeout(recordingTimeoutRef.current);
      recordingTimeoutRef.current = null;
    }
    setIsRecording(false);
    setTranscribing(false);
  }, [activeProfile?.id]);

  // The idle lock (ESR-0062 WP2, EIP-ESR0062-002 L2-L4). The backend decides;
  // the screen reports a person's use, asks when it may have missed a lock
  // (window focused or shown again, and every 30 seconds), and clears itself
  // through the ordinary switch path when told.
  useEffect(() => {
    activeProfileRef.current = activeProfile;
    if (activeProfile) setLockNotice(null);
  }, [activeProfile]);

  const signOutAfterIdle = (minutes) => {
    setActiveProfile(null);
    setPinPrompt(null);
    setPinNotices(null);
    setLockNotice(minutes ?? IDLE_LOCK_DEFAULT_MINUTES);
  };

  // The backend's answer says who is signed in; a screen still showing someone
  // else has missed a lock. An answer is compared only with the profile shown
  // when it was asked, so a switch made meanwhile is never mistaken for a lock
  // (implementation review L-2).
  const askSession = (command) => {
    const askedFor = activeProfileRef.current?.id ?? null;
    invoke(command)
      .then((result) => {
        const shown = activeProfileRef.current;
        if (!shown || shown.id !== askedFor || !result) return;
        if (result.activeProfileId !== shown.id) signOutAfterIdle(result.idleLockMinutes);
      })
      .catch(() => {});
  };

  const lockable = Boolean(activeProfile && IDLE_LOCKED_ROLES.includes(activeProfile.role));

  useEffect(() => {
    if (!lockable) return undefined;
    let lastReported = 0;
    const report = () => {
      const now = Date.now();
      if (now - lastReported < ACTIVITY_REPORT_MS) return;
      lastReported = now;
      askSession("session_activity");
    };
    const check = () => askSession("session_idle_check");
    const onVisibility = () => {
      if (document.visibilityState === "visible") check();
    };
    for (const name of ACTIVITY_EVENTS) window.addEventListener(name, report, { passive: true });
    window.addEventListener("focus", check);
    document.addEventListener("visibilitychange", onVisibility);
    const poll = setInterval(check, IDLE_CHECK_MS);
    return () => {
      for (const name of ACTIVITY_EVENTS) window.removeEventListener(name, report);
      window.removeEventListener("focus", check);
      document.removeEventListener("visibilitychange", onVisibility);
      clearInterval(poll);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProfile?.id, lockable]);

  // Recording or listening to a reply is use too, though nobody touches
  // anything (review L-2): reported now and each minute while it lasts.
  useEffect(() => {
    if (!lockable || !(isRecording || speaking)) return undefined;
    const report = () => askSession("session_activity");
    report();
    const timer = setInterval(report, ACTIVITY_REPORT_MS);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lockable, isRecording, speaking]);

  // Re-reads the real count after a restore, rather than trusting the
  // restore response's own recordCount as a proxy for the store's new
  // total - restoring into a non-empty store (once ever allowed) would
  // make those two numbers genuinely different.
  const refreshMemoryStatus = () => {
    invoke("memory_status")
      .then((result) => setMemoryRecordCount(result.recordCount ?? 0))
      .catch((error) => setMemoryStatusError(String(error)));
  };

  // The count belongs to the profile that is active (the backend counts that
  // profile's notes and the household's), so it is read again at a switch; the
  // panel is keyed by profile so the previous profile's opened list goes too.
  useEffect(() => {
    if (activeProfile?.id) refreshMemoryStatus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProfile?.id]);

  useEffect(() => {
    let unlisten;
    let cancelled = false;

    listen("jarvis://notification", (event) => {
      if (event.payload?.method === "system.heartbeat") {
        setLastHeartbeatAt(new Date());
      }
      // The backend signed out an idle Adult or Administrator (WP2, L3-L4).
      if (event.payload?.method === "profile.locked") {
        signOutAfterIdle(event.payload.params?.minutes);
      }
      if (event.payload?.method === "ollama.pullProgress") {
        setPullProgress(event.payload.params ?? null);
      }
      // Voice setup (ESR-0062 WP3): the panel shows progress; when a voice comes
      // on or goes off, the platform status is re-read so the speak and
      // microphone buttons follow without a restart.
      if (event.payload?.method === "voice.downloadProgress" || event.payload?.method === "voice.changed") {
        setVoiceEvent({ method: event.payload.method, params: event.payload.params ?? {}, at: Date.now() });
      }
      if (event.payload?.method === "voice.changed") {
        invoke("platform_status")
          .then((status) => setPlatformState(status))
          .catch(() => {});
      }
      if (event.payload?.method === "ollama.pullFinished") {
        const finished = event.payload.params ?? {};
        // Switching to the model the person asked to use happens here, in the
        // app, so it does not depend on which view is showing when the download
        // ends (WP4a post-commit review). The panel is told afterwards, so its
        // refresh sees the switch.
        const wanted = finished.outcome === "completed" && useWhenDoneRef.current === finished.model;
        if (finished.model && useWhenDoneRef.current === finished.model) useWhenDoneRef.current = null;
        const announce = (switchFailed) => setPullFinished({ ...finished, switchFailed, at: Date.now() });
        if (wanted) {
          invoke("ollama_use_model", { model: finished.model })
            .then(() => announce(false))
            .catch(() => announce(true));
        } else {
          announce(false);
        }
      }
      if (event.payload?.method === "knowledge.cluster_activity") {
        const cluster = event.payload?.params?.cluster;
        if (cluster) {
          setActiveClusterTimestamps((current) => {
            const next = new Map(current);
            next.set(cluster, Date.now());
            return next;
          });
        }
      }
    }).then((fn) => {
      if (cancelled) {
        fn();
      } else {
        unlisten = fn;
      }
    });

    return () => {
      cancelled = true;
      if (unlisten) unlisten();
    };
  }, []);

  // Illumination fades rather than sticking on forever - a plain interval,
  // not the shared animation clock (GuardianOrbGraph's own concern), since
  // this only needs to run a few times a second, not every frame.
  useEffect(() => {
    const pruneInterval = setInterval(() => {
      const cutoff = Date.now() - CLUSTER_ACTIVE_WINDOW_MS;
      setActiveClusterTimestamps((current) => {
        let changed = false;
        const next = new Map();
        current.forEach((timestamp, cluster) => {
          if (timestamp >= cutoff) {
            next.set(cluster, timestamp);
          } else {
            changed = true;
          }
        });
        return changed ? next : current;
      });
    }, CLUSTER_PRUNE_INTERVAL_MS);
    return () => clearInterval(pruneInterval);
  }, []);

  const activeClusters = useMemo(
    () => [...activeClusterTimestamps.keys()],
    [activeClusterTimestamps],
  );

  const handleSubmit = () => {
    const message = inputValue.trim();
    if (!message || sending) return;

    setSending(true);
    setSendError(null);
    setMessages((current) => [...current, { id: `${Date.now()}-user`, role: "user", text: message }]);
    setInputValue("");
    setOffer(null);
    setEscalationError(null);

    const epoch = conversationEpochRef.current;
    invoke("send_message", { message })
      .then((response) => {
        if (epoch !== conversationEpochRef.current) return;
        // `answered` is false for the platform's own messages (no provider, not
        // running): no model produced those, and the Orb goes Offline until a
        // turn succeeds. A backend that does not say is not assumed to have failed.
        const answered = response.answered !== false;
        setLastTurnFailed(!answered);
        setMessages((current) => [
          ...current,
          {
            id: `${Date.now()}-guardian`,
            role: "guardian",
            text: response.message,
            source: answered ? "local" : "none",
            model: response.model ?? null,
          },
        ]);
        if (response.escalation?.offered) setOffer({ ...response.escalation, message });
      })
      .catch((error) => {
        if (epoch !== conversationEpochRef.current) return;
        setSendError(`Guardian did not respond: ${error}`);
        setLastTurnFailed(true);
      })
      .finally(() => {
        if (epoch === conversationEpochRef.current) setSending(false);
      });
  };

  // "Ask Claude": an offer for the last thing the person said, whatever the
  // local model answered. Opens the confirmation; sends nothing.
  const handleAskClaude = () => {
    const last = [...messages].reverse().find((entry) => entry.role === "user");
    if (!last) return;
    setEscalationError(null);
    const epoch = conversationEpochRef.current;
    invoke("offer_escalation", { message: last.text })
      .then((requested) => {
        if (epoch !== conversationEpochRef.current) return;
        setOffer({ ...requested, message: last.text });
        setConfirmOpen(true);
      })
      .catch((error) => {
        if (epoch !== conversationEpochRef.current) return;
        setEscalationError(`Could not ask Claude: ${error}`);
      });
  };

  const handleConfirmEscalation = () => {
    if (!offer || escalating) return;
    setEscalating(true);
    setEscalationError(null);

    const epoch = conversationEpochRef.current;
    invoke("escalate_message", { token: offer.token })
      .then((result) => {
        if (epoch !== conversationEpochRef.current) return;
        setMessages((current) => [
          ...current,
          {
            id: `${Date.now()}-claude`,
            role: "guardian",
            text: result.message,
            answeredBy: result.answeredBy ?? null,
            source: result.answeredBy === "claude" ? "claude" : "none",
          },
        ]);
        setClaudeStatus((current) => (current ? { ...current, allowance: result.allowance ?? current.allowance } : current));
      })
      .catch((error) => {
        if (epoch !== conversationEpochRef.current) return;
        setEscalationError(`Claude did not respond: ${error}`);
      })
      .finally(() => {
        if (epoch !== conversationEpochRef.current) return;
        // The token is spent either way, so the offer is over.
        setOffer(null);
        setConfirmOpen(false);
        setEscalating(false);
      });
  };

  const handleSpeak = (text) => {
    setSpeakError(null);

    const epoch = conversationEpochRef.current;
    invoke("speak_message", { text })
      .then((result) => {
        // Audio synthesised for the previous profile is never played to the next.
        if (epoch !== conversationEpochRef.current) return;
        if (result.status !== "synthesized") {
          setSpeakError(result.message || "Guardian could not speak this response.");
          return;
        }
        try {
          // The Orb speaks while this audio plays: the app records play, end
          // and error of the audio it plays (WP4b). A newer reply replaces an
          // older one still playing.
          audioRef.current?.pause?.();
          const audio = new Audio(`data:${result.mimeType};base64,${result.audio}`);
          audioRef.current = audio;
          const stop = () => {
            if (audioRef.current === audio) {
              audioRef.current = null;
              setSpeaking(false);
            }
          };
          audio.onended = stop;
          audio.onerror = () => {
            if (audioRef.current === audio) setSpeakError("Guardian's voice could not play.");
            stop();
          };
          audio
            .play()
            .then(() => {
              if (audioRef.current === audio) setSpeaking(true);
            })
            .catch((error) => {
              if (audioRef.current === audio) setSpeakError(`Guardian's voice could not play: ${error}`);
              stop();
            });
        } catch (error) {
          setSpeakError(`Guardian's voice could not play: ${error}`);
          setSpeaking(false);
        }
      })
      .catch((error) => {
        if (epoch !== conversationEpochRef.current) return;
        setSpeakError(`Guardian could not speak this response: ${error}`);
      });
  };

  // Maximum push-to-talk recording length (EIP-ESR0047-001 Section 5.5 item
  // 9 / Implementation Requirement 4): a hard client-side cap, not merely a
  // UI suggestion - recording is force-stopped at this limit.
  const MAX_RECORDING_MS = 30000;

  const blobToBase64 = (blob) =>
    new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onloadend = () => {
        const dataUrl = reader.result;
        resolve(dataUrl.slice(dataUrl.indexOf(",") + 1));
      };
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(blob);
    });

  const handleStopRecording = () => {
    if (recordingTimeoutRef.current) {
      clearTimeout(recordingTimeoutRef.current);
      recordingTimeoutRef.current = null;
    }
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    }
    setIsRecording(false);
  };

  const handleStartRecording = async () => {
    setTranscribeError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      recordedChunksRef.current = [];

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) recordedChunksRef.current.push(event.data);
      };

      // A recording belongs to the profile that started it (WP4b): if the
      // profile changes before it ends, the microphone is still released but
      // the audio is dropped, never transcribed into the next person's screen.
      const epoch = conversationEpochRef.current;
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        const mimeType = recorder.mimeType || "audio/webm";
        const blob = new Blob(recordedChunksRef.current, { type: mimeType });
        recordedChunksRef.current = [];
        if (epoch !== conversationEpochRef.current) return;

        setTranscribing(true);
        blobToBase64(blob)
          .then((audioBase64) => invoke("transcribe_audio", { audioBase64, mimeType }))
          .then((result) => {
            if (epoch !== conversationEpochRef.current) return;
            if (result.status !== "transcribed") {
              setTranscribeError(result.message || "Guardian could not transcribe that.");
              return;
            }
            // Populated for the household member to review and send
            // themselves - never auto-submitted (EIP-ESR0047-001 Section
            // 5.5 item 10 / Section 8 exclusion 4).
            applyTranscript(result.text);
          })
          .catch((error) => {
            if (epoch !== conversationEpochRef.current) return;
            setTranscribeError(`Guardian could not transcribe that: ${error}`);
          })
          .finally(() => {
            setTranscribing(false);
          });
      };

      mediaRecorderRef.current = recorder;
      recorder.start();
      setIsRecording(true);
      recordingTimeoutRef.current = setTimeout(handleStopRecording, MAX_RECORDING_MS);
    } catch (error) {
      setTranscribeError(`Microphone unavailable: ${error}`);
    }
  };

  const applyTranscript = (text) => {
    setInputValue((current) => (current.trim().length > 0 ? `${current.trim()} ${text}` : text));
  };

  const handleToggleRecording = () => {
    if (isRecording) {
      handleStopRecording();
    } else {
      handleStartRecording();
    }
  };

  // A switch's reply carries the PIN notices for an Administrator signing in
  // (ESR-0061 WP6a); they are shown once, never kept on the profile.
  const applySelected = (selected) => {
    const { pinNotices: notices = [], ...profile } = selected;
    setActiveProfile(profile);
    setPinNotices(notices.length > 0 ? notices : null);
  };

  const handleCreateProfile = (displayName, role) => {
    setProfileError(null);
    // Only the household's first profile is created and signed in here. Every
    // later one is added by an Administrator, who stays signed in (switching into
    // a Child profile would lock them out of their own until the PIN).
    const isFirst = profiles.length === 0;

    invoke("create_profile", { displayName, role })
      .then((created) => {
        setProfiles((current) => [...current, created]);
        return isFirst ? invoke("select_profile", { profileId: created.id }) : null;
      })
      .then((selected) => {
        if (selected) applySelected(selected);
      })
      .catch((error) => {
        setProfileError(`Could not create profile: ${error}`);
      });
  };

  const handleSelectProfile = (profileId) => {
    setProfileError(null);
    const target = profiles.find((profile) => profile.id === profileId);

    // The backend says whether this switch needs the PIN; it still checks again
    // when the switch is made.
    invoke("profile_switch_requirements", { profileId })
      .then((needs) => {
        if (needs.pinRequired && target) {
          // When the PIN was last set and reset, shown on the prompt to anyone
          // (ESR-0063 WP2, EIP-ESR0063-002 P2).
          setPinPrompt({
            target,
            lockedForSeconds: needs.lockedForSeconds ?? 0,
            facts: {
              lastSetAt: needs.lastSetAt ?? null,
              lastResetAt: needs.lastResetAt ?? null,
              setAfterReset: Boolean(needs.setAfterReset),
            },
          });
          return null;
        }
        return invoke("select_profile", { profileId }).then(applySelected);
      })
      .catch((error) => {
        setProfileError(`Could not switch profile: ${error}`);
      });
  };

  // Agent Framework (EIP-ESR0050-001): task is a fixed, non-empty string -
  // GiaObservabilityAgent (the only registered agent) ignores it and always
  // returns the same real snapshot; no UI for arbitrary task/parameter input
  // is in this package's scope. A denied/unknown-agent/other non-success
  // status is a valid, honestly-reported AgentOutcome (not a transport
  // failure) and is shown via its own message, mirroring handleSpeak's
  // result.status !== "synthesized" check exactly.
  const handleInvokeAgent = (agentName) => {
    setAgentBusy(true);
    setAgentInvokeError(null);

    const epoch = conversationEpochRef.current;
    invoke("invoke_agent", { agent: agentName, task: "status" })
      .then((result) => {
        if (epoch !== conversationEpochRef.current) return;
        if (result.status === "denied" || result.status === "unknown_agent") {
          setAgentInvokeError(result.message || `Guardian could not run ${agentName}.`);
          setAgentResult(null);
          return;
        }
        setAgentResult({ agent: agentName, status: result.status, payload: result.payload ?? {} });
      })
      .catch((error) => {
        if (epoch !== conversationEpochRef.current) return;
        setAgentInvokeError(`Could not run ${agentName}: ${error}`);
      })
      .finally(() => {
        if (epoch === conversationEpochRef.current) setAgentBusy(false);
      });
  };

  // The presence Orb's state, from real events only (WP4b, src/orbState.js).
  const orbState = deriveOrbState({
    speaking,
    thinking: sending || escalating || transcribing,
    offline: isOffline({ platformState, platformError, lastTurnFailed }),
    listening: isRecording,
  });
  const lastLocalModel = [...messages].reverse().find((entry) => entry.source === "local" && entry.model)?.model ?? null;
  const orbText = orbReadout(orbState, {
    recording: isRecording,
    connecting: isConnecting({ platformState, platformError }),
    model: lastLocalModel,
    warming: Boolean(ollamaStatus?.warming),
  });

  const platformIndicator = derivePlatformIndicator(platformState, platformError);
  const role = activeProfile?.role ?? null;
  // Setup opens by itself when the list has loaded and is empty, and stays open
  // after the first profile is created so the later steps can follow.
  useEffect(() => {
    if (profilesLoaded && profiles.length === 0 && setupSession === null) setSetupSession("first");
  }, [profilesLoaded, profiles.length, setupSession]);
  const setupOpen = setupSession === "first" || setupSession === "again";
  const allowedViews = viewsForRole(role);
  // A view the role may not use is never shown, even if it was open when the
  // profile changed: the person lands on the conversation instead.
  const currentView = setupOpen ? "setup" : allowedViews.includes(view) ? view : "guardian";
  const capabilityRows = deriveCapabilityList({
    platformState,
    platformError,
    ollama: ollamaStatus,
    ollamaError: ollamaStatusError,
    claude: claudeStatus,
    agents,
    agentsError,
    memoryStatusError,
  });
  const availableRows = visibleToGuardianColumn(capabilityRows, {
    // A Child with consent (WP6c) may too: the server says so.
    mayAskClaude: canAskClaude(role) || Boolean(claudeStatus?.mayEscalate),
    seesMemory: allowedViews.includes("memory"),
  });

  return (
    <div className="app-shell">
      <TopBar
        platformChip={
          <>
            <StateDot state={platformIndicator.status} />
            <span>{platformIndicator.label}</span>
            <StatusBadge state={platformIndicator.status} />
          </>
        }
        profileSlot={
          activeProfile ? (
            <ProfileCard
              inTopBar
              summaryRef={profileSummaryRef}
              profiles={profiles}
              activeProfile={activeProfile}
              profileError={profileError}
              onCreateProfile={handleCreateProfile}
              onSelectProfile={handleSelectProfile}
            />
          ) : (
            <span className="local-ai-note">No profile selected</span>
          )
        }
      />
      <NavRail views={VIEWS.filter((entry) => allowedViews.includes(entry.id))} current={currentView} onSelect={setView} mentionClaude={canAskClaude(role) || Boolean(claudeStatus?.mayEscalate)} />
      <main className="app-main" aria-label="Guardian desktop experience">
        {!activeProfile && !setupOpen && lockNotice && (
          <div className="profile-banner">
            <p className="lock-notice" role="status">
              Signed out after {lockNotice} minutes without use. Choose a profile to continue.
            </p>
          </div>
        )}
        {!activeProfile && !setupOpen && (
          <div className="profile-banner">
            <ProfileCard
              profiles={profiles}
              activeProfile={activeProfile}
              profileError={profileError}
              onCreateProfile={handleCreateProfile}
              onSelectProfile={handleSelectProfile}
            />
          </div>
        )}

        {pinNotices && !setupOpen && (
          <div className="profile-banner">
            <PinNotices notices={pinNotices} onDismiss={() => setPinNotices(null)} />
          </div>
        )}

        {activeProfile?.role === CHECKER_ADMIN_ROLE &&
          checkerState(ollamaStatus?.classifier).problem &&
          !checkerWarningDismissed &&
          !setupOpen && (
            <div className="profile-banner">
              <section
                className="settings-card pin-notices"
                aria-labelledby="checker-warning-heading"
                role="region"
                data-testid="checker-warning"
              >
                <h2 id="checker-warning-heading">About the safety checker</h2>
                <p>{checkerState(ollamaStatus.classifier).text} You can see more under AI models.</p>
                <div className="settings-actions">
                  <button type="button" onClick={() => setCheckerWarningDismissed(true)}>
                    Dismiss
                  </button>
                </div>
              </section>
            </div>
          )}

        {unusualDataLocation && !dataNoticeDismissed && (
          <div className="profile-banner">
            <section
              className="settings-card pin-notices"
              aria-labelledby="data-location-heading"
              role="region"
              data-testid="data-location-notice"
            >
              <h2 id="data-location-heading">Where JARVIS keeps its information</h2>
              <p>
                JARVIS has been told to keep its information somewhere other than the usual place for this computer
                account. If nobody in your household set that up, ask whoever looks after this computer to check.
              </p>
              <div className="settings-actions">
                <button type="button" onClick={() => setDataNoticeDismissed(true)}>
                  Dismiss
                </button>
              </div>
            </section>
          </div>
        )}

        {currentView === "setup" && (
          <FirstRun
            activeProfile={activeProfile}
            profileError={profileError}
            onCreateProfile={handleCreateProfile}
            onFinish={() => {
              setSetupSession("closed");
              setView("guardian");
            }}
            pullProgress={pullProgress}
            pullFinished={pullFinished}
            useWhenDoneRef={useWhenDoneRef}
            onPullFinishedHandled={() => setPullFinished(null)}
            onKeyChanged={() => setClaudeStatusVersion((value) => value + 1)}
          />
        )}

        {currentView === "guardian" && (
          <section className="view guardian-view" aria-label="Guardian">
            <div className="guardian-presence">
              <PresenceOrb state={orbState} />
              <div className="orb-readout" role="status" aria-live="polite" data-orb-readout={orbState}>
                <span className="orb-state-label">{orbText.label}</span>
                <span className="orb-state-detail">{orbText.detail}</span>
              </div>
              <h1 id="command-heading" className="guardian-title">
                How can I help you today?
              </h1>
            </div>
            <div className="guardian-body">
              <div className="guardian-main">
            <ChildFirstUseGate active={role === "Child" && Boolean(activeProfile)} profileId={activeProfile?.id}>
            {role === "Child" && activeProfile && (
              <ChildAcknowledgementCard
                profileId={activeProfile.id}
                onAcknowledged={() => setClaudeStatusVersion((value) => value + 1)}
              />
            )}
            <CommandPanel
              maxChars={
                MODERATED_ROLES.includes(role) || (!activeProfile && profiles.length > 0)
                  ? MODERATED_MESSAGE_CHARS
                  : MAX_MESSAGE_CHARS
              }
              messages={messages}
              inputValue={inputValue}
              onInputChange={setInputValue}
              onSubmit={handleSubmit}
              sending={sending}
              sendError={sendError}
              onSpeak={handleSpeak}
              speakError={speakError}
              isRecording={isRecording}
              onToggleRecording={handleToggleRecording}
              transcribeError={transcribeError}
              transcriptionAvailable={Boolean(platformState?.transcriptionAvailable)}
              claudeStatus={claudeStatus}
              offer={offer}
              escalating={escalating}
              onAskClaude={(event) => {
                dialogOpenerRef.current = event?.currentTarget ?? null;
                handleAskClaude();
              }}
              onReviewOffer={(event) => {
                dialogOpenerRef.current = event?.currentTarget ?? null;
                setConfirmOpen(true);
              }}
            />
            {escalationError && (
              <p className="conversation-error" role="alert">
                {escalationError}
              </p>
            )}
            </ChildFirstUseGate>
              </div>
              <AvailableColumn rows={availableRows} />
            </div>
          </section>
        )}

        {currentView === "memory" && (
          <section className="view" aria-label="Memory">
            <div className="view-scroll" tabIndex={0}>
              <h1 className="view-heading">Memory</h1>
              <p className="view-lede">Notes kept on this computer. This version cannot save a new note from here.</p>
              <MemoryManagementPanel
                key={activeProfile?.id ?? "no-profile"}
                role={role}
                recordCount={memoryRecordCount}
                statusError={memoryStatusError}
                onStatusChange={refreshMemoryStatus}
              />
            </div>
          </section>
        )}

        {currentView === "knowledge" && (
          <section className="view" aria-label="Knowledge">
            <div className="view-scroll" tabIndex={0}>
              <h1 className="view-heading">Knowledge</h1>
              <p className="view-lede">The project&rsquo;s engineering knowledge graph, drawn from the repository on this computer.</p>
              <div className="knowledge-stage">
                <GuardianOrbit
                  knowledgeGraph={knowledgeGraph}
                  knowledgeGraphError={knowledgeGraphError}
                  activeClusters={activeClusters}
                />
              </div>
              <div className="view-grid">
                <KnowledgeMetricsPanel graph={knowledgeGraph} error={knowledgeGraphError} />
                <ActiveClustersPanel graph={knowledgeGraph} error={knowledgeGraphError} activeClusters={activeClusters} />
              </div>
            </div>
          </section>
        )}

        {currentView === "agents" && (
          <section className="view" aria-label="Agents">
            <div className="view-scroll" tabIndex={0}>
              <h1 className="view-heading">Agents</h1>
              <p className="view-lede">Helpers that do one job and report back. Each runs only when you ask.</p>
              <AgentFrameworkPanel
                agents={agents}
                agentsError={agentsError}
                agentBusy={agentBusy}
                agentResult={agentResult}
                agentInvokeError={agentInvokeError}
                onInvokeAgent={handleInvokeAgent}
              />
            </div>
          </section>
        )}

        {currentView === "models" && (
          <section className="view" aria-label="AI models">
            <div className="view-scroll" tabIndex={0}>
              <h1 className="view-heading">AI models</h1>
              <p className="view-lede">JARVIS answers on this computer first. Claude is used only when you ask.</p>
              <LocalAiPanel
                activeProfile={activeProfile}
                pullProgress={pullProgress}
                pullFinished={pullFinished}
                useWhenDoneRef={useWhenDoneRef}
                onPullFinishedHandled={() => setPullFinished(null)}
              />
              <VoicePanel activeProfile={activeProfile} voiceEvent={voiceEvent} />
            </div>
          </section>
        )}

        {currentView === "settings" && (
          <section className="view" aria-label="Settings">
            <div className="view-scroll" tabIndex={0}>
              <h1 className="view-heading">Settings</h1>
              <p className="view-lede">What an Administrator decides for the household, and what JARVIS does with your data.</p>
              <SettingsView
                role={role}
                unusualDataLocation={unusualDataLocation}
                onRunSetup={() => setSetupSession("again")}
                onKeyChanged={() => setClaudeStatusVersion((value) => value + 1)}
                profiles={profiles}
                activeProfile={activeProfile}
                onProfileAdded={(created) => setProfiles((current) => [...current, created])}
                onProfileErased={(erasedId) => {
                  setProfiles((current) => current.filter((entry) => entry.id !== erasedId));
                }}
                onProfileUpdated={(updated) => {
                  setProfiles((current) => current.map((entry) => (entry.id === updated.id ? updated : entry)));
                  setActiveProfile((current) => (current && current.id === updated.id ? updated : current));
                }}
              />
            </div>
          </section>
        )}

        {currentView === "system" && (
          <section className="view" aria-label="System">
            <div className="view-scroll" tabIndex={0}>
              <h1 className="view-heading">System</h1>
              <p className="view-lede">
                What is running, and what is ready to use.
                {appVersion ? ` JARVIS version ${appVersion}.` : ""} Times shown are local to this computer.
              </p>
              <div className="view-grid">
                <SystemHealthPanel
                  platformState={platformState}
                  platformError={platformError}
                  lastHeartbeatAt={lastHeartbeatAt}
                />
                <CapabilityPanel rows={capabilityRows} />
              </div>
            </div>
          </section>
        )}
      </main>
      {confirmOpen && offer && (
        <ClaudeConfirmDialog
          offer={offer}
          busy={escalating}
          returnFocusRef={dialogOpenerRef}
          onConfirm={handleConfirmEscalation}
          onCancel={() => setConfirmOpen(false)}
        />
      )}
      {pinPrompt && (
        <PinDialog
          target={pinPrompt.target}
          lockedForSeconds={pinPrompt.lockedForSeconds}
          facts={pinPrompt.facts}
          returnFocusRef={profileSummaryRef}
          onSignedIn={(selected) => {
            setPinPrompt(null);
            applySelected(selected);
          }}
          onCancel={() => setPinPrompt(null)}
        />
      )}
    </div>
  );
}
