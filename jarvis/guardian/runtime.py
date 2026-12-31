"""Guardian runtime foundation."""

import logging
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

from jarvis.agents.contracts import AgentRequest
from jarvis.guardian.cognitive_core import GuardianCognitiveCore
from jarvis.guardian.config import GuardianRuntimeConfig
from jarvis.guardian.diagnostics import GuardianDiagnosticEvent
from jarvis.guardian.state import GuardianRuntimeState
from jarvis.guardian.status import GuardianRuntimeStatus
from jarvis.interfaces.claude_key import ClaudeKeyManager
from jarvis.interfaces.conversation import (
    ConversationProvider,
    ConversationRequest,
    ConversationResponse,
    ModerationBlock,
)
from jarvis.interfaces.escalation import NOT_AVAILABLE_RESPONSE, MeteredCloudConversationProvider
from jarvis.interfaces.model_warmup import KeepAlive
from jarvis.interfaces.moderation import (
    GUEST_SAFETY_LAYER,
    INPUT,
    MODERATED_ROLES,
    OUTPUT,
    TURN_MODERATION_SECONDS,
    UNCHECKED,
    ModerationService,
    ModerationVerdict,
    blocked_text,
    child_safety_layer,
)
from jarvis.interfaces.ollama_setup import OllamaSetup
from jarvis.interfaces.retention import RetentionService
from jarvis.interfaces.sentinel_agent import AgentOutcome, SentinelGatedAgentService
from jarvis.interfaces.voice import (
    NOT_CONNECTED_MESSAGE as SPEECH_NOT_CONNECTED_MESSAGE,
)
from jarvis.interfaces.voice import (
    NOT_RUNNING_MESSAGE as SPEECH_NOT_RUNNING_MESSAGE,
)
from jarvis.interfaces.voice import (
    STATUS_NOT_CONNECTED,
    STATUS_NOT_RUNNING,
    TRANSCRIPTION_NOT_CONNECTED_MESSAGE,
    GuardianSpeechProvider,
    GuardianTranscriptionProvider,
    SpeechOutcome,
    TranscriptionOutcome,
)
from jarvis.interfaces.voice_setup import VoiceSetup
from jarvis.memory.service import PendingMemoryRequest, PersonalMemoryService
from jarvis.memory.store import ConsentDecisionRecord, PersonalMemoryRecord
from jarvis.services import JarvisService, ServiceHealth, ServiceStatus
from jarvis.shared.errors import ClientFacingRuntimeError

logger = logging.getLogger(__name__)

NOT_CONNECTED_RESPONSE = "Guardian has no conversation provider connected."
NOT_RUNNING_RESPONSE = "Guardian runtime is not running."
NO_MEMORY_SERVICE_RESPONSE = "Guardian has no memory service connected."
AGENT_NOT_CONNECTED_MESSAGE = "Guardian has no agent service connected."
AGENT_NOT_RUNNING_MESSAGE = "Guardian runtime is not running."


class GuardianRuntime:
    """Minimum executable runtime boundary for Guardian."""

    def __init__(
        self,
        config: GuardianRuntimeConfig | None = None,
        conversation_provider: ConversationProvider | None = None,
        memory_service: PersonalMemoryService | None = None,
        speech_provider: GuardianSpeechProvider | None = None,
        transcription_provider: GuardianTranscriptionProvider | None = None,
        agent_service: SentinelGatedAgentService | None = None,
        escalation_provider: MeteredCloudConversationProvider | None = None,
        ollama_setup: OllamaSetup | None = None,
        voice_setup: VoiceSetup | None = None,
        claude_keys: ClaudeKeyManager | None = None,
        retention: RetentionService | None = None,
        moderation: ModerationService | None = None,
        keep_alive: KeepAlive | None = None,
    ) -> None:
        self._config = config or GuardianRuntimeConfig()
        # What JARVIS has asked Ollama to keep loaded, let go on closing
        # (ESR-0063 WP12, EBG-0213). None in tests that do not exercise it.
        self._keep_alive = keep_alive
        # The classifier for Child and Guest conversations (ESR-0061 WP6b). None
        # means no check is possible, so those conversations fail closed (M3).
        self._moderation = moderation
        # Where the Claude key comes from and how the app changes it (ESR-0061
        # WP5a). None in tests that do not exercise it.
        self._claude_keys = claude_keys
        # Audit retention (ESR-0061 WP5b). None in tests that do not exercise it.
        self._retention = retention
        # The cloud route's provider (ESR-0061 WP3b). Used only by escalate(),
        # which only a confirmed escalation reaches - never by converse().
        self._escalation_provider = escalation_provider
        # Local model setup: status, recommendation, downloads (ESR-0061 WP3c).
        self._ollama_setup = ollama_setup
        # Voice setup: checking, loading and downloading the voice models
        # (ESR-0062 WP3). It installs each provider through the setters below.
        self._voice_setup = voice_setup
        # A provider may be installed from a background thread while the slow
        # lane is speaking; each swap is one assignment under this lock, and
        # speak() and transcribe() read the provider once (EIP-ESR0062-003 V5).
        self._voice_lock = threading.Lock()
        self._conversation_provider = conversation_provider
        self._memory_service = memory_service
        self._speech_provider = speech_provider
        self._transcription_provider = transcription_provider
        self._agent_service = agent_service
        # One Cognitive Core per profile (EBG-0132, ESR-0059 WP13), keyed by
        # profile id (None when no profile is selected), so one profile's
        # recent conversation never reaches another profile's turns.
        self._cognitive_cores: dict[str | None, GuardianCognitiveCore] = {}
        self._state = GuardianRuntimeState.STOPPED
        provider_capabilities = (
            ("guardian.conversation",)
            if conversation_provider is not None
            else ("future-provider-selection",)
        )
        self._services: dict[str, JarvisService] = {
            "Guardian Runtime": JarvisService(
                name="Guardian Runtime",
                status=ServiceStatus.OFFLINE,
                health=ServiceHealth.UNKNOWN,
                capabilities=("guardian.lifecycle", "guardian.diagnostics"),
            ),
            "Guardian Memory Boundary": JarvisService(
                name="Guardian Memory Boundary",
                status=ServiceStatus.UNAVAILABLE,
                health=ServiceHealth.UNKNOWN,
                capabilities=("future-guardian-memory",),
            ),
            "Guardian Provider Boundary": JarvisService(
                name="Guardian Provider Boundary",
                status=ServiceStatus.UNAVAILABLE,
                health=ServiceHealth.UNKNOWN,
                capabilities=provider_capabilities,
            ),
        }
        self._diagnostics: list[GuardianDiagnosticEvent] = [
            GuardianDiagnosticEvent(
                name="guardian.initialised",
                state=self._state,
                message="Guardian runtime foundation initialised.",
                health=self._runtime_health(),
            )
        ]

    @property
    def config(self) -> GuardianRuntimeConfig:
        """Return Guardian runtime configuration."""

        return self._config

    @property
    def transcription_available(self) -> bool:
        """Return whether a transcription provider is connected.

        Lets a caller (the `platform.status` RPC method) check capability
        availability before offering speech input at all, rather than only
        after attempting it - unlike speech output, activating a
        microphone is itself a privacy-relevant act this codebase's own
        EIP-ESR0047-001 Section 5.2 design requires the capability to be
        genuinely absent, not merely fail after the fact, when
        unconfigured (Engineering Reviewer finding, WP6).
        """

        return self._transcription_provider is not None

    @property
    def speech_available(self) -> bool:
        """Return whether a speech output provider is connected (ESR-0061 WP4b).

        The twin of `transcription_available`, so the interface can say whether
        Voice output exists instead of guessing from a failed attempt.
        """

        return self._speech_provider is not None

    def start(self) -> GuardianRuntimeState:
        """Start the Guardian runtime foundation without enabling future intelligence."""

        self._state = GuardianRuntimeState.STARTING
        self._record("guardian.starting", "Guardian runtime foundation starting.")
        runtime_service = self._services["Guardian Runtime"]
        runtime_service.status = ServiceStatus.ONLINE
        runtime_service.health = ServiceHealth.HEALTHY
        if self._conversation_provider is not None:
            provider_service = self._services["Guardian Provider Boundary"]
            provider_service.status = ServiceStatus.ONLINE
            provider_service.health = ServiceHealth.HEALTHY
            self._record(
                "guardian.provider_connected",
                f"Guardian provider boundary connected: {self._conversation_provider.name}.",
            )
        if self._memory_service is not None:
            memory_service = self._services["Guardian Memory Boundary"]
            memory_service.status = ServiceStatus.ONLINE
            memory_service.health = ServiceHealth.HEALTHY
            self._record(
                "guardian.memory_connected",
                "Guardian memory boundary connected: Personal Memory service.",
            )
        self._state = GuardianRuntimeState.RUNNING
        self._record("guardian.running", "Guardian runtime foundation running.")
        logger.info("Guardian runtime foundation started.")
        return self._state

    def stop(self) -> GuardianRuntimeState:
        """Stop the Guardian runtime foundation."""

        self._services["Guardian Runtime"].stop()
        if self._conversation_provider is not None:
            self._services["Guardian Provider Boundary"].stop()
        if self._memory_service is not None:
            self._services["Guardian Memory Boundary"].stop()
        self._state = GuardianRuntimeState.STOPPED
        self._record("guardian.stopped", "Guardian runtime foundation stopped.")
        logger.info("Guardian runtime foundation stopped.")
        return self._state

    def status(self) -> GuardianRuntimeState:
        """Return the current Guardian runtime state."""

        return self._state

    def _cognitive_core_for(self, profile_id: str | None) -> GuardianCognitiveCore:
        core = self._cognitive_cores.get(profile_id)
        if core is None:
            core = self._cognitive_cores[profile_id] = GuardianCognitiveCore()
        return core

    @property
    def moderation(self) -> ModerationService | None:
        return self._moderation

    @property
    def keep_alive(self) -> KeepAlive | None:
        return self._keep_alive

    def _moderate(self, check) -> ModerationVerdict:
        """Run one check, failing closed when there is no classifier (M3)."""

        if self._moderation is None:
            return UNCHECKED
        return check(self._moderation)

    @staticmethod
    def _blocked(verdict: ModerationVerdict, direction: str, role: str | None) -> ConversationResponse:
        """The fixed reply for a blocked turn (M4): not a model reply, so it never
        enters history, carrying only the category and the side blocked."""

        return ConversationResponse(
            message=blocked_text(verdict, role),
            provider="guardian-moderation",
            blocked=ModerationBlock(category=verdict.category or "unspecified", direction=direction),
        )

    def _persona_for(self, role: str | None, name: str | None = None) -> str:
        """The approved persona, with the child-safety layer appended for a
        Child profile only (EIP-ESR0061-006 S1, AAM-0001 amendment). `name` is
        given only for the local model, never for Claude."""

        if role == "Child":
            return f"{self._config.persona}\n\n{child_safety_layer(name)}"
        # A Guest, or nobody signed in once the household has a profile (the
        # RPC layer passes "Guest" for both), gets the neutral Guest layer
        # (ESR-0063 WP3 H4); never at first run, where the role is None.
        if role == "Guest":
            return f"{self._config.persona}\n\n{GUEST_SAFETY_LAYER}"
        return self._config.persona

    def converse(
        self,
        message: str,
        profile_id: str | None = None,
        *,
        include_household: bool = True,
        role: str | None = None,
        name: str | None = None,
    ) -> ConversationResponse:
        """Route a message through the connected conversation provider.

        Returns a boundary response, rather than raising, when no provider is
        connected or the runtime is not running - matching this codebase's
        existing pattern of returning an honest message instead of a hidden
        failure (see `SentinelGatedConversationProvider`).

        Each turn carries the persona (as the system prompt, verbatim),
        retained Personal Memory content (read fresh on every turn - no
        caching) and bounded recent conversation history from the Guardian
        Cognitive Core (EBG-0108 Phase 1) - the latter two as separate data,
        never inside the system prompt (EBG-0142, ESR-0059 WP7). The
        exchange is recorded only once a genuine model reply comes back.

        For a Child or Guest (`role`, the server-held active profile's), the
        message is checked before any model is called and the model's reply
        before it is returned (ESR-0061 WP6b, M1-M6); a blocked turn returns a
        fixed reply and is never added to history.
        """

        if self._conversation_provider is None:
            return ConversationResponse(message=NOT_CONNECTED_RESPONSE, provider="guardian-boundary")
        if self._state is not GuardianRuntimeState.RUNNING:
            return ConversationResponse(message=NOT_RUNNING_RESPONSE, provider="guardian-boundary")

        moderated = role in MODERATED_ROLES
        # One turn's moderation, input and reply together, has a fixed budget
        # (ESR-0063 WP3 H1); the model's own answering time does not count.
        budget_started = time.monotonic()
        if moderated:
            verdict = self._moderate(
                lambda service: service.check_input(message, budget_started + TURN_MODERATION_SECONDS)
            )
            if not verdict.allowed:
                return self._blocked(verdict, INPUT, role)
        input_seconds = time.monotonic() - budget_started

        # EBG-0132 (ESR-0059 WP13): only this profile's memories plus shared
        # household notes, and only this profile's own recent history.
        memory_records = (
            ()
            if self._memory_service is None
            else self._memory_service.list_visible(profile_id, include_household=include_household)
        )
        cognitive_core = self._cognitive_core_for(profile_id)
        # EBG-0142 (ESR-0059 WP7): the persona goes to the provider verbatim
        # as the system prompt; history and retained memory travel separately,
        # so no user-authored text is ever given system-level authority.
        response = self._conversation_provider.generate(
            ConversationRequest(
                message=message,
                persona=self._persona_for(role, name),
                history=cognitive_core.history(),
                memory_notes=cognitive_core.memory_notes(memory_records),
            )
        )
        if moderated and response.is_model_reply:
            deadline = time.monotonic() + max(0.0, TURN_MODERATION_SECONDS - input_seconds)
            verdict = self._moderate(lambda service: service.check_output(message, response.message, deadline))
            if not verdict.allowed:
                return self._blocked(verdict, OUTPUT, role)
        # Only genuine model replies enter Cognitive Core history
        # (EIP-ESR0039-001 Implementation Requirement 6). Decided by the
        # typed flag, not by matching message text (EBG-0141, ESR-0059 WP3):
        # text matching let any unlisted non-model reply - the former
        # local-echo fallback's echo of the user's own message, or the
        # empty-message prompt - be recorded as if Guardian had said it.
        if response.is_model_reply:
            cognitive_core.record_exchange(message, response.message)
        return response

    @property
    def voice_setup(self) -> VoiceSetup | None:
        """Voice setup, or None when the runtime was built without it."""

        return self._voice_setup

    def attach_voice_setup(self, voice_setup: VoiceSetup) -> None:
        """Attach voice setup after construction: it installs providers into
        this runtime, so it is built with a reference to it."""

        self._voice_setup = voice_setup

    def set_speech_provider(self, provider: GuardianSpeechProvider | None) -> None:
        """Install (or remove) the speech provider while running (ESR-0062 WP3, V5)."""

        with self._voice_lock:
            self._speech_provider = provider

    def set_transcription_provider(self, provider: GuardianTranscriptionProvider | None) -> None:
        """Install (or remove) the transcription provider while running (ESR-0062 WP3, V5)."""

        with self._voice_lock:
            self._transcription_provider = provider

    @property
    def ollama_setup(self) -> OllamaSetup | None:
        """Local model setup, or None when the runtime was built without it."""

        return self._ollama_setup

    @property
    def retention(self) -> RetentionService | None:
        return self._retention

    @property
    def claude_keys(self) -> ClaudeKeyManager | None:
        """The Claude key manager, or None if this runtime was built without one."""

        return self._claude_keys

    @property
    def escalation_provider(self) -> MeteredCloudConversationProvider | None:
        """The metered cloud provider, or None when no key is configured."""

        return self._escalation_provider

    @property
    def escalation_available(self) -> bool:
        """True when Claude can be offered at all (a key is configured)."""

        return self._escalation_provider is not None and self._escalation_provider.available

    def escalate(
        self,
        message: str,
        profile_id: str | None,
        *,
        role: str | None,
        include_household: bool,
        share_memory: bool,
        child_consent: bool = False,
    ) -> ConversationResponse:
        """Answer `message` through the cloud provider (ESR-0061 WP3b).

        Called only after the RPC layer has checked the role and redeemed a
        confirmation token. `role` is the server-held active profile's. The
        profile's recent conversation travels (the question cannot be answered
        without it); its retained memory notes travel only when `share_memory`
        - the profile's own setting - is true. The exchange is recorded, like
        a local one, only when a real model reply comes back.
        """

        if self._escalation_provider is None or not self._escalation_provider.available:
            return ConversationResponse(message=NOT_AVAILABLE_RESPONSE, provider="guardian-boundary", failure="unavailable")
        if self._state is not GuardianRuntimeState.RUNNING:
            return ConversationResponse(message=NOT_RUNNING_RESPONSE, provider="guardian-boundary")

        # A Child's question to Claude (WP6c) is moderated like a local turn:
        # checked before it is sent, and the reply before it is shown (6.4, 6.6).
        moderated = role in MODERATED_ROLES
        # One turn's moderation, input and reply together, has a fixed budget
        # (ESR-0063 WP3 H1); the model's own answering time does not count.
        budget_started = time.monotonic()
        if moderated:
            verdict = self._moderate(
                lambda service: service.check_input(message, budget_started + TURN_MODERATION_SECONDS)
            )
            if not verdict.allowed:
                return self._blocked(verdict, INPUT, role)
        input_seconds = time.monotonic() - budget_started

        cognitive_core = self._cognitive_core_for(profile_id)
        history = cognitive_core.history()
        # The local attempt at this same message may already be the newest
        # exchange; sending it again would show the model the question twice.
        if history and history[-1][0] == message:
            history = history[:-1]
        memory_notes: tuple[str, ...] = ()
        # A Child's notes never go to Claude, whatever is passed (C2).
        if share_memory and role != "Child" and self._memory_service is not None:
            memory_notes = cognitive_core.memory_notes(
                self._memory_service.list_visible(profile_id, include_household=include_household)
            )
        response = self._escalation_provider.generate(
            ConversationRequest(
                message=message,
                # A Child's question to Claude gets the child-safety layer too
                # (WP6b review, Copilot Low L-3).
                persona=self._persona_for(role),
                history=history,
                memory_notes=memory_notes,
                requester_role=role,
                child_cloud_consent=child_consent and role == "Child",
            )
        )
        if moderated and response.is_model_reply:
            deadline = time.monotonic() + max(0.0, TURN_MODERATION_SECONDS - input_seconds)
            verdict = self._moderate(lambda service: service.check_output(message, response.message, deadline))
            if not verdict.allowed:
                return self._blocked(verdict, OUTPUT, role)
        if response.is_model_reply:
            cognitive_core.record_exchange(message, response.message)
        return response

    def speak(self, text: str) -> SpeechOutcome:
        """Synthesize `text` as speech via the connected speech provider.

        Voice Faculty Phase 6, Increment A (EIP-ESR0040-001): speech output
        only. Returns a named-status `SpeechOutcome` for every case - no
        speech provider connected, runtime not running, Sentinel denial or
        provider failure - rather than raising or returning `None`,
        mirroring `converse()`'s honest-boundary-response discipline while
        keeping each outcome separately assertable, per the Engineering
        Reviewer's design-review finding on this package.

        `text` is expected to be Guardian's own already-generated response
        content, not arbitrary caller-supplied text - this increment does
        not introduce a new unrelated speech-generation entry point.
        """

        # Read once: a provider installed meanwhile never splits this call (V5).
        provider = self._speech_provider
        if provider is None:
            return SpeechOutcome(status=STATUS_NOT_CONNECTED, message=SPEECH_NOT_CONNECTED_MESSAGE)
        if self._state is not GuardianRuntimeState.RUNNING:
            return SpeechOutcome(status=STATUS_NOT_RUNNING, message=SPEECH_NOT_RUNNING_MESSAGE)
        return provider.synthesize(text)

    def transcribe(self, audio_bytes: bytes, mime_type: str) -> TranscriptionOutcome:
        """Transcribe `audio_bytes` into text via the connected transcription provider.

        Voice Faculty Phase 6, Increment B (EIP-ESR0047-001): push-to-talk
        speech input only. Returns a named-status `TranscriptionOutcome` for
        every case - no transcription provider connected, runtime not
        running, Sentinel denial or provider failure - mirroring `speak()`'s
        boundary-response discipline exactly.

        The returned text is not itself sent to `converse()` by this
        method - the caller (the UXP message composer) decides whether and
        when to submit it, per EIP-ESR0047-001 Section 5.5's explicit
        no-auto-submit requirement.
        """

        # Read once: a provider installed meanwhile never splits this call (V5).
        provider = self._transcription_provider
        if provider is None:
            return TranscriptionOutcome(
                status=STATUS_NOT_CONNECTED, message=TRANSCRIPTION_NOT_CONNECTED_MESSAGE
            )
        if self._state is not GuardianRuntimeState.RUNNING:
            return TranscriptionOutcome(status=STATUS_NOT_RUNNING, message=SPEECH_NOT_RUNNING_MESSAGE)
        return provider.transcribe(audio_bytes, mime_type)

    def invoke_agent(self, agent_name: str, request: AgentRequest) -> AgentOutcome:
        """Invoke a specialist agent via the connected, Sentinel-gated agent service.

        Agent Framework Phase 3 (EIP-ESR0049-001): returns a named-status
        `AgentOutcome` for every case - no agent service connected, runtime
        not running, unknown agent name, Sentinel denial - mirroring
        `speak()`/`transcribe()`'s honest-boundary-response discipline
        exactly. `SentinelGatedAgentService.invoke()` already returns
        `unknown_agent`/`denied` outcomes itself; this method adds the two
        runtime-level boundary checks every other gated capability already
        has.
        """

        if self._agent_service is None:
            return AgentOutcome(status=STATUS_NOT_CONNECTED, message=AGENT_NOT_CONNECTED_MESSAGE)
        if self._state is not GuardianRuntimeState.RUNNING:
            return AgentOutcome(status=STATUS_NOT_RUNNING, message=AGENT_NOT_RUNNING_MESSAGE)
        return self._agent_service.invoke(agent_name, request)

    def available_agents(self) -> tuple[str, ...]:
        """Return the names of specialist agents available via the connected
        agent service; empty when none is connected."""

        if self._agent_service is None:
            return ()
        return self._agent_service.available_agents()

    def propose_memory(self, content: str, profile_id: str | None = None) -> PendingMemoryRequest:
        """Propose retaining `content` as a Personal Memory item.

        Raises RuntimeError naming the unavailable boundary when no memory
        service is connected, or when the runtime is not RUNNING - mirroring
        both of `converse()`'s boundary checks, not just the first (Engineering
        Reviewer post-commit finding on the initial implementation, which
        checked service connectivity but never runtime state, letting a
        connected-but-not-started runtime propose/approve/list memory).
        Unlike `converse()`, there is no single response envelope shared
        across propose/approve/deny/list, so the boundary condition is
        surfaced as an explicit, clearly-named exception rather than a
        sentinel return value - `stdio_rpc.py`'s existing generic exception
        handler already turns this into an honest, never-hidden JSON-RPC
        error, the same "not silently masked" outcome `converse()`'s pattern
        achieves by other means.
        """

        self._require_memory_service()
        return self._memory_service.propose(content, profile_id)

    def approve_memory(self, pending_id: str) -> PersonalMemoryRecord:
        """Approve a pending memory-retention request."""

        self._require_memory_service()
        return self._memory_service.approve(pending_id)

    def deny_memory(self, pending_id: str) -> ConsentDecisionRecord:
        """Deny a pending memory-retention request."""

        self._require_memory_service()
        return self._memory_service.deny(pending_id)

    def list_memory(
        self, profile_id: str | None = None, *, include_household: bool = True
    ) -> tuple[PersonalMemoryRecord, ...]:
        """Return the memories `profile_id` may see: its own plus shared
        household notes; household notes only when no profile is given
        (EBG-0132)."""

        self._require_memory_service()
        return self._memory_service.list_visible(profile_id, include_household=include_household)

    def delete_memory(self, record_id: str, profile_id: str | None = None, *, is_administrator: bool = False) -> None:
        """Revoke one retained memory (EBG-0145, ESR-0059 WP10). It stops
        reaching conversation turns immediately - memory is read fresh on
        every turn."""

        self._require_memory_service()
        self._memory_service.delete(record_id, profile_id, is_administrator=is_administrator)

    def profile_notes(self, profile_id: str):
        """A profile's own notes with when each was agreed (WP5c)."""

        self._require_memory_service()
        return self._memory_service.owned_with_agreement(profile_id)

    def erase_profile_data(self, profile_id: str) -> tuple[int, int]:
        """Remove a profile's notes and pending proposals and drop its in-memory
        conversation (WP5c, E1). Returns (notes removed, proposals discarded)."""

        self._require_memory_service()
        removed = self._memory_service.erase_profile(profile_id)
        self._cognitive_cores.pop(profile_id, None)
        return removed

    def memory_status(self, profile_id: str | None = None, *, include_household: bool = True) -> int:
        """Return how many memories `profile_id` may see (EBG-0131, EBG-0132)."""

        self._require_memory_service()
        return self._memory_service.count_visible(profile_id, include_household=include_household)

    def backup_memory(self, backup_dir: Path) -> Path:
        """Write a full point-in-time Personal Memory backup file and return its path.

        See `PersonalMemoryService.export_backup()` (BRD-0001, EBG-0023) for
        what this does and does not cover - a local export snapshot, not a
        restore/import capability.
        """

        self._require_memory_service()
        return self._memory_service.export_backup(backup_dir)

    def restore_memory(self, backup_path: Path, *, confirm_overwrite: bool = False) -> int:
        """Restore Personal Memory from a backup file and return the record count.

        See `PersonalMemoryService.restore_backup()` (BRD-0001, EBG-0023) for
        the recovery guarantees this enforces - structural validation,
        consent-before-content insert order, and the non-empty-store
        confirmation gate.
        """

        self._require_memory_service()
        return self._memory_service.restore_backup(backup_path, confirm_overwrite=confirm_overwrite)

    def reassign_unknown_memory_owners(self, known_profile_ids: set[str], new_owner: str) -> int:
        """After a restore, give memories owned by profiles that do not exist
        here to `new_owner` (EBG-0132, ESR-0059 WP13)."""

        self._require_memory_service()
        return self._memory_service.reassign_unknown_owners(known_profile_ids, new_owner)

    def _require_memory_service(self) -> None:
        if self._memory_service is None:
            raise ClientFacingRuntimeError(NO_MEMORY_SERVICE_RESPONSE)
        if self._state is not GuardianRuntimeState.RUNNING:
            raise ClientFacingRuntimeError(NOT_RUNNING_RESPONSE)

    def register_service(self, service: JarvisService) -> JarvisService:
        """Register or replace a Guardian runtime service."""

        if not service.name.strip():
            msg = "Guardian service name must not be empty."
            raise ValueError(msg)
        self._services[service.name] = service
        self._record(
            "guardian.service_registered",
            f"Guardian service registered: {service.name}.",
        )
        return service

    def services(self) -> Mapping[str, JarvisService]:
        """Return Guardian runtime services."""

        return MappingProxyType(dict(self._services))

    def configured_providers(self) -> tuple[str, ...]:
        """Return the names of providers currently eligible to serve conversation
        requests, in route order, if the connected provider exposes that
        information; empty otherwise."""

        if self._conversation_provider is None:
            return ()
        getter = getattr(self._conversation_provider, "configured_providers", None)
        if getter is None:
            return ()
        return tuple(getter())

    def sentinel_gateway(self):
        """Return the connected Sentinel trust gateway, if the connected provider
        exposes one; None otherwise."""

        if self._conversation_provider is None:
            return None
        return getattr(self._conversation_provider, "gateway", None)

    def diagnostics(
        self,
        *,
        name: str | None = None,
        limit: int | None = None,
    ) -> tuple[GuardianDiagnosticEvent, ...]:
        """Return Guardian runtime diagnostic events."""

        diagnostics: tuple[GuardianDiagnosticEvent, ...] = tuple(self._diagnostics)
        if name is not None:
            diagnostics = tuple(event for event in diagnostics if event.name == name)
        if limit is not None:
            if limit < 1:
                msg = "Guardian diagnostic query limit must be greater than zero."
                raise ValueError(msg)
            diagnostics = diagnostics[-limit:]
        return diagnostics

    def events(self, *, limit: int | None = None) -> tuple[GuardianDiagnosticEvent, ...]:
        """Return timestamped Guardian runtime events."""

        return self.diagnostics(limit=limit)

    def lifecycle_history(self) -> tuple[GuardianDiagnosticEvent, ...]:
        """Return timestamped Guardian lifecycle events."""

        lifecycle_events = {
            "guardian.initialised",
            "guardian.starting",
            "guardian.running",
            "guardian.stopped",
        }
        return tuple(
            event for event in self._diagnostics if event.name in lifecycle_events
        )

    def status_snapshot(self) -> GuardianRuntimeStatus:
        """Return a structured Guardian runtime status snapshot."""

        return GuardianRuntimeStatus.from_runtime(
            state=self._state,
            runtime_health=self._runtime_health(),
            runtime_name=self._config.runtime_name,
            persistence_enabled=self._config.persistence_enabled,
            diagnostics_enabled=self._config.diagnostics_enabled,
            services=self._services,
            diagnostics=self.diagnostics(),
        )

    def _record(self, name: str, message: str) -> GuardianDiagnosticEvent:
        event = GuardianDiagnosticEvent(
            name=name,
            state=self._state,
            message=message,
            health=self._runtime_health(),
        )
        self._diagnostics.append(event)
        return event

    def _runtime_health(self) -> ServiceHealth:
        return self._services["Guardian Runtime"].health
