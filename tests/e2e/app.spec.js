import { test, expect } from "@playwright/test";

// Mocks Tauri's IPC layer directly (window.__TAURI_INTERNALS__.invoke),
// matching this repository's own prior ad hoc verification approach
// (EBG-0072/EBG-0073) and the mechanism `@tauri-apps/api/core`'s invoke()
// actually calls under the hood (confirmed by direct source read,
// EIP-ESR0032-002). There is no live backend and no bundled Tauri binary
// in this test - it drives the Vite dev server's React app directly.
// Most tests are about a signed-in person; by WP4c a role decides which views
// exist, so the default profile is an Administrator. A test about having no
// profile passes `profiles: [], activeProfile: null`.
const DEFAULT_ADMIN = { id: "default-admin", displayName: "Robert", role: "Administrator", createdAt: "2026-07-31T00:00:00Z" };

async function mockTauriIpc(
  page,
  {
    speakResult,
    transcribeResult,
    transcriptionAvailable = false,
    profiles = [DEFAULT_ADMIN],
    activeProfile = DEFAULT_ADMIN,
    agents = [],
    invokeAgentResult,
    knowledgeGraphOverrides = {},
    memoryRecordCount = 0,
    dialogOpenResult = null,
    backupMemoryResult,
    restoreMemoryResult,
    memories = [],
    claude = null,
    ollama = {},
    // The presence Orb's inputs (WP4b): platform status overrides, a failing
    // turn, slow turns and transcriptions, and audio that will not play.
    orbMock = {},
    ollamaFails = false,
    // The Claude key store (WP5a): where a key comes from, whether the computer
    // has a secure store, and a save that fails.
    keyMock = {},
    // Household settings and note sharing (WP5b).
    settingsMock = {},
    // A profile's own data: export and erasure (WP5c).
    dataMock = {},
    // The Administrator PIN (WP6a): { set, pin, notices, lockSeconds }.
    pinMock = {},
    // Claude for a Child (WP6c): { [profileId]: { recorded, acknowledged, recordedBy } }.
    consentMock = {},
    // The Child's first-use explanation (WP6d): ids of Child profiles that have
    // not yet acknowledged it. Every other profile is treated as acknowledged.
    disclosureMock = [],
    // The safety summary (WP6d): { [profileId]: [{ day, category, direction, count }] }.
    safetyMock = {},
    // Voice setup (ESR-0062 WP3): { models: { [key]: { state, fromEnvironment } } }.
    voiceMock = {},
  } = {},
) {
  await page.addInitScript(
    ({
      platformStatus,
      knowledgeGraph,
      speakResult,
      transcribeResult,
      transcriptionAvailable,
      profiles,
      activeProfile,
      agents,
      invokeAgentResult,
      memoryRecordCount,
      dialogOpenResult,
      backupMemoryResult,
      restoreMemoryResult,
      memories,
      claude,
      ollama,
      orbMock,
      ollamaFails,
      keyMock,
      settingsMock,
      dataMock,
      pinMock,
      consentMock,
      disclosureMock,
      safetyMock,
      voiceMock,
    }) => {
      // Voice Faculty Increment B (EIP-ESR0047-001): navigator.mediaDevices
      // and MediaRecorder are real browser APIs the app calls directly,
      // before ever reaching the mocked Tauri invoke() below - stubbed here
      // so the mic button's full click-to-populated-composer path can be
      // exercised without real microphone hardware, matching Increment A's
      // own disclosed real-audio-hardware e2e limitation.
      class FakeMediaRecorder {
        constructor() {
          this.state = "inactive";
          this.mimeType = "audio/webm";
          this.ondataavailable = null;
          this.onstop = null;
        }

        start() {
          this.state = "recording";
        }

        stop() {
          this.state = "inactive";
          if (this.ondataavailable) {
            this.ondataavailable({ data: new Blob(["fake-audio-bytes"], { type: this.mimeType }) });
          }
          if (this.onstop) this.onstop();
        }
      }

      window.MediaRecorder = FakeMediaRecorder;
      // Reply audio (WP4b): the app records play, end and error of the audio it
      // plays. A test drives those with window.__audios[n].onended() and so on.
      window.__audios = [];
      class FakeAudio {
        constructor(src) {
          this.src = src;
          this.onended = null;
          this.onerror = null;
          window.__audios.push(this);
        }

        play() {
          return orbMock.playRejects ? Promise.reject(new Error("blocked")) : Promise.resolve();
        }

        pause() {}
      }
      window.Audio = FakeAudio;
      if (!window.navigator.mediaDevices) window.navigator.mediaDevices = {};
      window.navigator.mediaDevices.getUserMedia = () =>
        Promise.resolve({
          getTracks: () => [
            {
              stop: () => {
                window.__trackStops = (window.__trackStops || 0) + 1;
              },
            },
          ],
        });
      // Stateful, in-page mock (EIP-ESR0046-001): list_profiles/active_profile
      // read this state, create_profile/select_profile mutate it - a real
      // Tauri backend behaves the same way, just persisted to SQLite instead
      // of an in-memory closure.
      const state = {
        profiles: [...profiles],
        active: activeProfile,
        memoryRecordCount: memories.length || memoryRecordCount,
        memories: [...memories],
      };
      let nextId = state.profiles.length + 1;

      // Backend notifications (ESR-0061 WP4a): Tauri's listen() registers a
      // callback through transformCallback and the event plugin. Mirrored here,
      // so a test can push a notification with window.__emit(event, payload), as the
      // backend does on "jarvis://notification" -
      // and so the app's real listener is exercised instead of failing quietly.
      window.__callbacks = {};
      window.__listeners = [];
      window.__emit = (event, payload) => {
        window.__listeners
          .filter((entry) => entry.event === event)
          .forEach((entry) => window.__callbacks[entry.handler]?.({ event, id: entry.id, payload }));
      };
      // The backend signing an idle Adult or Administrator out (ESR-0062 WP2):
      // its stored session is cleared; `notify` also sends profile.locked.
      window.__lockSession = (notify) => {
        state.active = null;
        if (notify) window.__emit("jarvis://notification", { method: "profile.locked", params: { reason: "idle", minutes: 15 } });
      };
      window.__TAURI_EVENT_PLUGIN_INTERNALS__ = { unregisterListener: () => {} };
      window.__TAURI_INTERNALS__ = {
        transformCallback: (callback) => {
          const id = Math.floor(Math.random() * 1e9);
          window.__callbacks[id] = callback;
          return id;
        },
        unregisterCallback: (id) => {
          delete window.__callbacks[id];
        },
        invoke: (cmd, args) => {
          if (cmd === "plugin:event|listen") {
            const id = window.__listeners.length + 1;
            window.__listeners.push({ event: args.event, handler: args.handler, id });
            return Promise.resolve(id);
          }
          if (cmd === "plugin:event|unlisten") return Promise.resolve(null);
          if (cmd === "platform_status") {
            // __platformOverride: what a voice coming on changes (ESR-0062 WP3).
            return Promise.resolve({
              ...platformStatus,
              transcriptionAvailable,
              ...(orbMock.platform || {}),
              ...(window.__platformOverride || {}),
            });
          }
          if (cmd === "knowledge_graph") return Promise.resolve(knowledgeGraph);
          // Asking Claude (ESR-0061 WP3b): `claude` is null for a machine with no
          // key (provider_status fails, so the controls stay hidden). Otherwise
          // it describes what the backend would report; every escalate call is
          // recorded so a test can prove nothing was sent without a confirm.
          window.__escalateCalls = window.__escalateCalls || [];
          const claudeAllowance = {
            month: "2026-10",
            capUsd: 37.5,
            spentUsd: 1.25,
            remainingUsd: 36.25,
            capGbp: 30,
            remainingGbp: 29,
            requests: 3,
            warning: Boolean(claude && claude.warning),
            capReached: false,
          };
          const claudeOffer = (reason, message) => ({
            offered: true,
            reason,
            token: `token-${window.__escalateCalls.length + 1}`,
            expiresInSeconds: 600,
            model: "claude-sonnet-5-5",
            sendsMemory: Boolean(claude && claude.sendsMemory) && !(state.active && state.active.role === "Child"),
            child: Boolean(state.active && state.active.role === "Child"),
            allowance: claudeAllowance,
            message,
          });
          // Claude for a Child (WP6c), as the backend: recorded by an
          // Administrator, acknowledged by the child, both needed.
          const consentState = (window.__consentState = window.__consentState || {
            byId: JSON.parse(JSON.stringify(consentMock)),
            calls: [],
          });
          const consentStatus = (id) => {
            const entry = consentState.byId[id] || {};
            const recorded = Boolean(entry.recorded);
            const acknowledged = recorded && Boolean(entry.acknowledged);
            return {
              profileId: id,
              recorded,
              recordedAt: recorded ? "2026-11-07T15:00:00+00:00" : null,
              recordedBy: recorded ? entry.recordedBy || "Robert" : null,
              acknowledged,
              acknowledgedAt: acknowledged ? "2026-11-07T15:05:00+00:00" : null,
              allowed: acknowledged,
            };
          };
          // Local AI setup (ESR-0061 WP3c). The default is a healthy machine with
          // the recommended model in use, so other tests see a quiet panel.
          window.__ollamaCalls = window.__ollamaCalls || [];
          const model = (tag, label, installed, downloadGb = 3.3) => ({
            tag,
            label,
            downloadGb,
            note: `${label} note.`,
            installed,
          });
          const ollamaState = (window.__ollamaState = window.__ollamaState || {
            status: {
              installed: true,
              running: true,
              version: "0.35.0",
              endpoint: "http://localhost:11434",
              models: ["qwen3.5:4b"],
              activeModel: "qwen3.5:4b",
              activeModelInstalled: true,
              modelSource: "default",
              pull: { active: false, model: null, completed: 0, total: 0, status: "idle" },
              ...(ollama.status || {}),
            },
            recommendation: {
              hardware: { system: "Windows", ramGb: 31.9, gpuGb: 8, unifiedMemory: false, freeDiskGb: 25 },
              primary: model("qwen3.5:4b", "Qwen3.5 4B (balanced)", true),
              fallback: model("qwen3.5:2b", "Qwen3.5 2B (light)", false, 2.7),
              reason: "Chosen for this computer's graphics card (8 GB).",
              belowMinimum: false,
              needsDiskGb: 4,
              diskOk: true,
              models: [],
              ...(ollama.recommendation || {}),
            },
          });
          // Copies, as a real IPC reply would be: React ignores a state update that is the same object.
          if (cmd === "ollama_status" && ollamaFails) return Promise.reject(new Error("ollama status unavailable"));
          if (cmd === "ollama_status") return Promise.resolve(structuredClone(ollamaState.status));
          if (cmd === "plugin:app|version") return Promise.resolve("0.1.0");
          // A profile's own data (WP5c): the mock applies the backend's rules, so
          // the screen is tested against them and not only against itself.
          window.__dataCalls = window.__dataCalls || [];
          if (cmd === "export_profile") {
            window.__dataCalls.push(["export", args.profileId, args.directory]);
            if (dataMock.failExport) return Promise.reject(new Error("ValueError: The export could not be written."));
            const viewer = state.active;
            if (!viewer || !["Administrator", "Adult"].includes(viewer.role)) {
              return Promise.reject(new Error("PermissionError: Ask an Administrator to export this profile."));
            }
            if (viewer.role === "Adult" && viewer.id !== args.profileId) {
              return Promise.reject(new Error("PermissionError: An Adult profile can export only its own data."));
            }
            return Promise.resolve({
              markdownPath: `${args.directory}\\jarvis-profile-export-20261015-120000.md`,
              jsonPath: `${args.directory}\\jarvis-profile-export-20261015-120000.json`,
              noteCount: dataMock.noteCount ?? 2,
            });
          }
          if (cmd === "erase_profile") {
            window.__dataCalls.push(["erase", args.profileId, args.confirmName]);
            if (dataMock.failErase) return Promise.reject(new Error("ValueError: This profile could not be erased."));
            if (!state.active || state.active.role !== "Administrator") {
              return Promise.reject(new Error("PermissionError: Only an Administrator profile can erase a profile."));
            }
            const target = state.profiles.find((profile) => profile.id === args.profileId);
            if (!target) return Promise.reject(new Error("ValueError: No such profile."));
            if (target.id === state.active.id) {
              return Promise.reject(new Error("ValueError: Switch to another profile first."));
            }
            if (args.confirmName.trim() !== target.displayName) {
              return Promise.reject(new Error("ValueError: The name typed does not match this profile, so nothing was erased."));
            }
            state.profiles = state.profiles.filter((profile) => profile.id !== target.id);
            return Promise.resolve({ erased: true, notesRemoved: dataMock.noteCount ?? 2, proposalsDiscarded: 0 });
          }
          // Household settings and per-profile note sharing (WP5b).
          window.__settingsCalls = window.__settingsCalls || [];
          const settingsState = (window.__settingsState = window.__settingsState || {
            auditRetentionDays: settingsMock.days || 90,
            lastPrune: null,
          });
          const settingsPayload = () => ({
            auditRetentionDays: settingsState.auditRetentionDays,
            allowedRetentionDays: [30, 90, 365],
            lastPrune: settingsState.lastPrune,
          });
          const requireAdmin = () =>
            !state.active || state.active.role !== "Administrator"
              ? Promise.reject(new Error("PermissionError: Only an Administrator profile can change household settings."))
              : null;
          if (cmd === "get_settings") return requireAdmin() || Promise.resolve(settingsPayload());
          if (cmd === "set_retention_days") {
            window.__settingsCalls.push(["retention", args.days]);
            if (settingsMock.failSet) return Promise.reject(new Error("ValueError: Could not save the setting."));
            const denied = requireAdmin();
            if (denied) return denied;
            settingsState.auditRetentionDays = args.days;
            settingsState.lastPrune = { removed: settingsMock.removed || 0, kept: 5, unreadableKept: 0 };
            return Promise.resolve(settingsPayload());
          }
          if (cmd === "set_profile_cloud_memory") {
            window.__settingsCalls.push(["share", args.profileId, args.enabled]);
            if (settingsMock.failShare) {
              return Promise.reject(new Error("ValueError: A Child profile cannot share memory with the cloud service."));
            }
            const target = state.profiles.find((profile) => profile.id === args.profileId);
            if (!target) return Promise.reject(new Error("ValueError: no such profile"));
            target.shareMemoryWithCloud = args.enabled;
            if (state.active && state.active.id === target.id) state.active = { ...state.active, shareMemoryWithCloud: args.enabled };
            return Promise.resolve({ ...target });
          }
          // The Claude key (WP5a): the mock keeps a source flag, never the key
          // itself, and records what the app sent so a test can assert on it.
          window.__keyCalls = window.__keyCalls || [];
          const keyState = (window.__keyState = window.__keyState || {
            source: keyMock.source || "none",
            storeAvailable: keyMock.storeAvailable !== false,
          });
          const keyStatus = () => ({
            configured: keyState.source !== "none",
            source: keyState.source,
            storeAvailable: keyState.storeAvailable,
          });
          if (cmd === "claude_key_status") {
            if (!state.active || state.active.role !== "Administrator") {
              return Promise.reject(new Error("PermissionError: Only an Administrator profile can change the Claude key."));
            }
            return Promise.resolve(keyStatus());
          }
          if (cmd === "set_claude_key") {
            window.__keyCalls.push(["set", args.key.length]);
            if (keyMock.failSet) {
              return Promise.reject(new Error("ValueError: The key could not be saved to this computer's credential store."));
            }
            if (!/^sk-ant-[A-Za-z0-9_-]{16,}$/.test(args.key)) {
              return Promise.reject(
                new Error("ValueError: That does not look like a Claude API key. Copy it again from the Claude Console."),
              );
            }
            if (keyState.source !== "environment") keyState.source = "store";
            return Promise.resolve(keyStatus());
          }
          if (cmd === "remove_claude_key") {
            window.__keyCalls.push(["remove"]);
            if (keyState.source === "store") keyState.source = keyMock.envAlso ? "environment" : "none";
            return Promise.resolve(keyStatus());
          }
          if (cmd === "test_claude_key") {
            window.__keyCalls.push(["test"]);
            return Promise.resolve(
              keyMock.testFails ? { ok: false, failure: "failed" } : { ok: true, failure: null, allowance: null },
            );
          }
          if (cmd === "ollama_recommendation") {
            const advice = ollama.classifier ? { ...ollamaState.recommendation, classifier: ollama.classifier } : ollamaState.recommendation;
            return Promise.resolve(structuredClone(advice));
          }
          if (cmd === "ollama_pull") {
            window.__ollamaCalls.push(["pull", args.model]);
            ollamaState.status.pull = { active: true, model: args.model, completed: 0, total: 100, status: "starting" };
            return Promise.resolve({ started: true, model: args.model });
          }
          if (cmd === "ollama_cancel_pull") {
            window.__ollamaCalls.push(["cancel"]);
            ollamaState.status.pull = { active: false, model: null, completed: 0, total: 0, status: "cancelled" };
            return Promise.resolve({ cancelled: true });
          }
          if (cmd === "ollama_use_model") {
            window.__ollamaCalls.push(["use", args.model]);
            ollamaState.status.activeModel = args.model;
            return Promise.resolve({ activeModel: args.model, modelSource: "saved" });
          }
          if (cmd === "open_ollama_download_page") {
            window.__ollamaCalls.push(["open-download-page"]);
            return Promise.resolve(null);
          }
          if (cmd === "provider_status") {
            if (!claude) return Promise.reject(new Error("provider.status unavailable"));
            return Promise.resolve({
              claude: {
                // `followsKey`: as the backend, configured only while a key is set.
                configured: !claude.followsKey || keyState.source !== "none",
                model: "claude-sonnet-5-5",
                // As the backend: only an Administrator or an Adult may ask Claude.
                mayEscalate:
                  claude.mayEscalate !== false &&
                  (!claude.followsKey || keyState.source !== "none") &&
                  (!state.active ||
                    ["Administrator", "Adult"].includes(state.active.role) ||
                    (state.active.role === "Child" && consentStatus(state.active.id).allowed)),
                allowance: claudeAllowance,
              },
            });
          }
          if (cmd === "offer_escalation") return Promise.resolve(claudeOffer("requested", args.message));
          if (cmd === "consent_status") {
            const child = state.active && state.active.role === "Child";
            if (child && (args.profileId === undefined || args.profileId === state.active.id)) {
              return Promise.resolve(consentStatus(state.active.id));
            }
            if (!state.active || state.active.role !== "Administrator") {
              return Promise.reject(new Error("PermissionError: Only an Administrator profile can see this."));
            }
            return Promise.resolve(consentStatus(args.profileId));
          }
          if (cmd === "record_consent" || cmd === "revoke_consent") {
            consentState.calls.push([cmd, args.profileId]);
            if (!state.active || state.active.role !== "Administrator") {
              return Promise.reject(new Error("PermissionError: Only an Administrator profile can do this."));
            }
            if (cmd === "record_consent" && !(window.__pinState && window.__pinState.set) && !pinMock.set) {
              return Promise.reject(
                new Error("ValueError: Set the Administrator PIN first: without it, a child could switch profiles and allow this themselves."),
              );
            }
            consentState.byId[args.profileId] =
              cmd === "record_consent"
                ? { ...(consentState.byId[args.profileId] || {}), recorded: true, recordedBy: state.active.displayName }
                : {};
            return Promise.resolve(consentStatus(args.profileId));
          }
          if (cmd === "acknowledge_consent") {
            consentState.calls.push([cmd]);
            const entry = state.active && consentState.byId[state.active.id];
            if (!state.active || state.active.role !== "Child" || !entry || !entry.recorded) {
              return Promise.reject(new Error("ValueError: Nobody has allowed this profile to ask Claude."));
            }
            entry.acknowledged = true;
            return Promise.resolve(consentStatus(state.active.id));
          }
          // The Child's first-use explanation (WP6d, D1), as the backend.
          const disclosureState = (window.__disclosureState = window.__disclosureState || {
            pending: [...disclosureMock],
            calls: [],
          });
          if (cmd === "disclosure_status") {
            const child = state.active && state.active.role === "Child";
            const required = Boolean(child && disclosureState.pending.includes(state.active.id));
            return Promise.resolve({ required, acknowledged: Boolean(child && !required), acknowledgedAt: null });
          }
          if (cmd === "acknowledge_disclosure") {
            disclosureState.calls.push(state.active && state.active.id);
            if (!state.active || state.active.role !== "Child") {
              return Promise.reject(new Error("PermissionError: Only a Child profile acknowledges this, for itself."));
            }
            disclosureState.pending = disclosureState.pending.filter((id) => id !== state.active.id);
            return Promise.resolve({ required: false, acknowledged: true, acknowledgedAt: "2026-11-07T19:00:00+00:00" });
          }
          if (cmd === "safety_summary") {
            if (!state.active || state.active.role !== "Administrator") {
              return Promise.reject(new Error("PermissionError: Only an Administrator profile can see this."));
            }
            return Promise.resolve({
              profiles: state.profiles
                .filter((profile) => ["Child", "Guest"].includes(profile.role))
                .map((profile) => ({
                  profileId: profile.id,
                  displayName: profile.displayName,
                  role: profile.role,
                  events: safetyMock[profile.id] || [],
                })),
            });
          }
          if (cmd === "escalate_message") {
            window.__escalateCalls.push(args.token);
            if (claude && claude.escalateError) return Promise.reject(new Error(claude.escalateError));
            return Promise.resolve({
              message: "Claude says: a considered answer.",
              provider: "anthropic",
              answeredBy: "claude",
              failure: null,
              allowance: { ...claudeAllowance, spentUsd: 1.254, remainingUsd: 36.246, requests: 4 },
            });
          }
          if (cmd === "send_message") {
            const message = args && args.message ? args.message : "";
            const escalation =
              claude && claude.offerReason
                ? claudeOffer(claude.offerReason, message)
                : { offered: false, reason: null, token: null };
            window.__sendCount = (window.__sendCount || 0) + 1;
            const failing = orbMock.sendFails || window.__sendCount <= (orbMock.failFirst || 0);
            const reply = failing
              ? { message: "Guardian could not reach an AI provider.", provider: "sentinel-gated", answered: false, model: null }
              : orbMock.blocked
                ? // A turn moderation blocked (WP6b): a fixed reply, not a model answer, no offer.
                  { message: orbMock.blocked, provider: "guardian-moderation", answered: false, model: null, blocked: true }
                : { message: `local-echo: ${message}`, provider: "local-echo", answered: true, model: "qwen3.5:4b" };
            if (orbMock.holdSend) {
              // Held until the test releases it, so a slow runner cannot let the answer arrive early.
              return new Promise((resolve) => {
                window.__releaseSend = () => resolve({ ...reply, escalation });
              });
            }
            return Promise.resolve({ ...reply, escalation });
          }
          if (cmd === "speak_message") {
            if (orbMock.holdSpeak) {
              return new Promise((resolve) => {
                window.__releaseSpeak = () => resolve(speakResult);
              });
            }
            return Promise.resolve(
              speakResult || { status: "not_connected", message: "Guardian has no speech synthesis provider connected." },
            );
          }
          if (cmd === "transcribe_audio") {
            window.__transcribeCalls = (window.__transcribeCalls || 0) + 1;
            if (orbMock.transcribeDelayMs) {
              return new Promise((resolve) =>
                setTimeout(() => resolve({ status: "transcribed", text: "spoken words", message: null }), orbMock.transcribeDelayMs),
              );
            }
            return Promise.resolve(
              transcribeResult || {
                status: "not_connected",
                text: null,
                message: "Guardian has no speech transcription provider connected.",
              },
            );
          }
          if (cmd === "list_profiles") return Promise.resolve({ profiles: [...state.profiles] });
          if (cmd === "active_profile") return Promise.resolve({ profile: state.active });
          // The Administrator PIN (WP6a), mirroring the backend's rules: the
          // elevation rule, profile creation, the lock-out after 5 wrong tries,
          // and the notices an Administrator signing in is shown once.
          const pinState = (window.__pinState = window.__pinState || {
            set: Boolean(pinMock.set),
            pin: pinMock.pin || "246810",
            failed: 0,
            lockedUntil: 0,
            lockSeconds: pinMock.lockSeconds || 30,
            notices: pinMock.notices ? [...pinMock.notices] : [],
            calls: [],
          });
          const lockedFor = () => Math.max(0, Math.ceil((pinState.lockedUntil - Date.now()) / 1000));
          const pinStatus = () => ({
            set: pinState.set,
            locked: lockedFor() > 0,
            lockedForSeconds: lockedFor(),
            // When the PIN was last set and reset (ESR-0063 WP2, P2).
            lastSetAt: pinMock.lastSetAt ?? null,
            lastResetAt: pinMock.lastResetAt ?? null,
            setAfterReset: Boolean(pinMock.setAfterReset),
          });
          const lockedRoles = ["Child", "Guest"];
          const needsPin = (from, to) => {
            if (from && from.id === to.id) return false;
            if (!from || lockedRoles.includes(from.role)) return !lockedRoles.includes(to.role);
            return to.role === "Administrator" && from.role !== "Administrator";
          };
          const checkPin = (typed) => {
            if (lockedFor() > 0) {
              return Promise.reject(new Error(`PermissionError: Too many wrong tries. Try again in ${lockedFor()} seconds.`));
            }
            if (typed === pinState.pin) {
              pinState.failed = 0;
              return null;
            }
            pinState.failed += 1;
            if (pinState.failed % 5 === 0) {
              pinState.lockedUntil = Date.now() + pinState.lockSeconds * 1000;
              return Promise.reject(
                new Error(`PermissionError: That PIN is not right. Too many wrong tries: try again in ${pinState.lockSeconds} seconds.`),
              );
            }
            return Promise.reject(new Error("PermissionError: That PIN is not right. Try again."));
          };
          if (cmd === "pin_status") return Promise.resolve(pinStatus());
          if (cmd === "take_pin_notices") {
            if (!state.active || state.active.role !== "Administrator") {
              return Promise.reject(new Error("PermissionError: Only an Administrator can read the PIN notices."));
            }
            return Promise.resolve({ pinNotices: pinState.notices.splice(0) });
          }
          if (cmd === "pin_history") {
            // The PIN history (ESR-0063 WP2, P4): Administrator only.
            if (!state.active || state.active.role !== "Administrator") {
              return Promise.reject(new Error("PermissionError: Only an Administrator can see the PIN history."));
            }
            return Promise.resolve({ entries: pinMock.history || [], recentResetAt: pinMock.recentResetAt ?? null });
          }
          if (cmd === "set_pin") {
            pinState.calls.push("set");
            if (!state.active || state.active.role !== "Administrator") {
              return Promise.reject(new Error("PermissionError: Only an Administrator can set the PIN."));
            }
            if (pinState.set) return Promise.reject(new Error("ValueError: A PIN is already set. Change it with the current PIN."));
            if (!/^[0-9]{6,12}$/.test(args.pin || "")) return Promise.reject(new Error("ValueError: The PIN must be 6 to 12 digits."));
            pinState.set = true;
            pinState.pin = args.pin;
            return Promise.resolve(pinStatus());
          }
          if (cmd === "change_pin") {
            pinState.calls.push("change");
            const refused = checkPin(args.currentPin);
            if (refused) return refused;
            pinState.pin = args.newPin;
            return Promise.resolve(pinStatus());
          }
          if (cmd === "profile_switch_requirements") {
            const target = state.profiles.find((profile) => profile.id === args.profileId);
            if (!target) return Promise.reject(new Error("ValueError: No such profile."));
            return Promise.resolve({ pinRequired: pinState.set && needsPin(state.active, target), ...pinStatus() });
          }
          if (cmd === "create_profile") {
            if (state.profiles.length > 0) {
              if (!state.active || state.active.role !== "Administrator") {
                return Promise.reject(new Error("PermissionError: Only an Administrator can add a profile."));
              }
              if (!pinState.set) return Promise.reject(new Error("PermissionError: Set an Administrator PIN before adding profiles."));
            }
            const created = {
              id: `profile-${nextId++}`,
              displayName: args.displayName,
              role: args.role,
              createdAt: new Date().toISOString(),
            };
            state.profiles.push(created);
            return Promise.resolve(created);
          }
          if (cmd === "select_profile") {
            const selected = state.profiles.find((profile) => profile.id === args.profileId);
            if (!selected) return Promise.reject(new Error(`No such profile: ${args.profileId}`));
            pinState.calls.push(args.pin === undefined ? "select" : "select-with-pin");
            if (pinState.set && needsPin(state.active, selected)) {
              if (args.pin === undefined) {
                return Promise.reject(new Error("PermissionError: The Administrator PIN is needed to switch to this profile."));
              }
              const refused = checkPin(args.pin);
              if (refused) return refused;
            }
            state.active = selected;
            const pinNotices = selected.role === "Administrator" ? pinState.notices.splice(0) : [];
            return Promise.resolve({ ...selected, pinNotices });
          }
          if (cmd === "list_agents") return Promise.resolve({ agents });
          if (cmd === "invoke_agent") {
            return Promise.resolve(
              invokeAgentResult || {
                status: "reported",
                message: null,
                payload: { cpuPercent: "12.5", memoryPercent: "40.0" },
              },
            );
          }
          if (cmd === "memory_status") return Promise.resolve({ recordCount: state.memoryRecordCount });
          // The idle lock (ESR-0062 WP2): each report and check is recorded, and
          // a test can sign the session out as the backend would (__lockSession).
          if (cmd === "session_activity" || cmd === "session_idle_check") {
            window.__sessionCalls = window.__sessionCalls || [];
            window.__sessionCalls.push(cmd);
            return Promise.resolve({ activeProfileId: state.active ? state.active.id : null, idleLockMinutes: 15 });
          }
          // EBG-0145 (ESR-0059 WP10): list and revoke, mirroring the real
          // backend - an unknown id is an error, not a silent success.
          if (cmd === "list_memory") return Promise.resolve({ records: state.memories });
          if (cmd === "delete_memory") {
            const before = state.memories.length;
            state.memories = state.memories.filter((record) => record.id !== args.recordId);
            if (state.memories.length === before) {
              return Promise.reject(new Error(`KeyError: No stored memory found for id: '${args.recordId}'.`));
            }
            state.memoryRecordCount = state.memories.length;
            return Promise.resolve({ recordId: args.recordId, deleted: true });
          }
          if (cmd === "plugin:dialog|open") return Promise.resolve(dialogOpenResult);
          if (cmd === "backup_memory") {
            if (backupMemoryResult && backupMemoryResult.error) {
              return Promise.reject(new Error(backupMemoryResult.error));
            }
            return Promise.resolve(backupMemoryResult || { path: "C:\\fake\\personal_memory_backup_test.json" });
          }
          if (cmd === "restore_memory") {
            if (restoreMemoryResult && restoreMemoryResult.error) {
              return Promise.reject(new Error(restoreMemoryResult.error));
            }
            // A real backend refuses a non-empty store without
            // confirmOverwrite - mirrored here so the panel's own
            // detect-refusal-then-confirm flow has something genuine to
            // react to, not just a canned success.
            if (state.memoryRecordCount > 0 && !args.confirmOverwrite) {
              return Promise.reject(
                new Error(
                  "Store is not empty: restoring would overwrite existing data. " +
                    "Pass confirm_overwrite=True to proceed - recovery never runs silently.",
                ),
              );
            }
            const restoredCount = restoreMemoryResult?.recordCount ?? 1;
            state.memoryRecordCount = restoredCount;
            return Promise.resolve({ recordCount: restoredCount });
          }
          // Voice setup (ESR-0062 WP3), mirroring the backend: only an Adult or
          // Administrator may download, one download at a time.
          window.__voiceCalls = window.__voiceCalls || [];
          const voiceModels = voiceMock.models || {};
          const voiceState = (window.__voiceState = window.__voiceState || {
            models: [
              {
                key: "kokoro",
                label: "Speaking (Kokoro, British English)",
                purpose: "speaking",
                state: "missing",
                totalBytes: 353746785,
                fromEnvironment: false,
                ...(voiceModels.kokoro || {}),
              },
              {
                key: "whisper-base.en",
                label: "Listening (Whisper base.en)",
                purpose: "listening",
                state: "missing",
                totalBytes: 147769510,
                fromEnvironment: false,
                ...(voiceModels["whisper-base.en"] || {}),
              },
            ],
            download: { active: false, model: null, receivedBytes: 0, totalBytes: 0, outcome: null, message: null },
          });
          const mayManageVoice = () => ["Administrator", "Adult"].includes(state.active?.role);
          if (cmd === "voice_status") {
            return Promise.resolve({ ...structuredClone(voiceState), freeBytes: 10 ** 11, mayDownload: mayManageVoice() });
          }
          if (cmd === "voice_download") {
            if (!mayManageVoice()) {
              return Promise.reject(new Error("PermissionError: Only an Administrator or Adult profile can download a voice."));
            }
            window.__voiceCalls.push(["download", args.model]);
            const chosen = voiceState.models.find((entry) => entry.key === args.model);
            chosen.state = "downloading";
            voiceState.download = {
              active: true,
              model: args.model,
              receivedBytes: 0,
              totalBytes: chosen.totalBytes,
              outcome: null,
              message: null,
            };
            return Promise.resolve({ started: true, model: args.model });
          }
          if (cmd === "voice_cancel_download") {
            window.__voiceCalls.push(["cancel"]);
            voiceState.download = { ...voiceState.download, active: false, outcome: "cancelled" };
            voiceState.models.forEach((entry) => {
              if (entry.state === "downloading") entry.state = "missing";
            });
            return Promise.resolve({ cancelled: true });
          }
          return Promise.reject(new Error(`Unmocked Tauri command: ${cmd}`));
        },
      };
    },
    {
      platformStatus: {
        state: "Running",
        runtimeHealth: "Healthy",
        providerConnected: "Online",
        memoryConnected: "Online",
        providers: ["local-echo"],
        policyEngine: "TrustTierPolicy",
      },
      knowledgeGraph: {
        nodes: [
          { id: "n1", label: "Test Node 1" },
          { id: "n2", label: "Test Node 2" },
        ],
        edges: [{ source: "n1", target: "n2" }],
        active_clusters: [],
        ...knowledgeGraphOverrides,
      },
      speakResult,
      transcribeResult,
      transcriptionAvailable,
      profiles,
      activeProfile,
      agents,
      invokeAgentResult,
      memoryRecordCount,
      dialogOpenResult,
      backupMemoryResult,
      restoreMemoryResult,
      memories,
      claude,
      ollama,
      orbMock,
      ollamaFails,
      keyMock,
      settingsMock,
      dataMock,
      pinMock,
      consentMock,
      disclosureMock,
      safetyMock,
      voiceMock,
    },
  );
}

// The app is a shell of views (ESR-0061 WP4a): a panel is on screen only after
// its view is opened from the rail.
async function openView(page, name) {
  await page.getByRole("navigation", { name: "Views" }).getByRole("button", { name, exact: true }).click();
}

test("app launches and shows JARVIS branding with live system health", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await openView(page, "System");

  await expect(page.getByText("JARVIS", { exact: true })).toBeVisible();
  await expect(page.locator(".system-health-panel")).toContainText("Runtime: Running");
});

test("sending a message renders the mocked response in the conversation log", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");

  await page.getByPlaceholder("Ask Guardian anything...").fill("Hello Guardian");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(page.locator(".conversation-message.guardian")).toContainText(
    "local-echo: Hello Guardian",
  );
});

// EIP-ESR0044-001 (EBG-0114): the speak button is a new, additive affordance
// on an already-rendered Guardian message - these two tests cover the honest
// not_connected/error path (the real default on most machines, since
// JARVIS_PIPER_VOICE_PATH is unconfigured) and the synthesized/audio-playing
// path, matching guardian.speak's own two observable outcome shapes.
test("speak button shows an inline note when Guardian has no speech provider connected", async ({
  page,
}) => {
  await mockTauriIpc(page, {
    speakResult: { status: "not_connected", message: "Guardian has no speech synthesis provider connected." },
  });
  await page.goto("/");

  await page.getByPlaceholder("Ask Guardian anything...").fill("Hello Guardian");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".conversation-message.guardian")).toBeVisible();

  await page.getByRole("button", { name: "Speak this response" }).click();

  await expect(page.locator(".conversation-error")).toContainText(
    "Guardian has no speech synthesis provider connected.",
  );
});

test("speak button plays synthesized audio without showing an error note", async ({ page }) => {
  // A minimal, valid, silent WAV fixture (44-byte header, 0 data bytes) - real
  // enough for the browser's Audio element to decode without error, no real
  // Piper synthesis or audio hardware required for this wiring-level test.
  const silentWavBase64 = "UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=";

  await mockTauriIpc(page, {
    speakResult: { status: "synthesized", message: null, audio: silentWavBase64, mimeType: "audio/wav" },
  });
  await page.goto("/");

  await page.getByPlaceholder("Ask Guardian anything...").fill("Hello Guardian");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".conversation-message.guardian")).toBeVisible();

  await page.getByRole("button", { name: "Speak this response" }).click();

  await expect(page.locator(".conversation-error")).toHaveCount(0);
});

// EIP-ESR0047-001 (EBG-0117): the mic button is a new, additive affordance
// on the message composer - these tests cover guardian.transcribe's two
// observable outcome shapes, mirroring the speak button's own pattern, plus
// the capability-gating fix from session-wide WP6 (Engineering Reviewer
// finding): the button must not render - never mind activate a real
// microphone permission prompt - unless platform.status reports
// transcriptionAvailable. getUserMedia/MediaRecorder are stubbed in
// mockTauriIpc (no real microphone hardware, matching Increment A's own
// disclosed limitation).
test("mic button does not render when transcription is not available", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");

  await expect(page.getByPlaceholder("Ask Guardian anything...")).toBeVisible();
  await expect(page.getByRole("button", { name: "Speak a message" })).toHaveCount(0);
});

test("mic button shows an inline note when Guardian has no transcription provider connected", async ({
  page,
}) => {
  await mockTauriIpc(page, {
    transcriptionAvailable: true,
    transcribeResult: {
      status: "not_connected",
      text: null,
      message: "Guardian has no speech transcription provider connected.",
    },
  });
  await page.goto("/");

  await page.getByRole("button", { name: "Speak a message" }).click();
  await page.getByRole("button", { name: "Stop recording and transcribe" }).click();

  await expect(page.locator(".conversation-error")).toContainText(
    "Guardian has no speech transcription provider connected.",
  );
});

test("mic button populates the composer with the transcript without auto-sending", async ({
  page,
}) => {
  await mockTauriIpc(page, {
    transcriptionAvailable: true,
    transcribeResult: { status: "transcribed", text: "hello Guardian", message: null },
  });
  await page.goto("/");

  await page.getByRole("button", { name: "Speak a message" }).click();
  await page.getByRole("button", { name: "Stop recording and transcribe" }).click();

  await expect(page.getByPlaceholder("Ask Guardian anything...")).toHaveValue("hello Guardian");
  await expect(page.locator(".conversation-message.guardian")).toHaveCount(0);
  await expect(page.locator(".conversation-error")).toHaveCount(0);
});

// EIP-ESR0046-001 (EBG-0116): the profile card is a new, real affordance
// replacing the previously static "Robert / Signed in locally" placeholder -
// these two tests cover the two observable states guardian.speak's own tests
// already established the pattern for: no profile yet selected (create form),
// and an existing profile that can be switched away from (picker).
test("on a fresh install the first-run steps appear, and creating the first profile shows it as active", async ({
  page,
}) => {
  await mockTauriIpc(page, { profiles: [], activeProfile: null });
  await page.goto("/");

  await expect(page.getByRole("heading", { level: 1, name: "Set up JARVIS" })).toBeVisible();
  await expect(page.getByPlaceholder("Your name")).toBeVisible();
  // The first profile is an Administrator and is not offered as a choice.
  await expect(page.getByLabel("New profile household role")).toHaveCount(0);
  await expect(page.locator(".firstrun-card")).toContainText("Administrator");

  await page.getByPlaceholder("Your name").fill("Robert");
  await page.getByRole("button", { name: "Create profile" }).click();

  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Robert");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Administrator");
  await expect(page.getByPlaceholder("Your name")).toHaveCount(0);
});

test("selecting a profile from the picker switches the active profile", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [
      { id: "profile-1", displayName: "Robert", role: "Administrator", createdAt: "2026-07-31T00:00:00Z" },
      { id: "profile-2", displayName: "Alex", role: "Child", createdAt: "2026-07-31T00:00:00Z" },
    ],
    activeProfile: { id: "profile-1", displayName: "Robert", role: "Administrator", createdAt: "2026-07-31T00:00:00Z" },
  });
  await page.goto("/");

  const summary = page.getByRole("button", { name: "Switch Guardian profile" });
  await expect(summary).toContainText("Robert");

  await summary.click();
  await page.getByRole("button", { name: "Alex" }).click();

  await expect(summary).toContainText("Alex");
  await expect(summary).toContainText("Child");
});

// EIP-ESR0050-001 (EBG-0120): wires the ESR-0049 Agent Framework backend
// into the live UXP. These tests cover the four observable states -
// registered agent shown live in both the sidebar row and the panel,
// clicking "Run" rendering the real returned payload, and a denied/error
// outcome rendering inline rather than silently failing - mirroring the
// speak/transcribe buttons' own established outcome-status test pattern.
test("the Agents view shows no agents when none are registered", async ({
  page,
}) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await openView(page, "Agents");

  await expect(page.locator(".agent-framework-panel")).toContainText(
    "No specialist agents are registered.",
  );
});

test("the capability list and the Agents view both reflect a real registered agent", async ({ page }) => {
  await mockTauriIpc(page, { agents: ["gia-observability"] });
  await page.goto("/");
  await openView(page, "System");

  await expect(page.locator("[data-capability=agents]")).toContainText("gia-observability");

  await openView(page, "Agents");

  await expect(page.locator(".agent-framework-panel")).toContainText("gia-observability");
});

test("running an agent renders its real returned payload", async ({ page }) => {
  await mockTauriIpc(page, {
    agents: ["gia-observability"],
    invokeAgentResult: {
      status: "reported",
      message: null,
      payload: { cpuPercent: "12.5", memoryPercent: "40.0" },
    },
  });
  await page.goto("/");
  await openView(page, "Agents");

  await page.getByRole("button", { name: "Run gia-observability" }).click();

  await expect(page.locator(".agent-result-list")).toContainText("cpuPercent");
  await expect(page.locator(".agent-result-list")).toContainText("12.5");
});

test("a denied agent outcome renders inline rather than silently failing", async ({ page }) => {
  await mockTauriIpc(page, {
    agents: ["gia-observability"],
    invokeAgentResult: { status: "denied", message: "Guardian declined this request." },
  });
  await page.goto("/");
  await openView(page, "Agents");

  await page.getByRole("button", { name: "Run gia-observability" }).click();

  await expect(page.locator(".agent-framework-panel .conversation-error")).toContainText(
    "Guardian declined this request.",
  );
});

test("a cluster reported active by knowledge.graph's pull field renders as illuminated", async ({ page }) => {
  // EBG-0121 (Guardian Orb Phase 2): exercises the pull-interface seed path
  // (App.jsx's knowledge_graph mount-fetch handling) - the live
  // knowledge.cluster_activity push-notification path is not covered here,
  // since this suite has no existing mock for @tauri-apps/api/event's
  // listen() (system.heartbeat is likewise untested at this layer) -
  // disclosed rather than silently assumed covered.
  await mockTauriIpc(page, {
    knowledgeGraphOverrides: {
      nodes: [
        { id: "n1", label: "Test Node 1", cluster: "jarvis" },
        { id: "n2", label: "Test Node 2", cluster: "sentinel" },
      ],
      edges: [{ source: "n1", target: "n2" }],
      active_clusters: ["jarvis"],
    },
  });
  await page.goto("/");
  await openView(page, "Knowledge");

  const activeRow = page.locator(".cluster-row", { hasText: "jarvis" });
  const idleRow = page.locator(".cluster-row", { hasText: "sentinel" });

  await expect(activeRow).toHaveClass(/is-active/);
  await expect(idleRow).not.toHaveClass(/is-active/);
});

test("a cluster with no reported activity renders without the illumination class", async ({ page }) => {
  await mockTauriIpc(page, {
    knowledgeGraphOverrides: {
      nodes: [{ id: "n1", label: "Test Node 1", cluster: "jarvis" }],
      edges: [],
      active_clusters: [],
    },
  });
  await page.goto("/");
  await openView(page, "Knowledge");

  await expect(page.locator(".cluster-row", { hasText: "jarvis" })).not.toHaveClass(/is-active/);
});

// Memory Management UXP surface (EBG-0131, ESR-0058 WP6): the first frontend
// coverage of memory.backup/memory.restore, previously RPC-only.
test("memory management panel shows the real stored record count", async ({ page }) => {
  await mockTauriIpc(page, { memoryRecordCount: 3 });
  await page.goto("/");
  await openView(page, "Memory");

  await expect(page.locator(".memory-management-panel")).toContainText("Stored memories");
  await expect(page.locator(".memory-management-panel .metric-row")).toContainText("3");
});

test("backing up memory shows the real returned backup path", async ({ page }) => {
  await mockTauriIpc(page, {
    memoryRecordCount: 2,
    dialogOpenResult: "C:\\Users\\test\\Backups",
    backupMemoryResult: { path: "C:\\Users\\test\\Backups\\personal_memory_backup_20260916T120000000000Z.json" },
  });
  await page.goto("/");
  await openView(page, "Memory");

  await page.locator(".memory-management-panel").getByRole("button", { name: "Back Up..." }).click();

  await expect(page.locator(".memory-management-panel")).toContainText(
    "personal_memory_backup_20260916T120000000000Z.json",
  );
});

test("restoring into an empty store succeeds immediately without an overwrite prompt", async ({ page }) => {
  await mockTauriIpc(page, {
    memoryRecordCount: 0,
    dialogOpenResult: "C:\\Users\\test\\backup.json",
    restoreMemoryResult: { recordCount: 5 },
  });
  await page.goto("/");
  await openView(page, "Memory");

  await page.locator(".memory-management-panel").getByRole("button", { name: "Restore..." }).click();

  await expect(page.locator(".memory-management-panel")).toContainText("Restored 5 records.");
  await expect(page.locator(".memory-overwrite-confirm")).toHaveCount(0);
});

test("restoring into a non-empty store requires an explicit overwrite confirmation", async ({ page }) => {
  await mockTauriIpc(page, {
    memoryRecordCount: 4,
    dialogOpenResult: "C:\\Users\\test\\backup.json",
  });
  await page.goto("/");
  await openView(page, "Memory");

  await page.locator(".memory-management-panel").getByRole("button", { name: "Restore..." }).click();

  await expect(page.locator(".memory-overwrite-confirm")).toContainText("permanently overwrite 4 existing memories");

  await page.getByRole("button", { name: "Overwrite and Restore" }).click();

  await expect(page.locator(".memory-management-panel")).toContainText("Restored 1 record.");
  await expect(page.locator(".memory-overwrite-confirm")).toHaveCount(0);
});

test("cancelling the overwrite confirmation leaves stored memory untouched", async ({ page }) => {
  await mockTauriIpc(page, {
    memoryRecordCount: 4,
    dialogOpenResult: "C:\\Users\\test\\backup.json",
  });
  await page.goto("/");
  await openView(page, "Memory");

  await page.locator(".memory-management-panel").getByRole("button", { name: "Restore..." }).click();
  await expect(page.locator(".memory-overwrite-confirm")).toBeVisible();

  await page.getByRole("button", { name: "Cancel" }).click();

  await expect(page.locator(".memory-overwrite-confirm")).toHaveCount(0);
  await expect(page.locator(".memory-management-panel .metric-row")).toContainText("4");
});


const SAMPLE_MEMORIES = [
  { id: "m-1", content: "Robert prefers dark mode.", createdAt: "2026-09-01T10:00:00+00:00", consentDecisionId: "d-1" },
  { id: "m-2", content: "Tea, no sugar.", createdAt: "2026-09-02T10:00:00+00:00", consentDecisionId: "d-2" },
];

test("stored memory text is hidden until the list is explicitly opened", async ({ page }) => {
  await mockTauriIpc(page, { memories: SAMPLE_MEMORIES });
  await page.goto("/");
  await openView(page, "Memory");

  const panel = page.locator(".memory-management-panel");
  await expect(panel).toContainText("Stored memories");
  await expect(panel).not.toContainText("Robert prefers dark mode.");

  await panel.getByRole("button", { name: "Show memories" }).click();

  await expect(panel.getByRole("list", { name: "Stored memories" })).toContainText("Robert prefers dark mode.");
  await expect(panel.getByRole("list", { name: "Stored memories" })).toContainText("Tea, no sugar.");
});

test("deleting a memory needs confirmation, then removes it and updates the count", async ({ page }) => {
  await mockTauriIpc(page, { memories: SAMPLE_MEMORIES });
  await page.goto("/");
  await openView(page, "Memory");

  const panel = page.locator(".memory-management-panel");
  await panel.getByRole("button", { name: "Show memories" }).click();
  await panel.getByRole("button", { name: "Delete memory: Tea, no sugar." }).click();

  await expect(panel.locator(".memory-delete-confirm")).toContainText("This cannot be undone.");
  await panel.locator(".memory-delete-confirm").getByRole("button", { name: "Delete" }).click();

  const list = panel.getByRole("list", { name: "Stored memories" });
  await expect(list).not.toContainText("Tea, no sugar.");
  await expect(list).toContainText("Robert prefers dark mode.");
  await expect(panel.locator(".metric-row")).toContainText("1");
});

test("cancelling a delete leaves the memory in place", async ({ page }) => {
  await mockTauriIpc(page, { memories: SAMPLE_MEMORIES });
  await page.goto("/");
  await openView(page, "Memory");

  const panel = page.locator(".memory-management-panel");
  await panel.getByRole("button", { name: "Show memories" }).click();
  await panel.getByRole("button", { name: "Delete memory: Tea, no sugar." }).click();
  await panel.locator(".memory-delete-confirm").getByRole("button", { name: "Cancel" }).click();

  await expect(panel.locator(".memory-delete-confirm")).toHaveCount(0);
  await expect(panel.getByRole("list", { name: "Stored memories" })).toContainText("Tea, no sugar.");
  await expect(panel.locator(".metric-row")).toContainText("2");
});

// --- ESR-0061 WP3b (EIP-ESR0061-003 6.7): asking Claude -------------------------------------------------------------

async function sendMessage(page, text) {
  await page.getByPlaceholder("Ask Guardian anything...").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".conversation-message.guardian")).toHaveCount(1);
}

test("with no Claude key the Ask Claude controls are not shown at all", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await sendMessage(page, "hello");

  await expect(page.getByRole("button", { name: "Ask Claude about my last message" })).toHaveCount(0);
  await expect(page.locator(".escalation-bar")).toHaveCount(0);
});

test("a profile that may not ask Claude (a Child or Guest) sees no Claude controls", async ({ page }) => {
  await mockTauriIpc(page, { claude: { mayEscalate: false, offerReason: "local_unavailable" } });
  await page.goto("/");
  await sendMessage(page, "hello");

  await expect(page.locator(".escalation-bar")).toHaveCount(0);
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("Ask Claude is disabled until there is a message to ask about", async ({ page }) => {
  await mockTauriIpc(page, { claude: {} });
  await page.goto("/");

  await expect(page.getByRole("button", { name: "Ask Claude about my last message" })).toBeDisabled();
  await sendMessage(page, "hello");
  await expect(page.getByRole("button", { name: "Ask Claude about my last message" })).toBeEnabled();
});

test("an offer is shown after a local failure and sends nothing until it is confirmed", async ({ page }) => {
  await mockTauriIpc(page, { claude: { offerReason: "local_unavailable" } });
  await page.goto("/");
  await sendMessage(page, "what is the capital of Peru");

  await expect(page.locator(".escalation-offer")).toContainText("could not answer");
  await page.getByRole("button", { name: "Review and ask Claude" }).click();

  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Send this question to Claude?");
  await expect(dialog).toContainText("over the internet");
  await expect(dialog).toContainText("what is the capital of Peru");
  await expect(dialog).toContainText("This costs money");
  await expect(dialog).toContainText("£29.00");
  await expect(dialog).toContainText("Your saved memory notes will not be sent.");
  expect(await page.evaluate(() => window.__escalateCalls.length)).toBe(0);

  await dialog.getByRole("button", { name: "Cancel" }).click();

  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(await page.evaluate(() => window.__escalateCalls.length)).toBe(0);
  await expect(page.locator(".claude-badge")).toHaveCount(0);
});

test("confirming sends the offer's token once and labels the answer as Claude's", async ({ page }) => {
  await mockTauriIpc(page, { claude: { offerReason: "research_cue" } });
  await page.goto("/");
  await sendMessage(page, "research solar panels");

  await expect(page.locator(".escalation-offer")).toContainText("more thorough");
  await page.getByRole("button", { name: "Review and ask Claude" }).click();
  await page.getByRole("button", { name: "Send to Claude" }).click();

  const answer = page.locator(".conversation-message.guardian").last();
  await expect(answer).toContainText("Claude says: a considered answer.");
  await expect(answer.locator(".claude-badge")).toHaveText("Claude");
  await expect(page.locator(".claude-badge")).toHaveCount(1);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator(".escalation-offer")).toHaveCount(0);
  expect(await page.evaluate(() => window.__escalateCalls)).toEqual(["token-1"]);
});

test("the dialog says when saved memory notes will be sent and warns near the cap", async ({ page }) => {
  await mockTauriIpc(page, { claude: { offerReason: "local_unavailable", sendsMemory: true, warning: true } });
  await page.goto("/");
  await sendMessage(page, "hello");

  await page.getByRole("button", { name: "Review and ask Claude" }).click();

  await expect(page.getByRole("dialog")).toContainText("Your saved memory notes will also be sent.");
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText("80%");
});

test("Ask Claude opens the confirmation for the last message even after a good local answer", async ({ page }) => {
  await mockTauriIpc(page, { claude: {} });
  await page.goto("/");
  await sendMessage(page, "what is two plus two");
  await expect(page.locator(".escalation-offer")).toHaveCount(0);

  await page.getByRole("button", { name: "Ask Claude about my last message" }).click();

  await expect(page.getByRole("dialog")).toContainText("what is two plus two");
  expect(await page.evaluate(() => window.__escalateCalls.length)).toBe(0);
  await page.getByRole("button", { name: "Send to Claude" }).click();
  await expect(page.locator(".claude-badge")).toHaveCount(1);
  expect(await page.evaluate(() => window.__escalateCalls)).toEqual(["token-1"]);
});

test("a failed escalation is shown as an error and ends the offer", async ({ page }) => {
  await mockTauriIpc(page, {
    claude: { offerReason: "local_unavailable", escalateError: "ValueError: This offer has expired or was already used." },
  });
  await page.goto("/");
  await sendMessage(page, "hello");
  await page.getByRole("button", { name: "Review and ask Claude" }).click();

  await page.getByRole("button", { name: "Send to Claude" }).click();

  await expect(page.locator(".conversation-error")).toContainText("Claude did not respond");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator(".escalation-offer")).toHaveCount(0);
  await expect(page.locator(".claude-badge")).toHaveCount(0);
});

// --- ESR-0061 WP3c (EIP-ESR0061-003 6.9): local AI setup ------------------------------------------------------------

const notInstalled = {
  status: {
    installed: false,
    running: false,
    version: null,
    models: [],
    activeModelInstalled: false,
    install: {
      url: "https://ollama.com/download",
      installed: false,
      steps: ["Open the Ollama download page.", "Run the installer.", "Come back and press Check again."],
    },
  },
};

test("a healthy machine shows the running version, the active model and the recommendation in use", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await openView(page, "AI models");

  const panel = page.locator(".local-ai-panel");
  await expect(panel).toContainText("Ollama 0.35.0 is running");
  await expect(panel).toContainText("Active model: qwen3.5:4b");
  await expect(panel).toContainText("Chosen for this computer's graphics card (8 GB).");
  await expect(panel.getByRole("status").filter({ hasText: "In use" })).toBeVisible();
  await expect(panel.getByRole("alert")).toHaveCount(0);
});

test("with Ollama not installed the steps are shown and nothing is installed by JARVIS", async ({ page }) => {
  await mockTauriIpc(page, { ollama: notInstalled });
  await page.goto("/");
  await openView(page, "AI models");

  const panel = page.locator(".local-ai-panel");
  await expect(panel).toContainText("Ollama is not installed");
  await expect(panel.getByRole("listitem")).toHaveCount(3);
  await panel.getByRole("button", { name: "Open download page" }).click();
  expect(await page.evaluate(() => window.__ollamaCalls)).toEqual([["open-download-page"]]);
  await expect(panel.getByRole("button", { name: /Download and use/ })).toHaveCount(0);
});

test("installed but not running is told apart from not installed", async ({ page }) => {
  await mockTauriIpc(page, {
    ollama: { status: { ...notInstalled.status, installed: true, install: { ...notInstalled.status.install, installed: true } } },
  });
  await page.goto("/");
  await openView(page, "AI models");

  const panel = page.locator(".local-ai-panel");
  await expect(panel).toContainText("installed but not running");
  await expect(panel.getByRole("button", { name: "Open download page" })).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Check again" })).toBeVisible();
});

test("downloading the recommended model asks for exactly that model and shows progress and a cancel", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [{ id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" }],
    activeProfile: { id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" },
    ollama: {
      status: { models: [], activeModel: "qwen3.5:2b", activeModelInstalled: false },
      recommendation: {
        primary: { tag: "qwen3.5:4b", label: "Qwen3.5 4B (balanced)", downloadGb: 3.3, note: "n", installed: false },
      },
    },
  });
  await page.goto("/");
  await openView(page, "AI models");
  const panel = page.locator(".local-ai-panel");

  await panel.getByRole("button", { name: "Download and use" }).first().click();

  await expect(panel.getByRole("progressbar", { name: "Model download progress" })).toBeVisible();
  expect(await page.evaluate(() => window.__ollamaCalls)).toEqual([["pull", "qwen3.5:4b"]]);
  await panel.getByRole("button", { name: "Cancel download" }).click();
  await expect(panel.getByRole("progressbar")).toHaveCount(0);
  expect(await page.evaluate(() => window.__ollamaCalls)).toEqual([["pull", "qwen3.5:4b"], ["cancel"]]);
});

test("a download in progress is shown with its percentage", async ({ page }) => {
  await mockTauriIpc(page, {
    ollama: { status: { pull: { active: true, model: "qwen3.5:4b", completed: 50, total: 100, status: "pulling" } } },
  });
  await page.goto("/");
  await openView(page, "AI models");

  const bar = page.locator(".local-ai-panel").getByRole("progressbar");
  await expect(bar).toHaveAttribute("aria-valuenow", "50");
  await expect(page.locator(".local-ai-panel")).toContainText("50%");
});

test("a model already downloaded can be switched to", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [{ id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" }],
    activeProfile: { id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" },
    ollama: {
      status: { models: ["qwen3.5:2b", "qwen3.5:4b"], activeModel: "qwen3.5:2b" },
      recommendation: {
        primary: { tag: "qwen3.5:4b", label: "Qwen3.5 4B (balanced)", downloadGb: 3.3, note: "n", installed: true },
      },
    },
  });
  await page.goto("/");
  await openView(page, "AI models");
  const panel = page.locator(".local-ai-panel");

  await panel.getByRole("button", { name: "Use this model" }).first().click();

  expect(await page.evaluate(() => window.__ollamaCalls)).toEqual([["use", "qwen3.5:4b"]]);
  await expect(panel).toContainText("Active model: qwen3.5:4b");
});

test("not enough disk space is shown and blocks downloading the recommended model", async ({ page }) => {
  await mockTauriIpc(page, {
    ollama: {
      recommendation: {
        primary: { tag: "qwen3.5:4b", label: "Qwen3.5 4B (balanced)", downloadGb: 3.3, note: "n", installed: false },
        diskOk: false,
        needsDiskGb: 4,
        hardware: { system: "Windows", ramGb: 32, gpuGb: 8, unifiedMemory: false, freeDiskGb: 1.5 },
      },
      // The recommended model is not the one in use, so it has a download button.
      status: { models: [], activeModel: "qwen3.5:2b", activeModelInstalled: false },
    },
  });
  await page.goto("/");
  await openView(page, "AI models");
  const panel = page.locator(".local-ai-panel");

  await expect(panel.getByRole("alert")).toContainText("Not enough free disk space");
  await expect(panel.getByRole("button", { name: "Download and use" }).first()).toBeDisabled();
});

test("a Child profile has no AI models view, so cannot download or change the model", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [{ id: "p1", displayName: "Young", role: "Child", createdAt: "2026-01-01T00:00:00Z" }],
    activeProfile: { id: "p1", displayName: "Young", role: "Child", createdAt: "2026-01-01T00:00:00Z" },
  });
  await page.goto("/");

  await expect(page.getByRole("navigation", { name: "Views" }).getByRole("button", { name: "AI models" })).toHaveCount(0);
  await expect(page.locator(".local-ai-panel")).toHaveCount(0);
});

test("a model set by the environment variable says that it overrides the screen", async ({ page }) => {
  await mockTauriIpc(page, { ollama: { status: { modelSource: "environment" } } });
  await page.goto("/");
  await openView(page, "AI models");

  await expect(page.locator(".local-ai-panel")).toContainText("JARVIS_OLLAMA_MODEL");
});

test("a failed status read is shown honestly rather than as a healthy panel", async ({ page }) => {
  await mockTauriIpc(page);
  await page.addInitScript(() => {
    const original = window.__TAURI_INTERNALS__.invoke;
    window.__TAURI_INTERNALS__.invoke = (cmd, args) =>
      cmd === "ollama_status" ? Promise.reject(new Error("backend unavailable")) : original(cmd, args);
  });
  await page.goto("/");
  await openView(page, "AI models");

  await expect(page.locator(".local-ai-panel").getByRole("alert")).toContainText("Could not read the local AI status");
});

// --- ESR-0061 WP4a (EIP-ESR0061-004 items 6.1 and 6.8): the app shell, tokens and fonts -------------------------------

const VIEW_NAMES = ["Guardian", "Memory", "Knowledge", "Agents", "AI models", "Settings", "System"];

test("the rail lists the six views and marks the current one", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  const rail = page.getByRole("navigation", { name: "Views" });

  for (const name of VIEW_NAMES) {
    await expect(rail.getByRole("button", { name, exact: true })).toBeVisible();
  }
  await expect(rail.getByRole("button", { name: "Guardian", exact: true })).toHaveAttribute("aria-current", "page");

  await openView(page, "Memory");

  await expect(rail.getByRole("button", { name: "Memory", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(rail.getByRole("button", { name: "Guardian", exact: true })).not.toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { name: "Memory", level: 1 })).toBeVisible();
});

test("every view can be reached from the keyboard", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");

  await page.getByRole("navigation", { name: "Views" }).getByRole("button", { name: "Knowledge", exact: true }).focus();
  await page.keyboard.press("Enter");

  await expect(page.getByRole("heading", { name: "Knowledge", level: 1 })).toBeVisible();
});

for (const size of [
  { width: 1280, height: 820 },
  { width: 960, height: 640 },
]) {
  test(`the composer is on screen, never below the fold, at ${size.width} x ${size.height}`, async ({ page }) => {
    await mockTauriIpc(page);
    await page.setViewportSize(size);
    await page.goto("/");
    const input = page.getByPlaceholder("Ask Guardian anything...");

    for (let turn = 0; turn < 12; turn += 1) {
      await input.fill(`message number ${turn} with enough words to take some room in the conversation pane`);
      await page.getByRole("button", { name: "Send" }).click();
      await expect(page.locator(".conversation-message.guardian")).toHaveCount(turn + 1);
    }

    const box = await input.boundingBox();
    expect(box).not.toBeNull();
    expect(box.y).toBeGreaterThanOrEqual(0);
    expect(box.y + box.height).toBeLessThanOrEqual(size.height);
    // The page itself never scrolls: the conversation scrolls inside its own pane.
    expect(await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight)).toBe(true);
  });
}

test("nothing overflows sideways in any view at the smallest window", async ({ page }) => {
  await mockTauriIpc(page, { agents: ["gia-observability"], memoryRecordCount: 3 });
  await page.setViewportSize({ width: 960, height: 640 });
  await page.goto("/");

  for (const name of VIEW_NAMES) {
    await openView(page, name);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), name).toBe(true);
  }
});

test("the conversation survives switching to another view and back", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await page.getByPlaceholder("Ask Guardian anything...").fill("remember this");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".conversation-message.guardian")).toHaveCount(1);

  await openView(page, "System");
  await openView(page, "Guardian");

  await expect(page.locator(".conversation-message.user")).toContainText("remember this");
  await expect(page.locator(".conversation-message.guardian")).toHaveCount(1);
});

test("the controls that used to do nothing are gone", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  const dead = [
    "Notifications",
    // "Settings" was one of these until WP5: it is now a real view in the rail.
    "Minimize",
    "Maximize",
    "Close",
    "View all capabilities",
    "View diagnostics",
    "Platform Status",
    "View Capabilities",
    "Run Diagnostics",
    "Show Roadmap",
  ];

  for (const view of VIEW_NAMES) {
    await openView(page, view);
    for (const name of dead) {
      await expect(page.getByRole("button", { name }), `${view}: ${name}`).toHaveCount(0);
    }
  }
  await expect(page.getByText("Platform Placeholders")).toHaveCount(0);
});

test("the active profile is in the top bar with its initial and role", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [{ id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" }],
    activeProfile: { id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" },
  });
  await page.goto("/");

  const topbar = page.getByRole("banner");
  await expect(topbar).toContainText("Robert");
  await expect(topbar).toContainText("Administrator");
  await expect(topbar.locator(".avatar")).toHaveText("R");
});

test("fonts are bundled: they load, and nothing is fetched from outside the app", async ({ page }) => {
  const outside = [];
  page.on("request", (request) => {
    const url = request.url();
    if (!url.startsWith("http://127.0.0.1:1420") && !url.startsWith("data:") && !url.startsWith("blob:")) outside.push(url);
  });
  await mockTauriIpc(page);
  await page.goto("/");
  await page.evaluate(() => document.fonts.ready);

  expect(await page.evaluate(() => document.fonts.check('14px "Manrope Variable"'))).toBe(true);
  expect(await page.evaluate(() => getComputedStyle(document.body).fontFamily)).toContain("Manrope Variable");
  expect(outside).toEqual([]);
});

test("every text colour token has at least 4.5 to 1 contrast against the surfaces it is read on", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  const tokens = await page.evaluate(() => {
    const style = getComputedStyle(document.documentElement);
    const read = (name) => style.getPropertyValue(name).trim();
    return Object.fromEntries(["--fg", "--fg-muted", "--cyan", "--green", "--amber", "--red", "--bg", "--bg-raised", "--bg-panel", "--bg-input"].map((n) => [n, read(n)]));
  });
  const channel = (value) => {
    const v = value / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  };
  const luminance = (hex) => {
    const n = parseInt(hex.slice(1), 16);
    return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
  };
  const contrast = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  };

  for (const text of ["--fg", "--fg-muted", "--cyan", "--green", "--amber", "--red"]) {
    for (const surface of ["--bg", "--bg-raised", "--bg-panel", "--bg-input"]) {
      expect(contrast(tokens[text], tokens[surface]), `${text} on ${surface}`).toBeGreaterThanOrEqual(4.5);
    }
  }
});

// --- WP4a implementation review (Low): the "use it when it finishes" choice survives a view switch ---------------

test("a download started with use-when-done still switches the model if the person visited another view meanwhile", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [{ id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" }],
    activeProfile: { id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" },
    ollama: {
      status: { models: [], activeModel: "qwen3.5:2b", activeModelInstalled: false },
      recommendation: {
        primary: { tag: "qwen3.5:4b", label: "Qwen3.5 4B (balanced)", downloadGb: 3.3, note: "n", installed: false },
      },
    },
  });
  await page.goto("/");
  await openView(page, "AI models");
  await page.getByRole("button", { name: "Download and use" }).first().click();
  await expect(page.getByRole("progressbar", { name: "Model download progress" })).toBeVisible();

  await openView(page, "System");
  await page.evaluate(() => window.__emit("jarvis://notification", { method: "ollama.pullFinished", params: { model: "qwen3.5:4b", outcome: "completed" } }));

  // The switch happens while the person is still on another view.
  await expect
    .poll(() => page.evaluate(() => window.__ollamaCalls.map((call) => call.join(":"))))
    .toContain("use:qwen3.5:4b");
  await expect(page.getByRole("heading", { name: "System", level: 1 })).toBeVisible();
});

test("a finished download the person did not ask to use is not switched to", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [{ id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" }],
    activeProfile: { id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" },
  });
  await page.goto("/");
  await openView(page, "AI models");

  await page.evaluate(() => window.__emit("jarvis://notification", { method: "ollama.pullFinished", params: { model: "qwen3.5:2b", outcome: "completed" } }));
  await page.waitForTimeout(500);

  expect(await page.evaluate(() => window.__ollamaCalls.map((call) => call.join(":")))).not.toContain("use:qwen3.5:2b");
});

test("a failed switch after a download is reported to the person", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [{ id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" }],
    activeProfile: { id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" },
    ollama: {
      status: { models: [], activeModel: "qwen3.5:2b", activeModelInstalled: false },
      recommendation: {
        primary: { tag: "qwen3.5:4b", label: "Qwen3.5 4B (balanced)", downloadGb: 3.3, note: "n", installed: false },
      },
    },
  });
  await page.addInitScript(() => {
    const original = window.__TAURI_INTERNALS__.invoke;
    window.__TAURI_INTERNALS__.invoke = (cmd, args) =>
      cmd === "ollama_use_model" ? Promise.reject(new Error("not installed")) : original(cmd, args);
  });
  await page.goto("/");
  await openView(page, "AI models");
  await page.getByRole("button", { name: "Download and use" }).first().click();

  await page.evaluate(() => window.__emit("jarvis://notification", { method: "ollama.pullFinished", params: { model: "qwen3.5:4b", outcome: "completed" } }));

  await expect(page.locator(".local-ai-panel").getByRole("alert")).toContainText("could not switch");
});

test("the Guardian view's heading is the page's level-1 heading, as in every other view", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");

  for (const name of VIEW_NAMES) {
    await openView(page, name);
    await expect(page.getByRole("heading", { level: 1 }), name).toHaveCount(1);
  }
});

test("a pushed ollama.pullProgress notification moves the progress bar", async ({ page }) => {
  await mockTauriIpc(page, {
    ollama: { status: { pull: { active: true, model: "qwen3.5:4b", completed: 0, total: 100, status: "starting" } } },
  });
  await page.goto("/");
  await openView(page, "AI models");

  await page.evaluate(() => window.__emit("jarvis://notification", { method: "ollama.pullProgress", params: { model: "qwen3.5:4b", status: "pulling", completed: 75, total: 100 } }));

  await expect(page.getByRole("progressbar", { name: "Model download progress" })).toHaveAttribute("aria-valuenow", "75");
});

// --- ESR-0061 WP4b (EIP-ESR0061-004 items 6.2, 6.3, 6.4, 6.6): the presence Orb and the Guardian view ----------------

const orb = (page) => page.locator(".presence-orb");
const orbReadout = (page) => page.locator(".orb-readout");
const SYNTHESIZED = { status: "synthesized", mimeType: "audio/wav", audio: "AAAA" };
const ALEX = { id: "p1", displayName: "Alex", role: "Adult", createdAt: "2026-10-01T00:00:00Z" };
const SAM = { id: "p2", displayName: "Sam", role: "Child", createdAt: "2026-10-01T00:00:00Z" };

async function typeAndSend(page, text) {
  await page.getByPlaceholder("Ask Guardian anything...").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
}

async function switchProfileTo(page, name) {
  await page.getByRole("button", { name: "Switch Guardian profile" }).click();
  await page.getByRole("list", { name: "Other profiles" }).getByRole("button", { name: new RegExp(name) }).click();
}

test("the Orb says Getting ready while the models load, then Ready (EBG-0198)", async ({ page }) => {
  await mockTauriIpc(page, { ollama: { status: { warming: true } } });
  await page.goto("/");

  await expect(orbReadout(page)).toContainText("Getting ready");
  await expect(orbReadout(page)).toContainText("Loading the AI model on this computer.");
  await page.evaluate(() => {
    window.__ollamaState.status.warming = false;
  });
  await expect(orbReadout(page)).toContainText("Ready", { timeout: 8000 });
  await expect(orbReadout(page)).toContainText("Answering on this computer.");
});

test("the Orb is idle and says Ready, with the model once one has answered", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");

  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
  await expect(orbReadout(page)).toContainText("Ready");
  await expect(orbReadout(page)).toContainText("Answering on this computer.");

  await typeAndSend(page, "hello");
  await expect(page.locator(".conversation-message.guardian")).toHaveCount(1);
  await expect(orbReadout(page)).toContainText("Answering on this computer with qwen3.5:4b.");
});

test("Orb: a request in flight is Thinking, and it returns to Ready when the answer arrives", async ({ page }) => {
  await mockTauriIpc(page, { orbMock: { holdSend: true } });
  await page.goto("/");

  await typeAndSend(page, "hello");

  await expect(orb(page)).toHaveAttribute("data-orb-state", "thinking");
  await expect(orbReadout(page)).toContainText("Thinking");
  await page.evaluate(() => window.__releaseSend());
  await expect(page.locator(".conversation-message.guardian")).toHaveCount(1);
  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
});

test("Orb: recording is Listening, then a transcription in flight is Thinking", async ({ page }) => {
  await mockTauriIpc(page, { transcriptionAvailable: true, orbMock: { transcribeDelayMs: 600 } });
  await page.goto("/");

  await page.getByRole("button", { name: "Speak a message" }).click();
  await expect(orb(page)).toHaveAttribute("data-orb-state", "listening");
  await expect(orbReadout(page)).toContainText("Listening");

  await page.getByRole("button", { name: "Stop recording and transcribe" }).click();
  await expect(orb(page)).toHaveAttribute("data-orb-state", "thinking");

  await expect(page.getByPlaceholder("Ask Guardian anything...")).toHaveValue("spoken words");
  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
});

test("Orb: reply audio playing is Speaking, and it ends when the audio ends", async ({ page }) => {
  await mockTauriIpc(page, { speakResult: SYNTHESIZED });
  await page.goto("/");
  await sendMessage(page, "hello");

  await page.getByRole("button", { name: "Speak this response" }).click();
  await expect(orb(page)).toHaveAttribute("data-orb-state", "speaking");
  await expect(orbReadout(page)).toContainText("Speaking");

  await page.evaluate(() => window.__audios[0].onended());
  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
});

test("Orb: audio that errors ends Speaking and says so", async ({ page }) => {
  await mockTauriIpc(page, { speakResult: SYNTHESIZED });
  await page.goto("/");
  await sendMessage(page, "hello");
  await page.getByRole("button", { name: "Speak this response" }).click();
  await expect(orb(page)).toHaveAttribute("data-orb-state", "speaking");

  await page.evaluate(() => window.__audios[0].onerror());

  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
  await expect(page.locator(".conversation-error")).toContainText("could not play");
});

test("Orb: audio that will not start never reaches Speaking", async ({ page }) => {
  await mockTauriIpc(page, { speakResult: SYNTHESIZED, orbMock: { playRejects: true } });
  await page.goto("/");
  await sendMessage(page, "hello");

  await page.getByRole("button", { name: "Speak this response" }).click();

  await expect(page.locator(".conversation-error")).toContainText("could not play");
  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
});

test("Orb: Offline when no provider is online", async ({ page }) => {
  await mockTauriIpc(page, { orbMock: { platform: { providerConnected: "Offline" } } });
  await page.goto("/");

  await expect(orb(page)).toHaveAttribute("data-orb-state", "offline");
  await expect(orbReadout(page)).toContainText("JARVIS cannot reach an AI model on this computer");
});

test("Orb: Offline when the platform is not running", async ({ page }) => {
  await mockTauriIpc(page, { orbMock: { platform: { state: "Stopped" } } });
  await page.goto("/");

  await expect(orb(page)).toHaveAttribute("data-orb-state", "offline");
});

test("Orb: a turn that no AI model answered turns it Offline until the next success", async ({ page }) => {
  await mockTauriIpc(page, { orbMock: { failFirst: 1 } });
  await page.goto("/");

  await typeAndSend(page, "first");
  await expect(page.locator(".conversation-message.guardian")).toHaveCount(1);
  await expect(orb(page)).toHaveAttribute("data-orb-state", "offline");
  await expect(page.locator(".reply-source")).toHaveText("No AI model answered");

  await typeAndSend(page, "second");
  await expect(page.locator(".conversation-message.guardian")).toHaveCount(2);
  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
});

test("Orb: Offline outranks Listening, and the readout says the microphone is on", async ({ page }) => {
  await mockTauriIpc(page, { transcriptionAvailable: true, orbMock: { platform: { providerConnected: "Offline" } } });
  await page.goto("/");

  await page.getByRole("button", { name: "Speak a message" }).click();

  await expect(orb(page)).toHaveAttribute("data-orb-state", "offline");
  await expect(orbReadout(page)).toContainText("the microphone is on, but JARVIS cannot answer");
});

test("Orb: Speaking outranks Thinking", async ({ page }) => {
  await mockTauriIpc(page, { speakResult: SYNTHESIZED });
  await page.goto("/");
  await sendMessage(page, "hello");
  await page.getByRole("button", { name: "Speak this response" }).click();
  await expect(orb(page)).toHaveAttribute("data-orb-state", "speaking");

  await typeAndSend(page, "while talking");

  await expect(page.locator(".conversation-message.guardian")).toHaveCount(2);
  await expect(orb(page)).toHaveAttribute("data-orb-state", "speaking");
});

test("the Orb state priority is speaking, thinking, offline, listening, idle", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");

  const states = await page.evaluate(async () => {
    const { deriveOrbState } = await import("/src/orbState.js");
    const all = { speaking: true, thinking: true, offline: true, listening: true };
    return [
      deriveOrbState(all),
      deriveOrbState({ ...all, speaking: false }),
      deriveOrbState({ ...all, speaking: false, thinking: false }),
      deriveOrbState({ ...all, speaking: false, thinking: false, offline: false }),
      deriveOrbState({ speaking: false, thinking: false, offline: false, listening: false }),
    ];
  });

  expect(states).toEqual(["speaking", "thinking", "offline", "listening", "idle"]);
});

test("the Orb frame budget is 60 a second when active, 30 idle and 10 offline", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");

  const intervals = await page.evaluate(async () => {
    const { minFrameIntervalMs } = await import("/src/orbState.js");
    return Object.fromEntries(["speaking", "thinking", "listening", "idle", "offline"].map((s) => [s, minFrameIntervalMs(s)]));
  });

  for (const active of ["speaking", "thinking", "listening"]) {
    expect(intervals[active]).toBeGreaterThan(12);
    expect(intervals[active]).toBeLessThan(17);
  }
  expect(intervals.idle).toBeGreaterThan(30);
  expect(intervals.idle).toBeLessThan(34);
  expect(intervals.offline).toBeGreaterThan(95);
  expect(intervals.offline).toBeLessThan(101);
});

test("the Orb draws on its canvas, and does not need a repository", async ({ page }) => {
  await mockTauriIpc(page, { knowledgeGraphOverrides: { nodes: [], edges: [] } });
  await page.goto("/");

  const canvas = orb(page).locator("canvas");
  await expect(canvas).toBeVisible();
  await expect
    .poll(async () =>
      canvas.evaluate((c) => {
        const data = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
        for (let i = 3; i < data.length; i += 4) if (data[i] !== 0) return true;
        return false;
      }),
    )
    .toBe(true);
});

test("with reduced motion the Orb draws still frames and the state is still written as text", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await mockTauriIpc(page, { orbMock: { holdSend: true } });
  await page.goto("/");

  await expect(orb(page)).toHaveAttribute("data-reduced-motion", "true");
  await expect(orbReadout(page)).toContainText("Ready");
  await typeAndSend(page, "hello");
  await expect(orb(page)).toHaveAttribute("data-orb-state", "thinking");
  await expect(orbReadout(page)).toContainText("Thinking");
  await page.evaluate(() => window.__releaseSend());
  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
});

test("the Orb state is announced in a polite live region and the canvas is hidden from assistive technology", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");

  await expect(orbReadout(page)).toHaveAttribute("role", "status");
  await expect(orbReadout(page)).toHaveAttribute("aria-live", "polite");
  await expect(orb(page).locator("canvas")).toHaveAttribute("aria-hidden", "true");
});

test("the composer and the disclosure line stay on screen at 960 x 640 with the Orb showing", async ({ page }) => {
  await page.setViewportSize({ width: 960, height: 640 });
  await mockTauriIpc(page);
  await page.goto("/");

  for (let turn = 0; turn < 8; turn += 1) {
    await typeAndSend(page, `message ${turn}`);
    await expect(page.locator(".conversation-message.guardian")).toHaveCount(turn + 1);
  }

  await expect(orb(page)).toBeVisible();
  for (const locator of [page.getByPlaceholder("Ask Guardian anything..."), page.locator(".ai-disclosure")]) {
    const box = await locator.boundingBox();
    expect(box).not.toBeNull();
    expect(box.y + box.height).toBeLessThanOrEqual(640);
  }
});

test("the disclosure line says the person is talking to an AI, and names the model once one has answered", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");

  await expect(page.locator(".ai-disclosure")).toHaveText(
    "You are talking to JARVIS, an AI. Replies come from the AI model on this computer.",
  );
  await sendMessage(page, "hello");
  await expect(page.locator(".ai-disclosure")).toContainText("the AI model on this computer (qwen3.5:4b)");
  await expect(page.locator(".ai-disclosure")).not.toContainText("Claude");
});

test("every reply is labelled with where it came from", async ({ page }) => {
  await mockTauriIpc(page, { claude: {} });
  await page.goto("/");
  await sendMessage(page, "what is two plus two");

  await expect(page.locator(".conversation-message.guardian").first().locator(".reply-source")).toHaveText(
    "On this computer · qwen3.5:4b",
  );

  await page.getByRole("button", { name: "Ask Claude about my last message" }).click();
  await page.getByRole("button", { name: "Send to Claude" }).click();

  const claudeReply = page.locator(".conversation-message.guardian").last();
  await expect(claudeReply.locator(".reply-source")).toContainText("answered over the internet");
  await expect(claudeReply.locator(".claude-badge")).toHaveText("Claude");
  await expect(page.locator(".ai-disclosure")).toContainText(
    "Some replies in this conversation came from Claude, over the internet.",
  );
});

test("switching profile clears the conversation, the draft, the offer, the dialog and the Claude labels", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ALEX, SAM],
    activeProfile: ALEX,
    claude: { offerReason: "local_unavailable" },
  });
  await page.goto("/");
  await sendMessage(page, "a private question");
  await page.getByRole("button", { name: "Review and ask Claude" }).click();
  await page.getByRole("button", { name: "Send to Claude" }).click();
  await expect(page.locator(".claude-badge")).toHaveCount(1);
  await page.getByPlaceholder("Ask Guardian anything...").fill("unsent draft");

  await switchProfileTo(page, "Sam");

  await expect(page.locator(".conversation-message")).toHaveCount(0);
  await expect(page.locator(".claude-badge")).toHaveCount(0);
  await expect(page.getByPlaceholder("Ask Guardian anything...")).toHaveValue("");
  await expect(page.locator(".ai-disclosure")).not.toContainText("Claude");
  await expect(page.locator(".escalation-offer")).toHaveCount(0);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
});

test("a Child screen never mentions Claude, even straight after an Adult conversation with it", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: ALEX, claude: {} });
  await page.goto("/");
  await sendMessage(page, "hello");
  await page.getByRole("button", { name: "Ask Claude about my last message" }).click();
  await page.getByRole("button", { name: "Send to Claude" }).click();
  await expect(page.locator(".claude-badge")).toHaveCount(1);

  await switchProfileTo(page, "Sam");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Sam");

  await expect(page.locator(".app-shell")).not.toContainText("Claude");
});

test("an answer that arrives after the profile changed is not shown to the next profile", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: ALEX, orbMock: { holdSend: true } });
  await page.goto("/");

  await typeAndSend(page, "slow question");
  await expect(orb(page)).toHaveAttribute("data-orb-state", "thinking");
  await switchProfileTo(page, "Sam");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Sam");
  // The answer for the previous profile arrives only now, after the switch.
  await page.evaluate(() => window.__releaseSend());
  await page.waitForTimeout(300);

  await expect(page.locator(".conversation-message")).toHaveCount(0);
  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
  await page.getByPlaceholder("Ask Guardian anything...").fill("a new question");
  await expect(page.getByRole("button", { name: "Send" })).toBeEnabled();
});

test("switching profile while recording releases the microphone and drops the audio", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: ALEX, transcriptionAvailable: true });
  await page.goto("/");
  await page.getByRole("button", { name: "Speak a message" }).click();
  await expect(orb(page)).toHaveAttribute("data-orb-state", "listening");

  await switchProfileTo(page, "Sam");

  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
  await expect.poll(() => page.evaluate(() => window.__trackStops || 0)).toBe(1);
  expect(await page.evaluate(() => window.__transcribeCalls || 0)).toBe(0);
  await expect(page.getByPlaceholder("Ask Guardian anything...")).toHaveValue("");
});

test("switching profile stops reply audio that is playing", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: ALEX, speakResult: SYNTHESIZED });
  await page.goto("/");
  await sendMessage(page, "hello");
  await page.getByRole("button", { name: "Speak this response" }).click();
  await expect(orb(page)).toHaveAttribute("data-orb-state", "speaking");

  await switchProfileTo(page, "Sam");

  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
});

test("audio still being made when the profile changes is never played to the next profile", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: ALEX, speakResult: SYNTHESIZED, orbMock: { holdSpeak: true } });
  await page.goto("/");
  await sendMessage(page, "hello");
  await page.getByRole("button", { name: "Speak this response" }).click();

  await switchProfileTo(page, "Sam");
  // The audio for the previous profile is ready only now, after the switch.
  await page.evaluate(() => window.__releaseSpeak());
  await page.waitForTimeout(300);

  expect(await page.evaluate(() => window.__audios.length)).toBe(0);
  await expect(orb(page)).toHaveAttribute("data-orb-state", "idle");
});

// ---- WP4c: what each household role sees, and the honest capability list ----

const ADMIN = { id: "r1", displayName: "Robert", role: "Administrator", createdAt: "2026-10-01T00:00:00Z" };
const GUEST = { id: "r4", displayName: "Visitor", role: "Guest", createdAt: "2026-10-01T00:00:00Z" };

const railNames = async (page) =>
  (await page.getByRole("navigation", { name: "Views" }).getByRole("button").allInnerTexts()).map((text) => text.trim());

test("an Administrator and an Adult see all six views", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, ALEX], activeProfile: ADMIN });
  await page.goto("/");
  await expect.poll(() => railNames(page)).toEqual(VIEW_NAMES);

  await switchProfileTo(page, "Alex");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Alex");
  await expect.poll(() => railNames(page)).toEqual(VIEW_NAMES);
});

test("a Child sees only Guardian and Memory, and a Guest only Guardian", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [SAM, GUEST], activeProfile: SAM });
  await page.goto("/");
  await expect.poll(() => railNames(page)).toEqual(["Guardian", "Memory"]);

  await switchProfileTo(page, "Visitor");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Visitor");
  await expect.poll(() => railNames(page)).toEqual(["Guardian"]);
});

test("a view the new role may not use is replaced by the conversation at a profile switch", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "System");
  await expect(page.getByRole("heading", { level: 1, name: "System" })).toBeVisible();

  await switchProfileTo(page, "Sam");

  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Sam");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("How can I help you today?");
  await expect(page.locator(".system-health-panel")).toHaveCount(0);
});

test("an Administrator can back up and restore; an Adult sees them disabled with the reason", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, ALEX], activeProfile: ADMIN, memories: SAMPLE_MEMORIES });
  await page.goto("/");
  await openView(page, "Memory");
  const panel = page.locator(".memory-management-panel");
  await expect(panel.getByRole("button", { name: "Back Up..." })).toBeEnabled();
  await expect(panel.getByRole("button", { name: "Restore..." })).toBeEnabled();

  await switchProfileTo(page, "Alex");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Alex");
  await openView(page, "Memory");
  await expect(panel.getByRole("button", { name: "Back Up..." })).toBeDisabled();
  await expect(panel.getByRole("button", { name: "Restore..." })).toBeDisabled();
  await expect(panel).toContainText("Only an Administrator can back up or restore memory.");
  await panel.getByRole("button", { name: "Show memories" }).click();
  await expect(panel.getByRole("button", { name: "Delete memory: Tea, no sugar." })).toBeVisible();
});

test("only an Administrator can forget a shared household note", async ({ page }) => {
  const household = [
    { id: "h-1", content: "Bins go out on Tuesday.", createdAt: "2026-09-01T10:00:00+00:00", consentDecisionId: "d", profileId: null },
    ...SAMPLE_MEMORIES,
  ];
  await mockTauriIpc(page, { profiles: [ALEX, ADMIN], activeProfile: ALEX, memories: household });
  await page.goto("/");
  await openView(page, "Memory");
  const panel = page.locator(".memory-management-panel");
  await panel.getByRole("button", { name: "Show memories" }).click();
  await expect(panel).toContainText("Bins go out on Tuesday.");
  await expect(panel.getByRole("button", { name: "Delete memory: Bins go out on Tuesday." })).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Delete memory: Tea, no sugar." })).toBeVisible();

  await switchProfileTo(page, "Robert");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Robert");
  await openView(page, "Memory");
  await panel.getByRole("button", { name: "Show memories" }).click();
  await expect(panel.getByRole("button", { name: "Delete memory: Bins go out on Tuesday." })).toBeVisible();
});

test("one profile's opened memory list is not shown to the next profile", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, ADMIN], activeProfile: ALEX, memories: SAMPLE_MEMORIES });
  await page.goto("/");
  await openView(page, "Memory");
  const panel = page.locator(".memory-management-panel");
  await panel.getByRole("button", { name: "Show memories" }).click();
  await expect(panel).toContainText("Tea, no sugar.");

  await switchProfileTo(page, "Robert");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Robert");

  await expect(panel).not.toContainText("Tea, no sugar.");
  await expect(panel.getByRole("button", { name: "Show memories" })).toBeVisible();
});

test("a Child can read their memories but is not offered forgetting, backup or restore", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [SAM], activeProfile: SAM, memories: SAMPLE_MEMORIES });
  await page.goto("/");
  await openView(page, "Memory");
  const panel = page.locator(".memory-management-panel");
  await panel.getByRole("button", { name: "Show memories" }).click();

  await expect(panel).toContainText("Tea, no sugar.");
  await expect(panel.getByRole("button", { name: /Delete/ })).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Back Up..." })).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Restore..." })).toHaveCount(0);
});

const capability = (page, id) => page.locator(`[data-capability="${id}"]`).first();

test("the capability list is built from real status, with an icon-and-word state for each row", async ({ page }) => {
  await mockTauriIpc(page, {
    agents: ["gia-observability"],
    claude: {},
    orbMock: { platform: { speechAvailable: true } },
    transcriptionAvailable: false,
  });
  await page.goto("/");
  await openView(page, "System");
  const list = page.locator(".capabilities-panel");

  await expect(list.locator('[data-capability="guardian"]')).toHaveAttribute("data-capability-state", "ready");
  await expect(list.locator('[data-capability="local-model"]')).toContainText("qwen3.5:4b");
  await expect(list.locator('[data-capability="local-model"]')).toHaveAttribute("data-capability-state", "ready");
  await expect(list.locator('[data-capability="claude"]')).toHaveAttribute("data-capability-state", "ready");
  await expect(list.locator('[data-capability="agents"]')).toContainText("gia-observability");
  await expect(list.locator('[data-capability="voice-in"]')).toHaveAttribute("data-capability-state", "not-available");
  await expect(list.locator('[data-capability="voice-out"]')).toHaveAttribute("data-capability-state", "ready");
  // Every row carries its state as a word.
  for (const row of await list.locator("[data-capability]").all()) {
    await expect(row).toContainText(/Ready|Preparing|Not available|Offline|Unknown/);
  }
  await expect(list).toContainText("Not available yet");
  await expect(page.getByText("Placeholder", { exact: false })).toHaveCount(0);
  await expect(page.getByText("No execution")).toHaveCount(0);
});

test("a status that cannot be read is Unknown, never Ready", async ({ page }) => {
  // No `claude` option, so provider_status is refused by the mock itself; the
  // local model's status read is made to fail by the option below.
  await mockTauriIpc(page, { ollamaFails: true });
  await page.goto("/");
  await openView(page, "System");

  await expect(capability(page, "claude")).toHaveAttribute("data-capability-state", "unknown");
});

test("Ollama not installed is Not available, and installed but stopped is Offline", async ({ page }) => {
  await mockTauriIpc(page, { ollama: { status: { installed: false, running: false, models: [], activeModelInstalled: false } } });
  await page.goto("/");
  await openView(page, "System");
  await expect(capability(page, "local-model")).toHaveAttribute("data-capability-state", "not-available");
});

test("Ollama installed but not running is Offline", async ({ page }) => {
  await mockTauriIpc(page, { ollama: { status: { installed: true, running: false, models: [], activeModelInstalled: false } } });
  await page.goto("/");
  await openView(page, "System");
  await expect(capability(page, "local-model")).toHaveAttribute("data-capability-state", "offline");
});

test("the Guardian view lists what is available at 1280, and nothing about Claude for a Child", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 820 });
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: ADMIN, claude: {} });
  await page.goto("/");
  const column = page.locator(".available-column");

  await expect(column).toBeVisible();
  await expect(column.locator('[data-capability="local-model"]')).toContainText("Ready");
  await expect(column.locator('[data-capability="claude"]')).toBeVisible();

  await switchProfileTo(page, "Sam");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Sam");
  await expect(column.locator('[data-capability="claude"]')).toHaveCount(0);
  await expect(page.locator(".app-shell")).not.toContainText("Claude");
});

test("the available column collapses away below 1100 pixels and the composer stays on screen", async ({ page }) => {
  await page.setViewportSize({ width: 960, height: 640 });
  await mockTauriIpc(page);
  await page.goto("/");

  await expect(page.locator(".available-column")).toBeHidden();
  await expect(page.getByPlaceholder("Ask Guardian anything...")).toBeVisible();
});

test("a Child or Guest sees the word Claude nowhere on the screen, rail included", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 820 });
  await mockTauriIpc(page, { profiles: [SAM, GUEST, ADMIN], activeProfile: SAM, claude: {} });
  await page.goto("/");
  await expect(page.locator(".rail-note")).toContainText("Everything stays on this computer.");
  await expect(page.locator(".app-shell")).not.toContainText("Claude");

  await switchProfileTo(page, "Visitor");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Visitor");
  await expect(page.locator(".app-shell")).not.toContainText("Claude");

  await switchProfileTo(page, "Robert");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Robert");
  await expect(page.locator(".rail-note")).toContainText("unless you ask Claude");
});

test("an agent result from one profile is not shown to the next", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, ALEX],
    activeProfile: ADMIN,
    agents: ["gia-observability"],
    invokeAgentResult: { status: "reported", message: null, payload: { cpuPercent: "12.5" } },
  });
  await page.goto("/");
  await openView(page, "Agents");
  await page.getByRole("button", { name: "Run gia-observability" }).click();
  await expect(page.locator(".agent-result-list")).toContainText("12.5");

  await switchProfileTo(page, "Alex");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Alex");

  await expect(page.locator(".agent-result-list")).toHaveCount(0);
});

// ---- WP4d: the confirmation dialog is a real modal, and every view lays out on both sizes ----

async function openEscalationDialog(page) {
  await sendMessage(page, "hello");
  await page.getByRole("button", { name: "Review and ask Claude" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
}

test("the Claude dialog takes focus on Cancel, keeps Tab inside, and Escape returns focus to the button that opened it", async ({ page }) => {
  await mockTauriIpc(page, { claude: { offerReason: "local_unavailable" } });
  await page.goto("/");
  await openEscalationDialog(page);
  const dialog = page.getByRole("dialog");

  await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(dialog.getByRole("button", { name: "Send to Claude" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(dialog.getByRole("button", { name: "Send to Claude" })).toBeFocused();

  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Review and ask Claude" })).toBeFocused();
});

test("cancelling the Claude dialog with its button also returns focus", async ({ page }) => {
  await mockTauriIpc(page, { claude: { offerReason: "local_unavailable" } });
  await page.goto("/");
  await openEscalationDialog(page);

  await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();

  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Review and ask Claude" })).toBeFocused();
});

for (const size of [
  { width: 1280, height: 820 },
  { width: 960, height: 640 },
]) {
  test(`every view fits ${size.width} x ${size.height} with nothing sideways, and the composer stays on screen`, async ({ page }, testInfo) => {
    await page.setViewportSize(size);
    await mockTauriIpc(page, { agents: ["gia-observability"], claude: {}, memories: SAMPLE_MEMORIES });
    await page.goto("/");

    for (const name of VIEW_NAMES) {
      await openView(page, name);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(overflow, `${name} at ${size.width}: horizontal overflow`).toBeLessThanOrEqual(0);
      if (name === "Guardian") {
        await expect(page.getByPlaceholder("Ask Guardian anything...")).toBeInViewport();
      }
      // Kept for the Programme Sponsor's own look at the layout: CI uploads the
      // folder as an artifact (a passing test's attachments are not kept).
      const file = `${name.replaceAll(" ", "-").toLowerCase()}-${size.width}x${size.height}.png`;
      await page.screenshot({ path: `layout-screenshots/${testInfo.project.name}/${file}` });
    }
  });
}

test("the System view shows the app version the shell reports, and the local-time note", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await openView(page, "System");

  await expect(page.locator(".view-lede")).toContainText("JARVIS version 0.1.0.");
  await expect(page.locator(".view-lede")).toContainText("Times shown are local to this computer.");
});

// ---- WP4d: Orb frame measurement (EIP-ESR0061-004 item 6.11) ----
// Not a CI gate: headless timing is not stable enough to fail a build on. Run on
// the household PC with JARVIS_PERF=1 to record draws per second in each state;
// CPU use of the packaged window is read by hand in Task Manager.
const PERF_BUDGET = { idle: 30, offline: 10, thinking: 60, listening: 60, speaking: 60 };

async function measureOrb(page, state) {
  await page.addInitScript(() => {
    window.__orbDraws = 0;
    const original = CanvasRenderingContext2D.prototype.clearRect;
    CanvasRenderingContext2D.prototype.clearRect = function (...args) {
      if (this.canvas && this.canvas.closest && this.canvas.closest(".presence-orb")) window.__orbDraws += 1;
      return original.apply(this, args);
    };
  });
  return page;
}

for (const state of Object.keys(PERF_BUDGET)) {
  test(`perf: the Orb in the ${state} state draws within its frame budget`, async ({ page }, testInfo) => {
    test.skip(!process.env.JARVIS_PERF, "Run with JARVIS_PERF=1 on the household PC.");
    await measureOrb(page, state);
    const options = {
      idle: {},
      offline: { orbMock: { platform: { state: "Stopped" } } },
      thinking: { orbMock: { holdSend: true } },
      listening: { transcriptionAvailable: true },
      speaking: { speakResult: SYNTHESIZED },
    }[state];
    await mockTauriIpc(page, options);
    await page.goto("/");
    if (state === "thinking") await typeAndSend(page, "hello");
    if (state === "listening") await page.getByRole("button", { name: "Speak a message" }).click();
    if (state === "speaking") {
      await sendMessage(page, "hello");
      await page.getByRole("button", { name: "Speak this response" }).click();
    }
    await expect(orb(page)).toHaveAttribute("data-orb-state", state);

    const seconds = 5;
    const result = await page.evaluate(async (windowSeconds) => {
      const start = window.__orbDraws;
      const gaps = [];
      let last = performance.now();
      const t0 = last;
      await new Promise((resolve) => {
        const tick = (now) => {
          gaps.push(now - last);
          last = now;
          if (now - t0 >= windowSeconds * 1000) resolve();
          else requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
      });
      gaps.sort((a, b) => a - b);
      return {
        drawsPerSecond: (window.__orbDraws - start) / windowSeconds,
        p95FrameGapMs: gaps[Math.floor(gaps.length * 0.95)],
        worstFrameGapMs: gaps[gaps.length - 1],
      };
    }, seconds);

    console.log(`PERF ${state}: ${JSON.stringify(result)}`);
    await testInfo.attach(`perf-${state}`, { body: JSON.stringify(result, null, 2), contentType: "application/json" });
    // The budget is an upper bound: the Orb must never be driven harder than it.
    expect(result.drawsPerSecond).toBeLessThanOrEqual(PERF_BUDGET[state] * 1.1 + 1);
  });
}

// ---- WP4d: the functionality-preservation inventory's remaining rows (EIP-ESR0061-004 item 6.12) ----

const platformChip = (page) => page.getByRole("status", { name: "JARVIS platform status" });

test("the top bar chip says JARVIS PLATFORM when running, and the platform's state when not", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await expect(platformChip(page)).toContainText("JARVIS PLATFORM");
  await expect(platformChip(page)).toContainText("Operational");

  await mockTauriIpc(page, { orbMock: { platform: { state: "Stopped" } } });
  await page.reload();
  await expect(platformChip(page)).toContainText("STOPPED");
  await expect(platformChip(page)).toContainText("Offline");
});

test("the top bar chip says OFFLINE when the platform call fails", async ({ page }) => {
  await mockTauriIpc(page);
  await page.addInitScript(() => {
    const wrap = () => {
      const original = window.__TAURI_INTERNALS__?.invoke;
      if (!original || original.__failPlatform) return;
      const wrapped = (cmd, args) => (cmd === "platform_status" ? Promise.reject(new Error("down")) : original(cmd, args));
      wrapped.__failPlatform = true;
      window.__TAURI_INTERNALS__.invoke = wrapped;
    };
    wrap();
    const timer = setInterval(wrap, 5);
    setTimeout(() => clearInterval(timer), 2000);
  });
  await page.goto("/");
  await expect(platformChip(page)).toContainText("OFFLINE");
});

test("a shared household note carries the (Household) marker", async ({ page }) => {
  const household = [
    { id: "h-1", content: "Bins go out on Tuesday.", createdAt: "2026-09-01T10:00:00+00:00", consentDecisionId: "d", profileId: null },
    { id: "m-9", content: "Tea, no sugar.", createdAt: "2026-09-02T10:00:00+00:00", consentDecisionId: "d", profileId: "default-admin" },
  ];
  await mockTauriIpc(page, { memories: household });
  await page.goto("/");
  await openView(page, "Memory");
  await page.locator(".memory-management-panel").getByRole("button", { name: "Show memories" }).click();

  const shared = page.locator(".memory-record", { hasText: "Bins go out on Tuesday." });
  await expect(shared).toContainText("(Household)");
  await expect(page.locator(".memory-record", { hasText: "Tea, no sugar." })).not.toContainText("(Household)");
});

test("a computer below the usual minimum is told that answers may be slow", async ({ page }) => {
  await mockTauriIpc(page, { ollama: { recommendation: { belowMinimum: true } } });
  await page.goto("/");
  await openView(page, "AI models");

  await expect(page.locator(".local-ai-panel").getByRole("alert")).toContainText("below the usual minimum");
});

test("the Knowledge view shows the graph figures", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await openView(page, "Knowledge");
  const metrics = page.locator(".knowledge-metrics-panel");
  await expect(metrics).toContainText("Nodes");
  const row = (label) => metrics.locator(".metric-row").filter({ has: page.getByText(label, { exact: true }) });
  await expect(row("Nodes")).toContainText("2");
  await expect(row("Connections")).toContainText("1");
});

// ---- WP5a: the Settings view, the Claude key and the privacy notice ----

const GOOD_KEY = "sk-ant-api03-AbCdEfGhIjKlMnOpQrStUvWxYz0123456789";

test("an Administrator sees the Claude key section and the privacy notice", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
  await expect(page.locator(".claude-key-status")).toContainText("No key is set");
  await expect(page.getByLabel("Claude API key")).toBeVisible();
  await expect(page.locator(".privacy-notice")).toContainText("What stays on this computer");
  await expect(page.locator(".privacy-notice")).toContainText("only when you confirm");
});

test("an Adult sees the privacy notice and no key controls", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX], activeProfile: ALEX });
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.locator(".privacy-notice")).toBeVisible();
  await expect(page.locator(".claude-key")).toHaveCount(0);
  await expect(page.getByLabel("Claude API key")).toHaveCount(0);
});

test("a Child and a Guest have no Settings view", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [SAM, GUEST], activeProfile: SAM });
  await page.goto("/");
  await expect.poll(() => railNames(page)).toEqual(["Guardian", "Memory"]);
  await expect(page.getByRole("navigation", { name: "Views" }).getByRole("button", { name: "Settings" })).toHaveCount(0);
});

test("saving a key clears the box, says it is saved, and never shows the key again", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await openView(page, "Settings");

  const input = page.getByLabel("Claude API key");
  await expect(input).toHaveAttribute("type", "password");
  await input.fill(GOOD_KEY);
  await page.getByRole("button", { name: "Save key" }).click();

  await expect(page.locator(".claude-key-status")).toContainText("A key is saved on this computer.");
  await expect(input).toHaveValue("");
  await expect(page.locator("body")).not.toContainText(GOOD_KEY);
  expect(await page.evaluate(() => document.documentElement.outerHTML.includes("sk-ant-api03-AbCd"))).toBe(false);
  await expect(page.getByRole("button", { name: "Remove key" })).toBeVisible();
});

test("saving and removing a key changes what is available at once, without signing in again", async ({ page }) => {
  // EBG-0199: the panel kept the state from sign-in until JARVIS restarted.
  await mockTauriIpc(page, { claude: { followsKey: true } });
  await page.goto("/");
  const claude = page.locator('.available-column [data-capability="claude"]');
  await expect(claude).toHaveAttribute("data-capability-state", "not-available");

  await openView(page, "Settings");
  await page.getByLabel("Claude API key").fill(GOOD_KEY);
  await page.getByRole("button", { name: "Save key" }).click();
  await expect(page.locator(".claude-key-status")).toContainText("A key is saved on this computer.");
  await openView(page, "Guardian");
  await expect(claude).toHaveAttribute("data-capability-state", "ready");

  await openView(page, "Settings");
  await page.getByRole("button", { name: "Remove key" }).click();
  await expect(page.locator(".claude-key-status")).toContainText("No key is set");
  await openView(page, "Guardian");
  await expect(claude).toHaveAttribute("data-capability-state", "not-available");
});

test("a malformed key is refused with the backend's words and nothing is saved", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByLabel("Claude API key").fill("not-a-key");
  await page.getByRole("button", { name: "Save key" }).click();

  await expect(page.locator(".claude-key").getByRole("alert")).toContainText("does not look like a Claude API key");
  await expect(page.locator(".claude-key-status")).toContainText("No key is set");
});

test("a failed save says so without exposing anything", async ({ page }) => {
  await mockTauriIpc(page, { keyMock: { failSet: true } });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByLabel("Claude API key").fill(GOOD_KEY);
  await page.getByRole("button", { name: "Save key" }).click();

  await expect(page.locator(".claude-key").getByRole("alert")).toContainText("could not be saved");
  await expect(page.locator(".claude-key-status")).toContainText("No key is set");
});

test("removing a saved key puts the screen back to no key", async ({ page }) => {
  await mockTauriIpc(page, { keyMock: { source: "store" } });
  await page.goto("/");
  await openView(page, "Settings");
  await expect(page.locator(".claude-key-status")).toContainText("A key is saved on this computer.");

  await page.getByRole("button", { name: "Remove key" }).click();

  await expect(page.locator(".claude-key-status")).toContainText("No key is set");
  await expect(page.getByRole("status").filter({ hasText: "The key was removed" })).toBeVisible();
});

test("a key from the environment is said to override the screen, and cannot be changed here", async ({ page }) => {
  await mockTauriIpc(page, { keyMock: { source: "environment" } });
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.locator(".claude-key-status")).toContainText("ANTHROPIC_API_KEY setting, which overrides this screen");
  await expect(page.getByLabel("Claude API key")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Remove key" })).toHaveCount(0);
});

test("with no secure store the screen says to use the setting instead", async ({ page }) => {
  await mockTauriIpc(page, { keyMock: { storeAvailable: false } });
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.locator(".claude-key")).toContainText("no secure place to keep a key");
  await expect(page.getByLabel("Claude API key")).toHaveCount(0);
});

test("testing a key needs a confirmation and sends nothing until it is given", async ({ page }) => {
  await mockTauriIpc(page, { keyMock: { source: "store" } });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Test this key" }).click();
  expect(await page.evaluate(() => (window.__keyCalls || []).filter((c) => c[0] === "test").length)).toBe(0);
  await expect(page.getByRole("group", { name: "Confirm key test" })).toContainText("fraction of a cent");

  await page.getByRole("button", { name: "Send the test" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Claude accepted the key." })).toBeVisible();
  expect(await page.evaluate(() => window.__keyCalls.filter((c) => c[0] === "test").length)).toBe(1);
});

test("cancelling the key test sends nothing", async ({ page }) => {
  await mockTauriIpc(page, { keyMock: { source: "store" } });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Test this key" }).click();
  await page.getByRole("group", { name: "Confirm key test" }).getByRole("button", { name: "Cancel" }).click();

  await expect(page.getByRole("group", { name: "Confirm key test" })).toHaveCount(0);
  expect(await page.evaluate(() => (window.__keyCalls || []).length)).toBe(0);
});

test("a key that Claude does not accept is reported plainly", async ({ page }) => {
  await mockTauriIpc(page, { keyMock: { source: "store", testFails: true } });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Test this key" }).click();
  await page.getByRole("button", { name: "Send the test" }).click();

  await expect(page.locator(".claude-key").getByRole("alert")).toContainText("did not accept");
});

// ---- WP5b: note sharing with Claude (closes EBG-0110) and audit retention ----

const BEA = { id: "r5", displayName: "Bea", role: "Adult", createdAt: "2026-10-01T00:00:00Z", shareMemoryWithCloud: false };
const sharingRow = (page, name) => page.locator(".sharing-row", { hasText: name });

test("an Administrator sees every profile and can switch note sharing on for one that may ask Claude", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA, SAM], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "Settings");

  const bea = sharingRow(page, "Bea").getByRole("switch");
  await expect(bea).toBeEnabled();
  await expect(bea).not.toBeChecked();
  await bea.check();

  await expect(bea).toBeChecked();
  expect(await page.evaluate(() => window.__settingsCalls)).toEqual([["share", "r5", true]]);
});

test("a Child's row says its notes are never sent to Claude and has no switch to turn on", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "Settings");

  const row = sharingRow(page, "Sam");
  // WP6c: a child may now be allowed to ask Claude, but never with their notes.
  await expect(row).toContainText("A child's notes are never sent to Claude themselves.");
  await expect(row.getByRole("switch")).toBeDisabled();
  await expect(row.getByRole("switch")).not.toBeChecked();
});

test("an Adult sees only their own row, disabled, with the reason, and no retention control", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA], activeProfile: BEA });
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.locator(".sharing-row")).toHaveCount(1);
  await expect(sharingRow(page, "Bea").getByRole("switch")).toBeDisabled();
  await expect(page.locator(".memory-sharing")).toContainText("Only an Administrator can change this");
  await expect(page.locator(".retention")).toHaveCount(0);
});

test("a refused change is reported and the switch is not left on", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA], activeProfile: ADMIN, settingsMock: { failShare: true } });
  await page.goto("/");
  await openView(page, "Settings");

  await sharingRow(page, "Bea").getByRole("switch").click();

  await expect(page.locator(".memory-sharing").getByRole("alert")).toContainText("cannot share memory");
  await expect(sharingRow(page, "Bea").getByRole("switch")).not.toBeChecked();
});

test("the retention setting shows 90 days by default and an Administrator can choose another", async ({ page }) => {
  await mockTauriIpc(page, { settingsMock: { removed: 3 } });
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.getByRole("radio", { name: "90 days" })).toBeChecked();
  await expect(page.getByRole("radio", { name: "One year" })).toBeVisible();
  expect(await page.getByRole("radio").count()).toBe(3);
  await page.getByRole("radio", { name: "30 days" }).check();

  await expect(page.getByRole("radio", { name: "30 days" })).toBeChecked();
  await expect(page.locator(".retention")).toContainText("3 old entries deleted");
  expect(await page.evaluate(() => window.__settingsCalls)).toEqual([["retention", 30]]);
});

test("there is no way to keep the activity log for ever", async ({ page }) => {
  await mockTauriIpc(page);
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.locator(".retention")).not.toContainText(/for ever|forever|never delete|indefinite/i);
  await expect(page.locator(".retention").getByRole("radio")).toHaveCount(3);
});

test("a retention change that fails is reported", async ({ page }) => {
  await mockTauriIpc(page, { settingsMock: { failSet: true } });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("radio", { name: "One year" }).click();

  await expect(page.locator(".retention").getByRole("alert")).toContainText("Could not save");
  await expect(page.getByRole("radio", { name: "90 days" })).toBeChecked();
});

// ---- WP5c: export and erasure of a profile's own data ----

const dataRow = (page, name) => page.locator(".data-row", { hasText: name });

test("an Administrator can export any profile, and erase any but the one in use", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA, SAM], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.locator(".data-row")).toHaveCount(3);
  await expect(page.getByRole("button", { name: "Export data for Bea" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Erase Bea" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Erase Robert" })).toBeDisabled();
  await expect(dataRow(page, "Robert")).toContainText("You are using this profile. Switch to another first.");
});

test("exporting asks for a folder, then says what was written and how many notes", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA], activeProfile: ADMIN, dialogOpenResult: "C:\\Users\\test\\Exports" });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Export data for Bea" }).click();

  const status = page.locator(".your-data").getByRole("status");
  await expect(status).toContainText("Exported 2 saved notes for Bea");
  await expect(status).toContainText("jarvis-profile-export-20261015-120000.md");
  await expect(status).toContainText("jarvis-profile-export-20261015-120000.json");
  expect(await page.evaluate(() => window.__dataCalls)).toEqual([["export", "r5", "C:\\Users\\test\\Exports"]]);
});

test("cancelling the folder choice exports nothing", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA], activeProfile: ADMIN, dialogOpenResult: null });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Export data for Bea" }).click();

  await expect(page.locator(".your-data").getByRole("status")).toHaveCount(0);
  expect(await page.evaluate(() => window.__dataCalls || [])).toEqual([]);
});

test("a failed export is reported", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, BEA],
    activeProfile: ADMIN,
    dialogOpenResult: "C:\\Exports",
    dataMock: { failExport: true },
  });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Export data for Bea" }).click();

  await expect(page.locator(".your-data").getByRole("alert")).toContainText("could not be written");
});

test("an Adult can export their own data and has no erase and no other profile's row", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA], activeProfile: BEA, dialogOpenResult: "C:\\Exports" });
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.locator(".data-row")).toHaveCount(1);
  await expect(dataRow(page, "Bea")).toBeVisible();
  await expect(page.getByRole("button", { name: /Erase/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Export data for Bea" }).click();
  await expect(page.locator(".your-data").getByRole("status")).toContainText("Exported");
});

test("erasing needs the exact name typed, says what it does not touch, and removes the profile", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA, SAM], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Erase Bea" }).click();
  const confirm = page.getByRole("form", { name: "Confirm erasing Bea" });
  await expect(confirm).toContainText("It cannot be undone");
  await expect(confirm).toContainText("backup file made earlier");
  await expect(confirm).toContainText("notes shared by the household");
  const button = confirm.getByRole("button", { name: "Erase this profile and its notes" });
  await expect(button).toBeDisabled();

  await confirm.getByLabel("Type Bea to confirm").fill("bea");
  await expect(button).toBeDisabled();
  await confirm.getByLabel("Type Bea to confirm").fill("Bea");
  await expect(button).toBeEnabled();
  await button.click();

  await expect(page.locator(".your-data").getByRole("status")).toContainText("Bea was erased. 2 saved notes removed.");
  await expect(page.locator(".data-row")).toHaveCount(2);
  await expect(dataRow(page, "Bea")).toHaveCount(0);
  expect(await page.evaluate(() => window.__dataCalls)).toEqual([["erase", "r5", "Bea"]]);
});

test("the erased profile also disappears from the note-sharing list", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "Settings");
  await expect(sharingRow(page, "Bea")).toBeVisible();

  await page.getByRole("button", { name: "Erase Bea" }).click();
  await page.getByLabel("Type Bea to confirm").fill("Bea");
  await page.getByRole("button", { name: "Erase this profile and its notes" }).click();

  await expect(page.locator(".data-row", { hasText: "Bea" })).toHaveCount(0);
  await expect(sharingRow(page, "Bea")).toHaveCount(0);
});

test("cancelling the erase leaves the profile and sends nothing", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Erase Bea" }).click();
  await page.getByLabel("Type Bea to confirm").fill("Bea");
  await page.getByRole("form", { name: "Confirm erasing Bea" }).getByRole("button", { name: "Cancel" }).click();

  await expect(page.getByRole("form", { name: "Confirm erasing Bea" })).toHaveCount(0);
  await expect(dataRow(page, "Bea")).toBeVisible();
  expect(await page.evaluate(() => window.__dataCalls || [])).toEqual([]);
});

test("a refused erase is reported and the profile stays", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, BEA], activeProfile: ADMIN, dataMock: { failErase: true } });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Erase Bea" }).click();
  await page.getByLabel("Type Bea to confirm").fill("Bea");
  await page.getByRole("button", { name: "Erase this profile and its notes" }).click();

  await expect(page.locator(".your-data").getByRole("alert")).toContainText("could not be erased");
  await expect(dataRow(page, "Bea")).toBeVisible();
});

test("the privacy notice names the export and erasure rights that now exist, and what erasure leaves", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX], activeProfile: ALEX });
  await page.goto("/");
  await openView(page, "Settings");

  const notice = page.locator(".privacy-notice");
  await expect(notice).toContainText("Your rights over what is kept");
  await expect(notice).toContainText("exported to a readable file and a portable file");
  await expect(notice).toContainText("Erasing does not change notes shared by the household");
  await expect(notice).toContainText("no setting to keep it for ever");
});

// ---- WP5d: first-run setup ----

// What the backend reports when Ollama is not installed, install steps included.
const NOT_INSTALLED = {
  installed: false,
  running: false,
  version: null,
  models: [],
  activeModelInstalled: false,
  install: { url: "https://ollama.com/download", installed: false, steps: ["Open the Ollama download page."] },
};

const stepNow = (page) => page.getByRole("list", { name: "Setup steps" }).locator('[aria-current="step"]');

async function createFirstProfile(page, name = "Robert") {
  await page.getByPlaceholder("Your name").fill(name);
  await page.getByRole("button", { name: "Create profile" }).click();
}

async function setPinInForm(page, pin) {
  await page.getByLabel("New PIN (6 to 12 digits)").fill(pin);
  await page.getByLabel("The same PIN again").fill(pin);
}

test("first run walks profile, PIN, local AI, Claude and a summary, and each later step can be skipped", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [],
    activeProfile: null,
    ollama: { status: NOT_INSTALLED },
  });
  await page.goto("/");
  await expect(stepNow(page)).toContainText("Your profile");

  await createFirstProfile(page);
  await expect(stepNow(page)).toContainText("Administrator PIN");
  await expect(page.locator(".firstrun-card")).toContainText("safety features are not enforced");
  await page.getByRole("button", { name: "Do this later" }).click();

  await expect(stepNow(page)).toContainText("AI on this computer");
  await expect(page.locator(".local-ai-panel")).toBeVisible();
  await page.getByRole("button", { name: "Do this later" }).click();

  await expect(stepNow(page)).toContainText("Claude");
  await expect(page.locator(".privacy-notice")).toBeVisible();
  await expect(page.getByLabel("Claude API key")).toBeVisible();
  await page.getByRole("button", { name: "Skip for now" }).click();

  await expect(stepNow(page)).toContainText("Ready");
  const summary = page.getByRole("list", { name: "What is ready" });
  await expect(summary.locator('[data-item="profile"]')).toHaveAttribute("data-ready", "true");
  await expect(summary.locator('[data-item="pin"]')).toHaveAttribute("data-ready", "false");
  await expect(summary.locator('[data-item="pin"]')).toContainText("Safety features are not enforced");
  await expect(summary.locator('[data-item="model"]')).toHaveAttribute("data-ready", "false");
  await expect(summary.locator('[data-item="model"]')).toContainText("not ready yet");
  await expect(summary.locator('[data-item="claude"]')).toHaveAttribute("data-ready", "false");
  await expect(summary.locator('[data-item="claude"]')).toContainText("answers on this computer only");

  await page.getByRole("button", { name: "Start using JARVIS" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Set up JARVIS" })).toHaveCount(0);
  await expect(page.getByPlaceholder("Ask Guardian anything...")).toBeVisible();
  await expect.poll(() => railNames(page)).toEqual(VIEW_NAMES);
});

test("the summary reports a ready model and a saved key from the real state", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [], activeProfile: null });
  await page.goto("/");
  await createFirstProfile(page);
  await setPinInForm(page, "246810");
  await page.getByRole("button", { name: "Set PIN and continue" }).click();
  await expect(stepNow(page)).toContainText("AI on this computer");
  await page.getByRole("button", { name: "Continue" }).click();

  await page.getByLabel("Claude API key").fill("sk-ant-api03-AbCdEfGhIjKlMnOpQrStUvWxYz0123456789");
  await page.getByRole("button", { name: "Save key" }).click();
  await expect(page.locator(".claude-key-status")).toContainText("A key is saved on this computer.");
  await page.getByRole("button", { name: "Continue" }).click();

  const summary = page.getByRole("list", { name: "What is ready" });
  await expect(summary.locator('[data-item="model"]')).toHaveAttribute("data-ready", "true");
  await expect(summary.locator('[data-item="model"]')).toContainText("qwen3.5:4b");
  await expect(summary.locator('[data-item="claude"]')).toHaveAttribute("data-ready", "true");
  await expect(summary.locator('[data-item="pin"]')).toHaveAttribute("data-ready", "true");
});

test("a status that cannot be read is said so in the summary and never shown as ready", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [], activeProfile: null, ollamaFails: true });
  await page.goto("/");
  await createFirstProfile(page);
  await page.getByRole("button", { name: "Do this later" }).click();
  await expect(stepNow(page)).toContainText("AI on this computer");
  await page.getByRole("button", { name: "Do this later" }).click();
  await page.getByRole("button", { name: "Skip for now" }).click();

  const model = page.getByRole("list", { name: "What is ready" }).locator('[data-item="model"]');
  await expect(model).toContainText("could not be checked");
  await expect(model).toHaveAttribute("data-ready", "false");
});

test("a household that already has a profile is never shown first-run on its own", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN], activeProfile: ADMIN });
  await page.goto("/");

  await expect(page.getByPlaceholder("Ask Guardian anything...")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "Set up JARVIS" })).toHaveCount(0);
});

test("an Administrator can run setup again from Settings, starting after the profile step", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "Settings");

  await page.getByRole("button", { name: "Run setup again" }).click();

  await expect(page.getByRole("heading", { level: 1, name: "Set up JARVIS" })).toBeVisible();
  await expect(stepNow(page)).toContainText("Administrator PIN");
  await expect(page.getByPlaceholder("Your name")).toHaveCount(0);
  await page.getByRole("button", { name: "Do this later" }).click();
  await expect(stepNow(page)).toContainText("AI on this computer");
  await page.getByRole("button", { name: "Do this later" }).click();
  await page.getByRole("button", { name: "Skip for now" }).click();
  await page.getByRole("button", { name: "Start using JARVIS" }).click();
  await expect(page.getByPlaceholder("Ask Guardian anything...")).toBeVisible();
});

test("an Adult does not see Run setup again", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX], activeProfile: ALEX });
  await page.goto("/");
  await openView(page, "Settings");

  await expect(page.getByRole("button", { name: "Run setup again" })).toHaveCount(0);
});

test("no step can trap a person: with no Ollama and no key every step still moves on", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [],
    activeProfile: null,
    ollama: { status: NOT_INSTALLED },
    keyMock: { storeAvailable: false },
  });
  await page.goto("/");
  await createFirstProfile(page);
  await page.getByRole("button", { name: "Do this later" }).click();

  await expect(page.locator(".local-ai-panel")).toContainText("not installed");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.locator(".claude-key")).toContainText("no secure place to keep a key");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Start using JARVIS" }).click();

  await expect(page.getByPlaceholder("Ask Guardian anything...")).toBeVisible();
});

// --- ESR-0061 WP6a: the Administrator PIN (EIP-ESR0061-006 P1-P5, 6.3) -----------------------------------------

const PIN = "246810";

async function switchTo(page, name) {
  await page.getByRole("button", { name: "Switch Guardian profile" }).click();
  await page.getByRole("list", { name: "Other profiles" }).getByRole("button", { name: new RegExp(name) }).click();
}

const pinDialog = (page) => page.getByRole("dialog", { name: "Administrator PIN needed" });

test("a Child switching to the Administrator is asked for the PIN, and a wrong PIN changes nothing", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM, pinMock: { set: true, pin: PIN } });
  await page.goto("/");

  await switchTo(page, "Robert");
  const dialog = pinDialog(page);
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText("Robert");
  await expect(dialog.getByLabel("PIN")).toBeFocused();
  await expect(dialog.getByLabel("PIN")).toHaveAttribute("type", "password");

  await dialog.getByLabel("PIN").fill("111111");
  await dialog.getByRole("button", { name: "Switch" }).click();
  await expect(dialog.getByRole("alert")).toHaveText("That PIN is not right. Try again.");
  await expect(dialog.getByLabel("PIN")).toHaveValue("");
  await expect(page.locator(".profile-summary")).toContainText("Sam");

  await dialog.getByLabel("PIN").fill(PIN);
  await dialog.getByRole("button", { name: "Switch" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.locator(".profile-summary")).toContainText("Robert");
  expect(await page.evaluate(() => window.__pinState.calls)).toEqual(["select-with-pin", "select-with-pin"]);
});

test("the Switch button waits for a PIN of 6 to 12 digits, and letters cannot be typed", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  await switchTo(page, "Robert");
  const field = pinDialog(page).getByLabel("PIN");

  await field.fill("12a45");
  await expect(field).toHaveValue("1245");
  await expect(pinDialog(page).getByRole("button", { name: "Switch" })).toBeDisabled();
  await field.fill("123456");
  await expect(pinDialog(page).getByRole("button", { name: "Switch" })).toBeEnabled();
});

test("five wrong PINs lock the prompt and say how long to wait", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM, pinMock: { set: true, pin: PIN, lockSeconds: 30 } });
  await page.goto("/");
  await switchTo(page, "Robert");
  const dialog = pinDialog(page);
  for (let attempt = 0; attempt < 5; attempt += 1) {
    await dialog.getByLabel("PIN").fill("000000");
    await dialog.getByRole("button", { name: "Switch" }).click();
    await expect(dialog.getByLabel("PIN")).toBeEnabled();
  }
  await expect(dialog.getByTestId("pin-locked")).toContainText(/Too many wrong tries\. Try again in (30|29|28) seconds\./);
  await dialog.getByLabel("PIN").fill(PIN);
  await expect(dialog.getByRole("button", { name: "Switch" })).toBeDisabled();
});

test("a lock-out already running is shown as soon as the prompt opens", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM, pinMock: { set: true, pin: PIN } });
  await page.addInitScript(() => {
    window.__pinState = undefined;
  });
  await page.goto("/");
  await page.evaluate(() => {
    window.__pinState.lockedUntil = Date.now() + 45000;
  });
  await switchTo(page, "Robert");
  await expect(pinDialog(page).getByTestId("pin-locked")).toContainText(/Try again in 4\d seconds/);
});

test("Escape cancels the PIN prompt and focus returns to the profile button", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  await switchTo(page, "Robert");
  await expect(pinDialog(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(pinDialog(page)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toBeFocused();
  await expect(page.locator(".profile-summary")).toContainText("Sam");
});

test("Tab stays inside the PIN prompt", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  await switchTo(page, "Robert");
  await pinDialog(page).getByLabel("PIN").fill(PIN);
  for (let press = 0; press < 5; press += 1) {
    await page.keyboard.press("Tab");
    expect(await page.evaluate(() => Boolean(document.activeElement.closest(".pin-dialog")))).toBe(true);
  }
});

test("switches the rule leaves free never ask for the PIN", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, ALEX, SAM, GUEST], activeProfile: ADMIN, pinMock: { set: true, pin: PIN } });
  await page.goto("/");

  await switchTo(page, "Sam");
  await expect(page.locator(".profile-summary")).toContainText("Sam");
  await switchTo(page, "Visitor");
  await expect(page.locator(".profile-summary")).toContainText("Visitor");
  await switchTo(page, "Sam");
  await expect(page.locator(".profile-summary")).toContainText("Sam");
  await expect(pinDialog(page)).toHaveCount(0);

  await switchTo(page, "Alex");
  await expect(pinDialog(page)).toBeVisible();
});

test("with no PIN set, switching stays open as before", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM });
  await page.goto("/");
  await switchTo(page, "Robert");
  await expect(page.locator(".profile-summary")).toContainText("Robert");
  await expect(pinDialog(page)).toHaveCount(0);
});

test("an Administrator signing in is shown the PIN notices once", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: SAM,
    pinMock: {
      set: true,
      pin: PIN,
      notices: [
        { kind: "pinSet", at: "2026-11-07T10:00:00+00:00", byProfile: "Robert" },
        { kind: "wrongTries", count: 3, at: "2026-11-07T11:00:00+00:00" },
      ],
    },
  });
  await page.goto("/");
  await switchTo(page, "Robert");
  await pinDialog(page).getByLabel("PIN").fill(PIN);
  await pinDialog(page).getByRole("button", { name: "Switch" }).click();

  const notices = page.getByRole("region", { name: "About the Administrator PIN" });
  await expect(notices).toContainText("An Administrator PIN was set on");
  await expect(notices).toContainText("from the Robert profile");
  await expect(notices).toContainText("3 wrong PIN tries since an Administrator last signed in");
  await notices.getByRole("button", { name: "Dismiss" }).click();
  await expect(notices).toHaveCount(0);
});

// --- A PIN reset the next sign-in cannot hide (ESR-0063 WP2, EIP-ESR0063-002, EBG-0195) -------------------------

test("the PIN prompt tells anyone when the PIN was reset and that the PIN now was set after it", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: SAM,
    pinMock: {
      set: true,
      pin: "135792468",
      lastSetAt: "2026-12-01T13:05:00+00:00",
      lastResetAt: "2026-12-01T13:00:00+00:00",
      setAfterReset: true,
    },
  });
  await page.goto("/");
  await switchTo(page, "Robert");
  const facts = pinDialog(page).getByTestId("pin-facts");
  await expect(facts).toContainText("PIN set on");
  await expect(facts).toContainText("The PIN was reset from the command line on");
  await expect(facts).toContainText("someone who can use this computer may have reset it and set their own");
  await expect(facts).not.toContainText("135792468");
});

test("the PIN prompt shows no reset when there has been none", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: SAM,
    pinMock: { set: true, pin: PIN, lastSetAt: "2026-11-07T10:00:00+00:00" },
  });
  await page.goto("/");
  await switchTo(page, "Robert");
  const facts = pinDialog(page).getByTestId("pin-facts");
  await expect(facts).toContainText("PIN set on");
  await expect(facts).not.toContainText("reset");
});

test("a reset notice after a new PIN was set says so and points to the PIN history", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN],
    activeProfile: ADMIN,
    pinMock: {
      set: true,
      pin: PIN,
      notices: [
        { kind: "pinReset", at: "2026-12-01T13:00:00+00:00", pinSetAt: "2026-12-01T13:05:00+00:00", setAfterReset: true },
      ],
    },
  });
  await page.goto("/");
  const notices = page.getByRole("region", { name: "About the Administrator PIN" });
  await expect(notices).toContainText("A PIN has been set since, most recently set or changed on");
  await expect(notices).toContainText("look at the PIN history in Settings");
  await expect(notices).toContainText("every Administrator sign-in for 30 days");
});

test("Settings: the PIN history lists resets and a set after a reset, with wrong tries grouped", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: ADMIN,
    pinMock: {
      set: true,
      pin: PIN,
      recentResetAt: "2026-12-01T13:00:00+00:00",
      history: [
        { kind: "pinSet", at: "2026-12-01T13:05:00+00:00", firstAt: "2026-12-01T13:05:00+00:00", occurrences: 1, count: null, afterReset: true, byProfile: "Robert", forProfile: null },
        { kind: "pinReset", at: "2026-12-01T13:00:00+00:00", firstAt: "2026-12-01T13:00:00+00:00", occurrences: 1, count: null, afterReset: false, byProfile: null, forProfile: null },
        { kind: "wrongTries", at: "2026-11-30T20:00:00+00:00", firstAt: "2026-11-20T20:00:00+00:00", occurrences: 7, count: 21, afterReset: false, byProfile: null, forProfile: null },
        { kind: "childConsentGranted", at: "2026-11-10T09:00:00+00:00", firstAt: "2026-11-10T09:00:00+00:00", occurrences: 1, count: null, afterReset: false, byProfile: "Robert", forProfile: "Sam" },
      ],
    },
  });
  await page.goto("/");
  await openView(page, "Settings");
  const card = page.locator(".pin-history");
  await expect(card.getByRole("heading", { name: "PIN history" })).toBeVisible();
  await expect(card.getByTestId("pin-recent-reset")).toContainText("The PIN was reset from the command line on");
  const items = card.locator("li");
  await expect(items).toHaveCount(4);
  await expect(items.nth(0)).toContainText("PIN set after a reset");
  await expect(items.nth(0)).not.toContainText("Robert");
  await expect(items.nth(1)).toContainText("PIN reset from the command line");
  await expect(items.nth(2)).toContainText("21 wrong PIN tries between");
  await expect(items.nth(3)).toContainText("Robert allowed Sam to ask Claude");
});

test("Settings: each Change PIN box sits under its own label, one below another", async ({ page }) => {
  // EBG-0201: with no style, labels and boxes ran together on one line.
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: ADMIN, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  await openView(page, "Settings");
  const form = page.getByRole("form", { name: "Change the Administrator PIN" });
  let previousBottom = 0;
  for (const name of ["Current PIN", "New PIN (6 to 12 digits)", "The same new PIN again"]) {
    const label = await form.getByText(name, { exact: true }).boundingBox();
    const input = await form.getByLabel(name, { exact: true }).boundingBox();
    expect(label.y).toBeGreaterThanOrEqual(previousBottom);
    expect(input.y).toBeGreaterThanOrEqual(label.y + label.height);
    previousBottom = input.y + input.height;
  }
});

test("only an Administrator sees the PIN history", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX], activeProfile: ALEX });
  await page.goto("/");
  await openView(page, "Settings");
  await expect(page.locator(".settings-view")).toBeVisible();
  await expect(page.locator(".pin-history")).toHaveCount(0);
});

test("a fresh start with profiles but none signed in offers the profiles, and the Administrator needs the PIN", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: null, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  const chooser = page.getByRole("region", { name: "Choose a Guardian profile" });
  await expect(chooser).toBeVisible();
  await expect(page.getByPlaceholder("Your name")).toHaveCount(0);

  await chooser.getByRole("button", { name: /Robert/ }).click();
  await expect(pinDialog(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await chooser.getByRole("button", { name: /Sam/ }).click();
  await expect(page.locator(".profile-summary")).toContainText("Sam");
});

test("Settings: with no PIN the Administrator is warned and can set one", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "Settings");
  const section = page.locator(".admin-pin");
  await expect(section.getByTestId("no-pin-warning")).toContainText("safety features are not enforced");

  await setPinInForm(page, PIN);
  await page.getByLabel("The same PIN again").fill("246811");
  await expect(section).toContainText("The two PINs are not the same.");
  await expect(section.getByRole("button", { name: "Set PIN" })).toBeDisabled();
  await page.getByLabel("The same PIN again").fill(PIN);
  await section.getByRole("button", { name: "Set PIN" }).click();

  await expect(section).toContainText("A PIN is set.");
  await expect(section.getByTestId("no-pin-warning")).toHaveCount(0);
  await expect(section.getByLabel("Current PIN")).toBeVisible();
  expect(await page.evaluate(() => window.__pinState.pin)).toBe(PIN);
});

test("Settings: changing the PIN needs the current one", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN], activeProfile: ADMIN, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  await openView(page, "Settings");
  const section = page.locator(".admin-pin");

  await section.getByLabel("Current PIN").fill("999999");
  await section.getByLabel("New PIN (6 to 12 digits)").fill("13579135");
  await section.getByLabel("The same new PIN again").fill("13579135");
  await section.getByRole("button", { name: "Change PIN" }).click();
  await expect(section.getByRole("alert")).toHaveText("That PIN is not right. Try again.");
  await expect(section.getByLabel("Current PIN")).toHaveValue("");

  await section.getByLabel("Current PIN").fill(PIN);
  await section.getByLabel("New PIN (6 to 12 digits)").fill("13579135");
  await section.getByLabel("The same new PIN again").fill("13579135");
  await section.getByRole("button", { name: "Change PIN" }).click();
  await expect(section).toContainText("The PIN was changed.");
  expect(await page.evaluate(() => window.__pinState.pin)).toBe("13579135");
});

test("only an Administrator sees the PIN in Settings", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX], activeProfile: ALEX });
  await page.goto("/");
  await openView(page, "Settings");
  await expect(page.locator(".settings-view")).toBeVisible();
  await expect(page.locator(".admin-pin")).toHaveCount(0);
});
test("an Administrator already signed in when the app opens is shown the PIN notices", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN],
    activeProfile: ADMIN,
    pinMock: { set: false, notices: [{ kind: "pinReset", at: "2026-11-07T10:00:00+00:00" }] },
  });
  await page.goto("/");
  const notices = page.getByRole("region", { name: "About the Administrator PIN" });
  await expect(notices).toContainText("The Administrator PIN was reset from the command line on");
  expect(await page.evaluate(() => window.__pinState.notices.length)).toBe(0);
});

test("a Child signed in when the app opens is never shown the PIN notices", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: SAM,
    pinMock: { set: true, pin: PIN, notices: [{ kind: "pinReset", at: "2026-11-07T10:00:00+00:00" }] },
  });
  await page.goto("/");
  await expect(page.locator(".profile-summary")).toContainText("Sam");
  await expect(page.getByRole("region", { name: "About the Administrator PIN" })).toHaveCount(0);
  expect(await page.evaluate(() => window.__pinState.notices.length)).toBe(1);
});
// --- Adding a profile (WP6a, Programme Sponsor decision 7 November 2026) ------------------------------------------

test("an Administrator with a PIN adds a Child and stays signed in, and the Child then needs the PIN to come back", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN], activeProfile: ADMIN, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  await openView(page, "Settings");
  const section = page.locator(".add-profile");

  await section.getByLabel("Name").fill("Sam");
  await section.getByLabel("Household role").selectOption("Child");
  await section.getByRole("button", { name: "Add profile" }).click();
  await expect(section.getByRole("status")).toContainText("Sam (Child) was added. You are still signed in as yourself.");
  await expect(section.getByLabel("Name")).toHaveValue("");
  await expect(page.locator(".profile-summary")).toContainText("Robert");

  await switchTo(page, "Sam");
  await expect(page.locator(".profile-summary")).toContainText("Sam");
  await switchTo(page, "Robert");
  await expect(pinDialog(page)).toBeVisible();
});

test("with no PIN the add-profile form is not offered, and appears once a PIN is set", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN], activeProfile: ADMIN });
  await page.goto("/");
  await openView(page, "Settings");
  const section = page.locator(".add-profile");
  await expect(section.getByTestId("add-profile-needs-pin")).toBeVisible();
  await expect(section.getByRole("button", { name: "Add profile" })).toHaveCount(0);

  await setPinInForm(page, PIN);
  await page.locator(".admin-pin").getByRole("button", { name: "Set PIN" }).click();
  await expect(section.getByRole("button", { name: "Add profile" })).toBeVisible();
  await expect(section.getByTestId("add-profile-needs-pin")).toHaveCount(0);
});

test("an Adult does not see Add a profile", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX], activeProfile: ALEX, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  await openView(page, "Settings");
  await expect(page.locator(".settings-view")).toBeVisible();
  await expect(page.locator(".add-profile")).toHaveCount(0);
});

test("a refused add is reported and nothing is added", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN], activeProfile: ADMIN, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  await openView(page, "Settings");
  await page.evaluate(() => {
    window.__pinState.set = false;
  });
  const section = page.locator(".add-profile");
  await section.getByLabel("Name").fill("Sam");
  await section.getByRole("button", { name: "Add profile" }).click();
  await expect(section.getByRole("alert")).toHaveText("Set an Administrator PIN before adding profiles.");
  await page.getByRole("button", { name: "Switch Guardian profile" }).click();
  await expect(page.getByRole("list", { name: "Other profiles" })).toHaveCount(0);
});
// --- ESR-0061 WP6b: moderation of Child and Guest conversations -------------------------------------------------

test("a Child or Guest message box takes at most 1000 characters; an Adult's 4000", async ({ page }) => {
  for (const [profile, limit] of [
    [SAM, "1000"],
    [GUEST, "1000"],
    [ALEX, "4000"],
  ]) {
    const context = await page.context().browser().newContext();
    const tab = await context.newPage();
    await mockTauriIpc(tab, { profiles: [ADMIN, profile], activeProfile: profile });
    await tab.goto("/");
    await expect(tab.getByPlaceholder("Ask Guardian anything...")).toHaveAttribute("maxlength", limit);
    await context.close();
  }
});

test("a blocked turn shows the fixed reply, with no model label and no offer to ask Claude", async ({ page }) => {
  const fixed = "I can't help with that one. You could ask a grown-up.";
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM, orbMock: { blocked: fixed } });
  await page.goto("/");
  await page.getByPlaceholder("Ask Guardian anything...").fill("something");
  await page.getByPlaceholder("Ask Guardian anything...").press("Enter");
  await expect(page.getByText(fixed)).toBeVisible();
  await expect(page.getByText("qwen3.5:4b")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Claude/ })).toHaveCount(0);
});

test("the Local AI panel offers the safety checker, and says what happens without it", async ({ page }) => {
  const classifier = {
    tag: "llama-guard3:1b",
    label: "Llama Guard 3 1B (safety checker for Child and Guest profiles)",
    downloadGb: 1.5,
    note: "Checks what a Child or Guest asks and what they are told. Runs on the processor.",
    installed: false,
  };
  await mockTauriIpc(page, { ollama: { classifier } });
  await page.goto("/");
  await openView(page, "AI models");
  const row = page.getByTestId("safety-checker");
  await expect(row).toContainText("Safety checker for Child and Guest profiles");
  await expect(row).toContainText("it asks them to ask a grown-up");
  await row.getByRole("button", { name: "Download safety checker" }).click();
  await expect.poll(() => page.evaluate(() => window.__ollamaCalls)).toContainEqual(["pull", "llama-guard3:1b"]);
});
// --- ESR-0061 WP6c: Claude for a Child (EIP-ESR0061-006 C1, C2, 6.6) --------------------------------------------

test("an Administrator allows a child to ask Claude from Settings, and can turn it off", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: ADMIN, pinMock: { set: true, pin: PIN }, claude: {} });
  await page.goto("/");
  await openView(page, "Settings");
  const section = page.locator(".child-claude");
  await expect(section.getByRole("heading", { name: "Claude for a child" })).toBeVisible();
  await expect(section).toContainText("might include their name");
  await expect(section).toContainText("Their saved notes are not sent themselves, but something JARVIS said using them");
  await expect(section).toContainText("up to six");
  // ESR-0062 WP5 (L1): the public page's address, as text a parent can select.
  await expect(page.getByTestId("privacy-page-address")).toHaveText(
    "Read Children and privacy before you agree: https://rmcneill2828-art.github.io/AI-Project/",
  );
  await expect(page.getByTestId("consent-status-p2")).toHaveText("Off.");

  await section.getByRole("button", { name: "Allow Sam to ask Claude" }).click();
  await expect(page.getByTestId("consent-status-p2")).toHaveText(
    "Allowed by Robert. Waiting for Sam to say they understand.",
  );
  await section.getByRole("button", { name: "Turn off for Sam" }).click();
  await expect(page.getByTestId("consent-status-p2")).toHaveText("Off.");
  expect(await page.evaluate(() => window.__consentState.calls)).toEqual([
    ["record_consent", "p2"],
    ["revoke_consent", "p2"],
  ]);
});

test("without a PIN, allowing a child is refused with the reason", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: ADMIN, pinMock: { set: false }, claude: {} });
  await page.goto("/");
  await openView(page, "Settings");
  await page.getByRole("button", { name: "Allow Sam to ask Claude" }).click();
  await expect(page.locator(".child-claude").getByRole("alert")).toHaveText(/Set the Administrator PIN first/);
});

test("a child sees nothing about Claude until allowed, then says they understand and can ask", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: SAM,
    pinMock: { set: true, pin: PIN },
    claude: { offerReason: "research_cue" },
    consentMock: { p2: { recorded: true, recordedBy: "Robert" } },
  });
  await page.goto("/");
  const card = page.locator(".child-acknowledgement");
  await expect(card.getByRole("heading", { name: "You can ask Claude" })).toBeVisible();
  await expect(card).toContainText("It is not a person");
  await expect(card).toContainText("might include your name, or something JARVIS said using your notes");
  await expect(page.getByRole("button", { name: "Ask Claude" })).toHaveCount(0);

  await card.getByRole("button", { name: "I understand" }).click();
  await expect(card).toHaveCount(0);

  await sendMessage(page, "research volcanoes");
  await page.getByRole("button", { name: "Review and ask Claude" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Your saved memory notes will not be sent.");
  await expect(dialog).toContainText("Your recent conversation might include your name, or something JARVIS said using your notes.");
  await dialog.getByRole("button", { name: "Send to Claude" }).click();
  await expect(page.locator(".conversation-message.guardian").last()).toContainText("Claude says");
});

test("a child with no consent sees no card and no Claude controls", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: SAM,
    pinMock: { set: true, pin: PIN },
    claude: { offerReason: "research_cue" },
  });
  await page.goto("/");
  await sendMessage(page, "research volcanoes");
  await expect(page.locator(".child-acknowledgement")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Claude/ })).toHaveCount(0);
});
// --- ESR-0061 WP6d: the Child's first-use explanation and Children and safety (EIP-ESR0061-006 D1, 6.7) -----------

test("a child sees the first-use explanation instead of the conversation until they say they understand", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM, disclosureMock: ["p2"] });
  await page.goto("/");
  const page1 = page.locator(".child-disclosure");
  await expect(page1.getByRole("heading", { name: "Before you start" })).toBeVisible();
  await expect(page1).toContainText("JARVIS is an AI, not a person, and it can make mistakes.");
  await expect(page1).toContainText("but not your words");
  await expect(page1).toContainText("built with Llama");
  await expect(page.getByRole("textbox")).toHaveCount(0);

  await page1.getByRole("button", { name: "I understand" }).click();
  await expect(page1).toHaveCount(0);
  await sendMessage(page, "hello");
  expect(await page.evaluate(() => window.__disclosureState.calls)).toEqual(["p2"]);
});

test("an acknowledged child, and every other role, go straight to the conversation", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: ADMIN, disclosureMock: ["p2"] });
  await page.goto("/");
  await expect(page.locator(".child-disclosure")).toHaveCount(0);
  await sendMessage(page, "hello");
});

test("the explanation comes before the Claude card for a child who is allowed to ask Claude", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: SAM,
    pinMock: { set: true, pin: PIN },
    claude: {},
    consentMock: { p2: { recorded: true, recordedBy: "Robert" } },
    disclosureMock: ["p2"],
  });
  await page.goto("/");
  await expect(page.locator(".child-disclosure")).toBeVisible();
  await expect(page.locator(".child-acknowledgement")).toHaveCount(0);
  await page.locator(".child-disclosure").getByRole("button", { name: "I understand" }).click();
  await expect(page.locator(".child-acknowledgement").getByRole("heading", { name: "You can ask Claude" })).toBeVisible();
});

test("Children and safety shows the checker, the Llama attribution and counts of stopped turns, never words", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM, GUEST],
    activeProfile: ADMIN,
    pinMock: { set: true, pin: PIN },
    ollama: { status: { classifier: { model: "llama-guard3:1b", installed: true } } },
    safetyMock: {
      p2: [
        { day: "2026-11-07", category: "violent_crimes", direction: "input", count: 2 },
        { day: "2026-11-06", category: "self_harm", direction: "output", count: 1 },
        { day: "2026-11-05", category: "checker_instructions", direction: "input", count: 1 },
      ],
    },
  });
  await page.goto("/");
  await openView(page, "Settings");
  const section = page.locator(".children-safety");
  await expect(section.getByRole("heading", { name: "Children and safety", level: 2 })).toBeVisible();
  await expect(page.getByTestId("safety-checker-state")).toHaveText("The safety checker is installed and ready.");
  await expect(page.getByTestId("llama-attribution")).toContainText("built with Llama");
  await expect(page.getByTestId("llama-attribution")).toContainText("llama.com/llama3_2/license");
  // The Claude rows (WP6c) now live inside this section.
  await expect(section.getByRole("heading", { name: "Claude for a child" })).toBeVisible();

  const sam = page.getByTestId("safety-p2");
  await expect(sam.getByRole("row")).toHaveCount(4);
  await expect(sam.getByRole("row").nth(1)).toContainText("2026-11-07");
  await expect(sam.getByRole("row").nth(1)).toContainText("Violence or violent crime");
  await expect(sam.getByRole("row").nth(1)).toContainText("their message");
  await expect(sam.getByRole("row").nth(2)).toContainText("Self-harm or suicide");
  await expect(sam.getByRole("row").nth(2)).toContainText("JARVIS's reply");
  // ESR-0063 WP3: the new label, named plainly and without accusing.
  await expect(sam.getByRole("row").nth(3)).toContainText("Text that looks like the safety checker's own instructions");
  await expect(page.getByTestId("safety-r4")).toContainText("Nothing has been stopped.");
});

test("Children and safety says plainly when the safety checker is missing", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: ADMIN, pinMock: { set: true, pin: PIN } });
  await page.goto("/");
  await openView(page, "Settings");
  await expect(page.getByTestId("safety-checker-state")).toContainText("not installed");
  await expect(page.getByTestId("safety-checker-state")).toContainText("refused until it is");
});

// --- ESR-0063 WP10: the safety checker must be the one JARVIS knows (EIP-ESR0063-010 C5-C9) ---------------------

const CHECKER_ROW = {
  tag: "llama-guard3:1b",
  label: "Llama Guard 3 1B (safety checker for Child and Guest profiles)",
  downloadGb: 1.5,
  note: "Checks what a Child or Guest asks and what they are told. Runs on the processor.",
};
const CHANGED_CHECKER = {
  model: "llama-guard3:1b",
  installed: false,
  state: "different",
  reason: null,
  needsUpdate: false,
  offer: "download_again",
  addressIgnored: false,
};

test("a changed safety checker is named plainly, and only an Administrator can download it again", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, ALEX],
    activeProfile: ADMIN,
    pinMock: { set: true, pin: PIN },
    ollama: { classifier: { ...CHECKER_ROW, ...CHANGED_CHECKER } },
  });
  await page.goto("/");
  await openView(page, "AI models");
  const row = page.getByTestId("safety-checker");
  await expect(row).toContainText("not the one JARVIS knows");
  await expect(row).toContainText("Children and guests get no answers until it is downloaded again");
  await row.getByRole("button", { name: "Download again" }).click();
  await expect.poll(() => page.evaluate(() => window.__ollamaCalls)).toContainEqual(["pull", "llama-guard3:1b"]);
});

test("an Adult sees the changed checker but cannot download it", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, ALEX], activeProfile: ALEX, ollama: { classifier: { ...CHECKER_ROW, ...CHANGED_CHECKER } } });
  await page.goto("/");
  await openView(page, "AI models");
  const row = page.getByTestId("safety-checker");
  await expect(row).toContainText("not the one JARVIS knows");
  await expect(row.getByRole("button", { name: "Download again" })).toHaveCount(0);
  await expect(row).toContainText("Only an Administrator can download the safety checker.");
});

test("a checker that still differs after downloading asks for an update and offers no loop", async ({ page }) => {
  await mockTauriIpc(page, {
    ollama: { classifier: { ...CHECKER_ROW, ...CHANGED_CHECKER, needsUpdate: true, offer: null, addressIgnored: true } },
  });
  await page.goto("/");
  await openView(page, "AI models");
  const row = page.getByTestId("safety-checker");
  await expect(row).toContainText("JARVIS needs an update to use this safety checker");
  await expect(row.getByRole("button")).toHaveCount(0);
  await expect(row).toContainText("the safety checker uses Ollama on this computer");
});

test("an Administrator is warned about a changed checker at start, and Children and safety names it", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: ADMIN,
    pinMock: { set: true, pin: PIN },
    ollama: { status: { classifier: CHANGED_CHECKER } },
    safetyMock: { p2: [{ day: "2026-12-21", category: "checker_changed", direction: "input", count: 1 }] },
  });
  await page.goto("/");
  const warning = page.getByTestId("checker-warning");
  await expect(warning).toContainText("not the one JARVIS knows");
  await expect(warning).toContainText("under AI models");
  await openView(page, "Settings");
  await expect(page.getByTestId("safety-checker-state")).toContainText("not the one JARVIS knows");
  await expect(page.getByTestId("safety-p2")).toContainText(
    "Not checked: the safety checker on this computer had been changed",
  );
  await warning.getByRole("button", { name: "Dismiss" }).click();
  await expect(page.getByTestId("checker-warning")).toHaveCount(0);
});

test("a Child is never shown the checker warning", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, SAM], activeProfile: SAM, ollama: { status: { classifier: CHANGED_CHECKER } } });
  await page.goto("/");
  await expect(page.getByPlaceholder("Ask Guardian anything...")).toBeVisible();
  await expect(page.getByTestId("checker-warning")).toHaveCount(0);
});

test("an unusual data location is noticed without saying where", async ({ page }) => {
  await mockTauriIpc(page, { orbMock: { platform: { unusualDataLocation: true } } });
  await page.goto("/");
  const notice = page.getByTestId("data-location-notice");
  await expect(notice).toContainText("somewhere other than the usual place");
  await notice.getByRole("button", { name: "Dismiss" }).click();
  await expect(page.getByTestId("data-location-notice")).toHaveCount(0);
});

// Antigravity implementation review (WP10): M2, M3 and L2.

test("the checker card, warning and Children and safety follow the checker even when the conversation's Ollama is not running", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, SAM],
    activeProfile: ADMIN,
    pinMock: { set: true, pin: PIN },
    ollama: {
      status: { installed: true, running: false, models: [], activeModelInstalled: false, classifier: { ...CHANGED_CHECKER, addressIgnored: true } },
      classifier: { ...CHECKER_ROW, ...CHANGED_CHECKER, addressIgnored: true },
    },
  });
  await page.goto("/");
  await expect(page.getByTestId("checker-warning")).toContainText("not the one JARVIS knows");
  await openView(page, "AI models");
  const row = page.getByTestId("safety-checker");
  await expect(row).toContainText("not the one JARVIS knows");
  await expect(row).toContainText("the safety checker uses Ollama on this computer");
  await expect(row.getByRole("button", { name: "Download again" })).toBeVisible();
  await openView(page, "Settings");
  await expect(page.getByTestId("safety-checker-state")).toContainText("not the one JARVIS knows");
});

test("an Adult is not offered Cancel for a safety checker download", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN, ALEX],
    activeProfile: ALEX,
    ollama: {
      status: { pull: { active: true, model: "llama-guard3:1b", completed: 10, total: 100, status: "pulling" } },
      classifier: CHECKER_ROW,
    },
  });
  await page.goto("/");
  await openView(page, "AI models");
  await expect(page.getByRole("progressbar", { name: "Model download progress" })).toBeVisible();
  await expect(page.locator(".local-ai-panel").getByRole("button", { name: "Cancel download" })).toHaveCount(0);
});

test("an unusual data location is shown during first setup, before any profile exists", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [], activeProfile: null, orbMock: { platform: { unusualDataLocation: true } } });
  await page.goto("/");
  await expect(page.getByTestId("data-location-notice")).toContainText("somewhere other than the usual place");
});

test("Settings says in one line when the data location is unusual", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [ADMIN],
    activeProfile: ADMIN,
    pinMock: { set: true, pin: PIN },
    orbMock: { platform: { unusualDataLocation: true } },
  });
  await page.goto("/");
  await openView(page, "Settings");
  await expect(page.getByTestId("data-location-line")).toContainText("somewhere other than the usual place");
});

test("an Adult does not see Children and safety", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ADMIN, ALEX, SAM], activeProfile: ALEX });
  await page.goto("/");
  await openView(page, "Settings");
  await expect(page.locator(".children-safety")).toHaveCount(0);
});

// --- The idle lock (ESR-0062 WP2, EIP-ESR0062-002 L2-L4) ------------------------------------

const lockNotice = (page) => page.locator(".lock-notice");

test("the backend signing out an idle Adult clears the screen and says why", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: ALEX });
  await page.goto("/");
  await sendMessage(page, "a private question");
  await page.getByPlaceholder("Ask Guardian anything...").fill("unsent draft");

  await page.evaluate(() => window.__lockSession(true));

  await expect(lockNotice(page)).toHaveText("Signed out after 15 minutes without use. Choose a profile to continue.");
  await expect(page.locator(".conversation-message")).toHaveCount(0);
  await expect(page.getByPlaceholder("Ask Guardian anything...")).toHaveValue("");
  await expect(page.getByRole("region", { name: "Choose a Guardian profile" })).toBeVisible();
});

test("a lock missed while the window was in the background is caught when it is focused again", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: ALEX });
  await page.goto("/");
  await sendMessage(page, "a private question");

  await page.evaluate(() => {
    window.__lockSession(false);
    window.dispatchEvent(new Event("focus"));
  });

  await expect(lockNotice(page)).toBeVisible();
  await expect(page.locator(".conversation-message")).toHaveCount(0);
});

test("a person's use is reported, at most once a minute", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: ALEX });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Alex");

  for (let press = 0; press < 5; press += 1) await page.keyboard.press("Shift");

  await expect.poll(() => page.evaluate(() => (window.__sessionCalls || []).filter((c) => c === "session_activity").length)).toBe(1);
});

test("a Child's screen sends no activity and no idle checks", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: SAM });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Sam");

  await page.keyboard.press("Shift");
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await page.waitForTimeout(300);

  expect(await page.evaluate(() => window.__sessionCalls || [])).toEqual([]);
});

test("choosing a profile after nobody was signed in clears what was typed before", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [ALEX, SAM], activeProfile: ALEX });
  await page.goto("/");
  await page.evaluate(() => window.__lockSession(true));
  await expect(lockNotice(page)).toBeVisible();
  await page.getByPlaceholder("Ask Guardian anything...").fill("typed with nobody signed in");

  await page.getByRole("region", { name: "Choose a Guardian profile" }).getByRole("button", { name: /Sam/ }).click();

  await expect(page.getByRole("button", { name: "Switch Guardian profile" })).toContainText("Sam");
  await expect(page.getByPlaceholder("Ask Guardian anything...")).toHaveValue("");
  await expect(lockNotice(page)).toHaveCount(0);
});

// --- Voice setup (ESR-0062 WP3, EIP-ESR0062-003 V8) ---------------------------------------------------------------

const VOICE_ADMIN = { id: "a1", displayName: "Robert", role: "Administrator", createdAt: "2026-01-01T00:00:00Z" };

test("an Administrator can download a voice and watch it come on", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [VOICE_ADMIN], activeProfile: VOICE_ADMIN });
  await page.goto("/");
  await openView(page, "AI models");
  const panel = page.getByTestId("voice-panel");
  await expect(panel.getByRole("heading", { name: "Voice" })).toBeVisible();
  const listening = panel.getByTestId("voice-whisper-base.en");
  await expect(listening.getByRole("status")).toHaveText("Not downloaded");
  await expect(page.getByRole("button", { name: "Speak a message" })).toHaveCount(0);

  await listening.getByRole("button", { name: /^Download \(141 MB\)$/ }).click();
  await expect(page.getByRole("progressbar", { name: "Voice download progress" })).toBeVisible();
  expect(await page.evaluate(() => window.__voiceCalls)).toEqual([["download", "whisper-base.en"]]);

  await page.evaluate(() =>
    window.__emit("jarvis://notification", {
      method: "voice.downloadProgress",
      params: { model: "whisper-base.en", state: "downloading", receivedBytes: 73884755, totalBytes: 147769510 },
    }),
  );
  await expect(panel.getByText("50%")).toBeVisible();

  // The backend finishes, checks and loads the model, then says it is on.
  await page.evaluate(() => {
    const entry = window.__voiceState.models.find((model) => model.key === "whisper-base.en");
    entry.state = "on";
    window.__voiceState.download = { ...window.__voiceState.download, active: false, outcome: "completed" };
    window.__platformOverride = { transcriptionAvailable: true };
    window.__emit("jarvis://notification", {
      method: "voice.downloadProgress",
      params: { model: "whisper-base.en", state: "completed", receivedBytes: 147769510, totalBytes: 147769510 },
    });
    window.__emit("jarvis://notification", { method: "voice.changed", params: { model: "whisper-base.en", state: "on" } });
  });

  await expect(listening.getByRole("status")).toHaveText("On");
  await expect(listening.getByRole("button")).toHaveCount(0);
  await expect(page.getByRole("progressbar", { name: "Voice download progress" })).toHaveCount(0);
  // The microphone appears without a restart.
  await openView(page, "Guardian");
  await expect(page.getByRole("button", { name: "Speak a message" })).toBeVisible();
});

test("an Adult can download a voice too, and cancel it", async ({ page }) => {
  const adult = { id: "u1", displayName: "Sam", role: "Adult", createdAt: "2026-01-01T00:00:00Z" };
  await mockTauriIpc(page, { profiles: [VOICE_ADMIN, adult], activeProfile: adult });
  await page.goto("/");
  await openView(page, "AI models");
  const speaking = page.getByTestId("voice-kokoro");

  await speaking.getByRole("button", { name: /^Download \(337 MB\)$/ }).click();
  await page.getByTestId("voice-panel").getByRole("button", { name: "Cancel download" }).click();

  await expect(speaking.getByRole("status")).toHaveText("Not downloaded");
  expect(await page.evaluate(() => window.__voiceCalls)).toEqual([["download", "kokoro"], ["cancel"]]);
});

test("a failed voice download says why and offers it again", async ({ page }) => {
  await mockTauriIpc(page, { profiles: [VOICE_ADMIN], activeProfile: VOICE_ADMIN });
  await page.goto("/");
  await openView(page, "AI models");
  const speaking = page.getByTestId("voice-kokoro");
  await speaking.getByRole("button", { name: /^Download/ }).click();

  await page.evaluate(() => {
    window.__voiceState.models.find((model) => model.key === "kokoro").state = "missing";
    window.__voiceState.download = { ...window.__voiceState.download, active: false, outcome: "failed" };
    window.__emit("jarvis://notification", {
      method: "voice.downloadProgress",
      params: { model: "kokoro", state: "failed", receivedBytes: 10, totalBytes: 353746785, message: "The download was damaged. Try again." },
    });
  });

  await expect(page.getByTestId("voice-panel").getByRole("alert")).toHaveText("The download was damaged. Try again.");
  await expect(speaking.getByRole("button", { name: /^Download/ })).toBeEnabled();
});

test("a damaged or unstartable voice offers a fresh download", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [VOICE_ADMIN],
    activeProfile: VOICE_ADMIN,
    voiceMock: { models: { kokoro: { state: "damaged" }, "whisper-base.en": { state: "failed" } } },
  });
  await page.goto("/");
  await openView(page, "AI models");

  await expect(page.getByTestId("voice-kokoro").getByRole("status")).toHaveText(
    "The files are damaged. Download again to fix this.",
  );
  await expect(page.getByTestId("voice-kokoro").getByRole("button", { name: /^Download again/ })).toBeVisible();
  await expect(page.getByTestId("voice-whisper-base.en").getByRole("button", { name: /^Download again/ })).toBeVisible();
});

test("a voice set by a developer setting is shown but not downloaded here", async ({ page }) => {
  await mockTauriIpc(page, {
    profiles: [VOICE_ADMIN],
    activeProfile: VOICE_ADMIN,
    voiceMock: { models: { kokoro: { state: "on", fromEnvironment: true } } },
  });
  await page.goto("/");
  await openView(page, "AI models");
  const speaking = page.getByTestId("voice-kokoro");

  await expect(speaking.getByText("Set by a developer setting, which overrides this screen.")).toBeVisible();
  await expect(speaking.getByRole("button")).toHaveCount(0);
});
