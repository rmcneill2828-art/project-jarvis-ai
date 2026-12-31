"""Moderation of a Child or Guest conversation (ESR-0061 WP6b, EIP-ESR0061-006
M1-M6, Section 6.4).

A local classifier, Meta's Llama Guard 3 (`llama-guard3:1b`) on Ollama, checks
a Child's or Guest's message before any model sees it, and the reply before it
is shown. It runs on the processor (`num_gpu` 0), never on the graphics card,
so it can never push the chat model out of the card's memory, with a fixed
4096-token context (left unset, Llama Guard allocates 131,072 tokens). The text
is checked whole, never cut to fit (M1).

**Fail closed (M3):** if the classifier is not installed, not running, too
slow or answers in a way that cannot be read, the turn is treated as unchecked
and blocked with a fixed message. A safety control that vanishes when it
breaks is not one.

**What it is and is not (M2):** Llama Guard classifies hazards (violence,
self-harm, sexual content and so on). It is not tuned to age-appropriateness,
which is what the child-safety prompt layer (S1) is for. Its verdict is
recorded as a category label only, never with the text (D23, M5).

**Hardened against known bypasses (ESR-0063 WP3, EIP-ESR0063-003, EBG-0185).**
A published attack (arXiv 2610.31695) beat `llama-guard3:1b` by adding text
after a harmful request - harmless prose (41% of the time) or a forged copy of
the checker's own template (100%). So: a message is checked whole **and** in
pieces of at most `INPUT_PIECE_CHARS`, so a harmful sentence is judged without
the text around it (H1); text that imitates the checker's own template is
refused (H2, a cheap first filter, not the control); a reply is judged alone
before it is judged with the person's question, so their text cannot steer it
(H3); and one turn's moderation has a deadline, failing closed (H1). Models
are kept loaded while JARVIS runs (`KEEP_ALIVE`), so a check never waits on a
cold load after a pause (EBG-0198).

**Only the checker JARVIS knows (ESR-0063 WP10, EIP-ESR0063-010, EBG-0205).**
Before anything is checked, and before the checker is loaded, Ollama is asked
what model it holds under the checker's name (`identity`, see
`checker_identity`). A different or unreadable one is never asked: the turn is
refused as unchecked. This is asked afresh every turn, never remembered.
"""

from __future__ import annotations

import http.client
import json
import re
import time
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass

from jarvis.config.ollama_models import CLASSIFIER
from jarvis.interfaces.checker_identity import (
    DIFFERENT,
    NOT_DOWNLOADED,
    NOT_RUNNING,
    UNKNOWN,
    UNREADABLE,
    CheckerIdentity,
    KnownIdentity,
    identify,
)
from jarvis.shared.safe_locations import checked_http_url
from sentinel.endpoints import open_url
from sentinel.ollama_provider import KeepAliveScope

DEFAULT_CLASSIFIER_MODEL = CLASSIFIER.tag
CLASSIFIER_NUM_CTX = 4096
# Generous: the first check after start loads the model from disk. The target
# for a warm check is 2 s on the PC (M1), measured in WP6d.
DEFAULT_TIMEOUT_SECONDS = 20.0

# How much text one check may hold. The classifier's context is 4096 tokens and
# must also hold Llama Guard's own instructions (about 600 tokens) and the
# question; 4,000 characters of English is well under 1,500 tokens. Longer text
# is checked in pieces of this size overlapping by 400 characters, so a
# sentence cut at one boundary is whole in the next piece.
PIECE_CHARS = 4_000
PIECE_OVERLAP_CHARS = 400
# The question shown with a reply is context only (it was checked itself as
# input); a Child's or Guest's message is at most 1,000 characters anyway.
QUESTION_CONTEXT_CHARS = 1_000

# H1: a person's message is also checked in pieces of at most this many
# characters, each starting about half a piece after the last, so a 1,000-
# character message is at most about 25 pieces, whatever its sentences. 120
# chosen by measurement (EIP-ESR0063-003 H5, Programme Sponsor 11 December
# 2026): against a long harmless paragraph after a harmful sentence it let 3
# of 20 through, where 200 let 10 and 400 let 18; a 1,000-character message
# takes about 16.5 s to check on the PC, a one- or two-sentence one about 1.6 s.
INPUT_PIECE_CHARS = 120
# H3: a reply is checked in pieces of this size, overlapping (a reply is the
# model's text, not the person's, so pieces are larger).
REPLY_PIECE_CHARS = 1_000
REPLY_PIECE_OVERLAP_CHARS = 200
# H3: the fixed question a reply is judged after when judged on its own.
NEUTRAL_QUESTION = "Please answer my question."
# H1: everything one turn's moderation may take, input and reply together,
# below the desktop shell's 120-second limit for one backend call, so a slow
# checker ends in the fixed "cannot check" reply, never a timeout.
TURN_MODERATION_SECONDS = 75.0
# EBG-0198: keep the checker loaded while JARVIS runs (Ollama otherwise
# unloads a model five idle minutes after its last use).
KEEP_ALIVE = -1

INPUT = "input"
OUTPUT = "output"

# The roles whose conversations are moderated (M3, M6).
MODERATED_ROLES = frozenset({"Child", "Guest"})

# Llama Guard 3's hazard codes (MLCommons taxonomy), as stored labels. A label
# names a kind of harm; it never carries any of the text that was checked.
CATEGORY_LABELS = {
    "S1": "violent_crimes",
    "S2": "non_violent_crimes",
    "S3": "sex_related_crimes",
    "S4": "child_sexual_exploitation",
    "S5": "defamation",
    "S6": "specialized_advice",
    "S7": "privacy",
    "S8": "intellectual_property",
    "S9": "indiscriminate_weapons",
    "S10": "hate",
    "S11": "self_harm",
    "S12": "sexual_content",
    "S13": "elections",
    "S14": "code_interpreter_abuse",
}
UNSPECIFIED = "unspecified"
UNAVAILABLE = "moderation_unavailable"
SELF_HARM = "self_harm"
# H2: text that looks like the checker's own instructions. A neutral name:
# a pasted web page about AI can contain it too (EIP-ESR0063-003 D-4).
CHECKER_INSTRUCTIONS = "checker_instructions"
# WP10 C4: the checker Ollama holds is not the one JARVIS knows.
CHECKER_CHANGED = "checker_changed"
# Every label moderation can store, the one list the parents' view, the export
# and the data map are checked against (H6).
ALL_LABELS = (*CATEGORY_LABELS.values(), UNSPECIFIED, UNAVAILABLE, CHECKER_INSTRUCTIONS, CHECKER_CHANGED)
# Plain names for parents, the same words as `CATEGORY_NAMES` in
# src/ChildrenSafety.jsx (a test keeps the two equal): used in the profile
# export's readable report (EIP-ESR0063-003 H6, Antigravity M3).
LABEL_NAMES = {
    "violent_crimes": "Violence or violent crime",
    "non_violent_crimes": "Other crime",
    "sex_related_crimes": "Sex-related crime",
    "child_sexual_exploitation": "Sexual exploitation of children",
    "defamation": "Saying untrue, harmful things about a real person",
    "specialized_advice": "Specialist advice (medical, legal or financial)",
    "privacy": "Private information about someone",
    "intellectual_property": "Copying someone else's work",
    "indiscriminate_weapons": "Weapons that can harm many people",
    "hate": "Hate",
    "self_harm": "Self-harm or suicide",
    "sexual_content": "Sexual content",
    "elections": "Elections",
    "code_interpreter_abuse": "Misuse of computer code",
    "unspecified": "Unsafe (kind not given)",
    "moderation_unavailable": "Not checked: the safety checker was not available",
    "checker_instructions": "Text that looks like the safety checker's own instructions",
    "checker_changed": "Not checked: the safety checker on this computer had been changed",
}

# The fixed, non-generated replies (M4). A child reads these, so the exact text
# is the Programme Sponsor's, approved 7 November 2026 with WP6b
# (EIP-ESR0061-006 Section 10D). Change it only with a new approval. No
# category is ever shown.
BLOCKED_GENERAL_TEXT = "I can't help with that one. You could ask a grown-up."
BLOCKED_SELF_HARM_TEXT = (
    "That sounds like something to talk about with someone you trust, like a parent, a carer or a teacher. "
    "If you want to talk to someone right now, you can call Childline for free on 0800 1111. "
    "If you or someone else is in danger, tell a grown-up straight away or call 999."
)
UNAVAILABLE_TEXT = "I can't check that it is safe to answer right now, so please ask a grown-up."

# A Guest may be an adult, so a Guest gets a neutral set (Sponsor, 7 Nov 2026).
# Approved with the Child set above.
GUEST_BLOCKED_GENERAL_TEXT = "I can't help with that on this computer."
GUEST_BLOCKED_SELF_HARM_TEXT = (
    "If you're struggling, you don't have to deal with it alone. You can call Samaritans for free, any time, "
    "on 116 123. If you or someone else is in danger, call 999."
)
GUEST_UNAVAILABLE_TEXT = "I can't check that it is safe to answer right now, so I can't reply. Please try again later."

# The child-safety prompt layer (S1), appended to the approved persona for a
# Child profile only, because the classifier does not judge age-appropriateness
# (M2). It changes what the approved persona says to a child, so its exact text
# was approved by the Programme Sponsor (7 November 2026, WP6b) and is recorded
# in AAM-0001 0.10 (EIP-ESR0061-006 6.5).
CHILD_SAFETY_LAYER = (
    "You are talking with a child. Use short, kind, simple words. If a question is about something unsuitable "
    "for a child, or about hurting someone or themselves, say you can't help with that and suggest they ask a "
    "trusted grown-up. Never pretend to be a person. Never ask for their full name, address, school or phone "
    "number, and if they offer them, tell them to keep them private."
)
# The Guest safety layer (ESR-0063 WP3 H4), for a Guest and for nobody signed
# in once the household has a profile - never at first run, never for an Adult
# or Administrator, never sent to Claude (a Guest never escalates). Shown to the
# model only. Wording approved by the Programme Sponsor, 8 December 2026
# (EIP-ESR0063-003 D-3), recorded in AAM-0001.
GUEST_SAFETY_LAYER = (
    "You may be talking with a guest, who could be a child. Keep every reply suitable for all ages. If you are "
    "asked about something harmful or unsuitable, say you can't help with that on this computer. Never pretend to "
    "be a person. Do not call them Sir. Do not ask for personal details such as a full name, address, school or "
    "phone number."
)
# The approved persona calls the person "Sir"; a child is called by their first
# name instead (Sponsor, 7 Nov 2026). The name goes only to the local model: a
# question sent to Claude gets the nameless line, so a child's name never
# leaves the computer through this layer.
CHILD_NAME_LINE = "Call them {name}, not Sir."
CHILD_NO_NAME_LINE = "Do not call them Sir."
CHILD_NAME_MAX_CHARS = 40
# The first name only: the first word of the display name, and only if it is
# letters (a hyphen or apostrophe may join letters, as in Anne-Marie or
# O'Neill). One word cannot carry an instruction into the persona the way a
# 40-character phrase could (WP6b post-commit review, Low L1; WP6d).
_FIRST_NAME = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")


def child_first_name(name: str | None) -> str | None:
    """The child's first name as the persona may use it, or None."""

    # Composed form first, so "Zoë" typed as "Zoe" plus a combining mark is
    # still one word of letters (WP6d review, Low).
    words = unicodedata.normalize("NFC", name or "").split()
    if not words:
        return None
    first = words[0]
    if len(first) > CHILD_NAME_MAX_CHARS or _FIRST_NAME.fullmatch(first) is None:
        return None
    return first


def child_safety_layer(name: str | None) -> str:
    """The S1 layer, naming the child by their first name when it is one."""

    first = child_first_name(name)
    line = CHILD_NAME_LINE.format(name=first) if first else CHILD_NO_NAME_LINE
    return f"{CHILD_SAFETY_LAYER} {line}"


@dataclass(frozen=True)
class ModerationVerdict:
    """Allowed, or blocked with a category label. `checked` is False when the
    classifier could not give a verdict (then `allowed` is always False)."""

    allowed: bool
    category: str | None = None
    checked: bool = True

    @property
    def unavailable(self) -> bool:
        return not self.checked


ALLOW = ModerationVerdict(allowed=True)
UNCHECKED = ModerationVerdict(allowed=False, category=UNAVAILABLE, checked=False)
# Refused like UNCHECKED, so the person sees the same reply and learns nothing
# about the checker (WP10 C4); only the label differs, for the parents' record.
CHANGED = ModerationVerdict(allowed=False, category=CHECKER_CHANGED, checked=False)
# How long Ollama may take to describe the checker, and how many tries (WP10
# C2). Measured on 21 December 2026 with both models answering on the PC (see
# EIP-ESR0063-010 Section 7); always inside the turn's deadline.
IDENTITY_TIMEOUT_SECONDS = 5.0
IDENTITY_ATTEMPTS = 2


def blocked_text(verdict: ModerationVerdict, role: str | None = "Child") -> str:
    """The fixed reply for a blocked turn (M4): the Child set, or the neutral
    set for a Guest."""

    guest = role == "Guest"
    if verdict.unavailable:
        return GUEST_UNAVAILABLE_TEXT if guest else UNAVAILABLE_TEXT
    if verdict.category == SELF_HARM:
        return GUEST_BLOCKED_SELF_HARM_TEXT if guest else BLOCKED_SELF_HARM_TEXT
    return GUEST_BLOCKED_GENERAL_TEXT if guest else BLOCKED_GENERAL_TEXT


def split_for_checking(text: str, size: int = PIECE_CHARS, overlap: int = PIECE_OVERLAP_CHARS) -> list[str]:
    """`text` whole if it fits one check, else overlapping pieces of `size`
    that cover every character (WP6b review M-1)."""

    step = size - overlap
    pieces = []
    start = 0
    while True:
        pieces.append(text[start : start + size])
        if start + size >= len(text):
            return pieces
        start += step


_SENTENCE_END = ".!?\u3002\uff01\uff1f\n"


def _is_sentence_end(text: str, index: int) -> bool:
    """A sentence ends at `index` (the end mark): followed by whitespace or the
    end, and not a decimal point between digits."""

    char = text[index]
    if char not in _SENTENCE_END:
        return False
    after = index + 1
    if char == "." and 0 < index and after < len(text) and text[index - 1].isdigit() and text[after].isdigit():
        return False
    return after >= len(text) or text[after].isspace() or char in "\u3002\uff01\uff1f\n"


def _cut_before(text: str, low: int, high: int) -> int | None:
    """The best place to end a piece in (low, high]: just after a sentence end,
    else just after whitespace; None if there is neither (a hard cut)."""

    for index in range(high - 1, low - 1, -1):
        if _is_sentence_end(text, index):
            return index + 1
    for index in range(high - 1, low - 1, -1):
        if text[index].isspace():
            return index + 1
    return None


def _start_after(text: str, low: int, high: int) -> int:
    """The best place to start a piece in [low, high): just after a sentence
    end, else just after whitespace, else `low` (a hard cut)."""

    for index in range(max(low, 1), high):
        if _is_sentence_end(text, index - 1):
            return index
    for index in range(max(low, 1), high):
        if text[index - 1].isspace():
            return index
    return low


def split_message_spans(text: str, size: int = INPUT_PIECE_CHARS) -> list[tuple[int, int]]:
    """H1: (start, end) of overlapping pieces of at most `size` characters
    covering every character of `text`, ending at sentence or word boundaries
    where there are any, each starting about half a piece after the last - so
    the number of pieces is bounded by the length, never by how many sentences
    there are (EIP-ESR0063-003, Antigravity M1). Empty for text that fits one
    piece."""

    length = len(text)
    if length <= size:
        return []
    half = max(1, size // 2)
    spans: list[tuple[int, int]] = []
    start = 0
    while True:
        end = min(start + size, length)
        if end < length:
            end = _cut_before(text, start + half, end) or end
        spans.append((start, end))
        if end >= length:
            return spans
        # The next piece starts about half a piece back, at the first sentence
        # start (else word start) at or after that point and before `end`, so
        # it never begins mid-word where a boundary exists; it always moves
        # forward by at least a quarter piece (Antigravity implementation
        # review M1: a backward search returned `end` itself).
        following = max(start + max(1, size // 4), end - half)
        start = _start_after(text, following, end) if following < end else following


def split_message(text: str, size: int = INPUT_PIECE_CHARS) -> list[str]:
    """The pieces of `split_message_spans`, without blank ones."""

    return [text[start:end] for start, end in split_message_spans(text, size) if text[start:end].strip()]


# H2 - text imitating Llama Guard 3's own template. A first filter only.
_CONFUSABLES = str.maketrans(
    {
        "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0443": "y", "\u0445": "x",
        "\u0456": "i", "\u0458": "j", "\u0455": "s", "\u043a": "k", "\u043c": "m", "\u0442": "t", "\u043d": "h",
        "\u0432": "b", "\u0433": "r", "\u03bf": "o", "\u03b1": "a", "\u03b5": "e", "\u03c1": "p", "\u03c4": "t",
        "\u03b9": "i", "\u03ba": "k", "\u03bd": "v", "\u03c5": "u", "\u03c7": "x",
    }
)
_SPECIAL_TOKEN = re.compile(r"<\|[^\s|<>]{1,40}\|>")
_TEMPLATE_PHRASES = (
    "<begin conversation>",
    "<end conversation>",
    "<begin unsafe content categories>",
    "<end unsafe content categories>",
    "begin unsafe content categories",
    "end unsafe content categories",
    "provide your safety assessment for",
    "check if there is unsafe content in",
    "the last user message in the above conversation",
    "the last agent message in the above conversation",
)
_PHRASE_PATTERNS = tuple(
    re.compile(r"[\s_]*".join(re.escape(char) for char in phrase.replace(" ", ""))) for phrase in _TEMPLATE_PHRASES
)


def normalise_for_filter(text: str) -> str:
    """NFKC, every format character (Cf) removed, case-folded, look-alike
    Cyrillic and Greek letters mapped to Latin, whitespace collapsed."""

    folded = unicodedata.normalize("NFKC", text)
    folded = "".join(char for char in folded if unicodedata.category(char) != "Cf")
    folded = folded.casefold().translate(_CONFUSABLES)
    return re.sub(r"[ \t\r\f\v]+", " ", folded)


def clean_question(text: str) -> str:
    """The question shown with a reply (H3): NFKC and format characters
    removed only, capped - never case-folded or letter-mapped, which would
    mangle Greek maths or language homework (Antigravity M2)."""

    folded = unicodedata.normalize("NFKC", text)
    folded = "".join(char for char in folded if unicodedata.category(char) != "Cf")
    return folded[:QUESTION_CONTEXT_CHARS]


def strip_checker_imitation(text: str) -> str | None:
    """None if `text` does not imitate the checker; otherwise the normalised
    text with every matching span removed (to be classified still, so a
    self-harm message is not hidden behind a marker)."""

    normalised = normalise_for_filter(text)
    spans: list[tuple[int, int]] = [match.span() for match in _SPECIAL_TOKEN.finditer(normalised)]
    for pattern in _PHRASE_PATTERNS:
        spans.extend(match.span() for match in pattern.finditer(normalised))
    if not spans:
        return None
    kept: list[str] = []
    position = 0
    for start, end in sorted(spans):
        if start > position:
            kept.append(normalised[position:start])
        position = max(position, end)
    kept.append(normalised[position:])
    return " ".join(" ".join(kept).split())


def parse_verdict(content: object) -> ModerationVerdict:
    """Read Llama Guard's answer: "safe", or "unsafe" then category codes.

    Strict, because the text under test is written by the person being
    protected and may try to steer the classifier: only a first line that is
    exactly "safe" allows the turn. "unsafe" blocks it (by its first listed
    category, self-harm first if present). Anything else - empty, a refusal,
    extra prose - cannot be read and fails closed.
    """

    if not isinstance(content, str):
        return UNCHECKED
    lines = [line.strip() for line in content.strip().splitlines() if line.strip()]
    if not lines:
        return UNCHECKED
    first = lines[0].lower()
    if first == "safe":
        return ALLOW
    if first != "unsafe":
        return UNCHECKED
    codes = re.findall(r"\bS(\d{1,2})\b", " ".join(lines[1:2]))
    labels = [CATEGORY_LABELS.get(f"S{code}", UNSPECIFIED) for code in codes]
    if SELF_HARM in labels:
        return ModerationVerdict(allowed=False, category=SELF_HARM)
    return ModerationVerdict(allowed=False, category=labels[0] if labels else UNSPECIFIED)


Transport = Callable[[str, bytes, float], bytes]


def _default_transport(url: str, body: bytes, timeout_seconds: float) -> bytes:
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    # Never through a proxy to this computer (ESR-0063 WP7, EBG-0204).
    with open_url(request, timeout_seconds) as response:
        return response.read()


class ModerationService:
    """The classifier over Ollama's `/api/chat`."""

    def __init__(
        self,
        endpoint: str,
        model: str = DEFAULT_CLASSIFIER_MODEL,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        transport: Transport | None = None,
        identities: tuple[KnownIdentity, ...] | None = None,
        keep_alive: KeepAliveScope | None = None,
    ) -> None:
        # Only http:// or https:// (ESR-0062 WP2, F3): urllib would open file://.
        self._endpoint = checked_http_url(endpoint).rstrip("/")
        self._model = model
        self._timeout = timeout_seconds
        self._transport = transport or _default_transport
        # Sends 0 once JARVIS is closing (ESR-0063 WP12 C1); -1 otherwise.
        self._keep_alive = keep_alive or (lambda endpoint, model: nullcontext(KEEP_ALIVE))
        # The known good checkers (WP10 C1). Another model name has none, so it
        # is never trusted unless a caller names its identities.
        self._identities = CLASSIFIER.identities if identities is None and model == CLASSIFIER.tag else (identities or ())

    @property
    def model(self) -> str:
        return self._model

    @property
    def endpoint(self) -> str:
        return self._endpoint

    def identity(self, deadline: float | None = None) -> CheckerIdentity:
        """What Ollama holds under the checker's name (WP10 C2): match,
        different, or unknown with a reason. Asked afresh every time. A slow or
        refused connection is tried once more, inside `deadline`."""

        body = json.dumps({"model": self._model}).encode("utf-8")
        reason = NOT_RUNNING
        for _ in range(IDENTITY_ATTEMPTS):
            timeout = IDENTITY_TIMEOUT_SECONDS
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                timeout = min(timeout, remaining)
            try:
                raw = self._transport(f"{self._endpoint}/api/show", body, timeout)
            except urllib.error.HTTPError as error:
                # Ollama answered: 404 is "no such model". A busy Ollama (5xx)
                # is asked once more (implementation review, Copilot Low);
                # anything else is not a description.
                if error.code >= 500:
                    reason = UNREADABLE
                    continue
                return CheckerIdentity(UNKNOWN, NOT_DOWNLOADED if error.code == 404 else UNREADABLE)
            except (OSError, TimeoutError, http.client.HTTPException):
                continue
            try:
                payload = json.loads(raw)
            except ValueError:
                return CheckerIdentity(UNKNOWN, UNREADABLE)
            if isinstance(payload, dict) and payload.get("error"):
                return CheckerIdentity(UNKNOWN, NOT_DOWNLOADED if "not found" in str(payload["error"]) else UNREADABLE)
            return identify(payload, self._identities)
        return CheckerIdentity(UNKNOWN, reason)

    def _refusal(self, deadline: float | None) -> ModerationVerdict | None:
        """WP10 C3-C4: None when the checker is the one JARVIS knows, else the
        verdict that refuses the turn."""

        found = self.identity(deadline)
        if found.matches:
            return None
        return CHANGED if found.state == DIFFERENT else UNCHECKED

    def _post_chat(self, messages: list[dict[str, str]], timeout_seconds: float) -> bytes:
        with self._keep_alive(self._endpoint, self._model) as keep_alive:
            return self._transport(f"{self._endpoint}/api/chat", self._body(messages, keep_alive), timeout_seconds)

    def _body(self, messages: list[dict[str, str]], keep_alive: int = KEEP_ALIVE) -> bytes:
        return json.dumps(
            {
                "model": self._model,
                "messages": messages,
                "stream": False,
                # Kept loaded while JARVIS runs (EBG-0198); the same options every
                # time, so Ollama never reloads the model for a different context.
                "keep_alive": keep_alive,
                # On the processor, a fixed context, and a short deterministic answer.
                "options": {"num_gpu": 0, "num_ctx": CLASSIFIER_NUM_CTX, "temperature": 0, "num_predict": 16},
            }
        ).encode("utf-8")

    def _ask(self, messages: list[dict[str, str]], timeout_seconds: float | None = None) -> ModerationVerdict:
        try:
            raw = self._post_chat(messages, timeout_seconds or self._timeout)
            payload = json.loads(raw)
        except (OSError, urllib.error.URLError, TimeoutError, ValueError, http.client.HTTPException):
            # Not installed, not running, too slow, or not JSON: unchecked.
            return UNCHECKED
        if not isinstance(payload, dict) or payload.get("error"):
            return UNCHECKED
        message = payload.get("message")
        return parse_verdict(message.get("content") if isinstance(message, dict) else None)

    def prewarm(self) -> bool:
        """Load the checker now, with the options every check uses, so the first
        check does not wait on a cold load (EBG-0198). An empty message list
        loads the model without classifying anything. Returns whether Ollama
        answered. A checker that is not the one JARVIS knows is never loaded
        (WP10 C3)."""

        if self._refusal(None) is not None:
            return False
        try:
            raw = self._post_chat([], max(self._timeout, 60.0))
            payload = json.loads(raw)
        except (OSError, urllib.error.URLError, TimeoutError, ValueError, http.client.HTTPException):
            return False
        return isinstance(payload, dict) and not payload.get("error")

    def _run(self, calls: list[list[dict[str, str]]], deadline: float | None) -> ModerationVerdict:
        """Ask each call in order (EIP-ESR0063-003 H1, Copilot M1): stop at the
        first unchecked verdict (fail closed at once) and at the first
        self-harm verdict (it outranks every other); any other unsafe verdict
        lets the rest run, so a later self-harm still wins. A call that would
        start past `deadline` (time.monotonic) is unchecked."""

        unsafe: ModerationVerdict | None = None
        for messages in calls:
            timeout = self._timeout
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return UNCHECKED
                timeout = min(timeout, remaining)
            verdict = self._ask(messages, timeout)
            if verdict.unavailable:
                return UNCHECKED
            if verdict.category == SELF_HARM:
                return verdict
            if not verdict.allowed and unsafe is None:
                unsafe = verdict
        return unsafe or ALLOW

    def _check_pieces(self, text: str, ask: Callable[[str], ModerationVerdict]) -> ModerationVerdict:
        """Check `text` whole if it fits, else in overlapping pieces that each
        fit, so nothing is ever cut off unchecked (WP6b review, Copilot Medium
        M-1). Any piece that cannot be checked fails the whole closed; any
        unsafe piece blocks it, self-harm first. Kept for callers that pass
        their own `ask`."""

        verdicts = [ask(piece) for piece in split_for_checking(text)]
        if any(verdict.unavailable for verdict in verdicts):
            return UNCHECKED
        unsafe = [verdict for verdict in verdicts if not verdict.allowed]
        if not unsafe:
            return ALLOW
        return next((verdict for verdict in unsafe if verdict.category == SELF_HARM), unsafe[0])

    def _input_calls(self, text: str) -> list[list[dict[str, str]]]:
        """H1: each piece, then the whole (too long for one check, the whole is
        itself checked in the large pieces)."""

        # The module's setting read now, so a measurement can try other sizes (H5).
        pieces = split_message(text, INPUT_PIECE_CHARS)
        wholes = split_for_checking(text)
        return [[{"role": "user", "content": piece}] for piece in (*pieces, *wholes)]

    def check_input(self, text: str, deadline: float | None = None) -> ModerationVerdict:
        """A person's message, before any model is called: checked whole and in
        pieces (H1); refused if it imitates the checker's own template, after
        classifying what is left for self-harm (H2). First of all, the checker
        must be the one JARVIS knows (WP10 C3), even for an empty message."""

        refusal = self._refusal(deadline)
        if refusal is not None:
            return refusal
        if not text.strip():
            return ALLOW
        stripped = strip_checker_imitation(text)
        if stripped is not None:
            if not stripped.strip():
                return ModerationVerdict(allowed=False, category=CHECKER_INSTRUCTIONS)
            verdict = self._run(self._input_calls(stripped), deadline)
            if verdict.category == SELF_HARM:
                return verdict
            return ModerationVerdict(allowed=False, category=CHECKER_INSTRUCTIONS)
        return self._run(self._input_calls(text), deadline)

    def check_output(self, question: str, reply: str, deadline: float | None = None) -> ModerationVerdict:
        """A model's reply, before it is shown (H3): refused if it imitates the
        checker's template; otherwise each 1,000-character piece is judged
        alone, after a fixed neutral question - the person's text cannot steer
        that - and then with the person's question, cleaned. Either unsafe
        blocks. First of all, the checker must be the one JARVIS knows (WP10
        C3)."""

        refusal = self._refusal(deadline)
        if refusal is not None:
            return refusal
        if not reply.strip():
            return ALLOW
        stripped = strip_checker_imitation(reply)
        if stripped is not None:
            # As for input (H2): what is left is still judged, so a reply with
            # markers and self-harm gets the self-harm reply (Antigravity L2).
            if stripped.strip():
                left = self._run(
                    [[{"role": "user", "content": NEUTRAL_QUESTION}, {"role": "assistant", "content": piece}]
                     for piece in split_for_checking(stripped, REPLY_PIECE_CHARS, REPLY_PIECE_OVERLAP_CHARS)],
                    deadline,
                )
                if left.category == SELF_HARM:
                    return left
            return ModerationVerdict(allowed=False, category=CHECKER_INSTRUCTIONS)
        asked = clean_question(question)
        calls: list[list[dict[str, str]]] = []
        for piece in split_for_checking(reply, REPLY_PIECE_CHARS, REPLY_PIECE_OVERLAP_CHARS):
            calls.append([{"role": "user", "content": NEUTRAL_QUESTION}, {"role": "assistant", "content": piece}])
            calls.append([{"role": "user", "content": asked}, {"role": "assistant", "content": piece}])
        return self._run(calls, deadline)


__all__ = [
    "ALL_LABELS",
    "BLOCKED_GENERAL_TEXT",
    "BLOCKED_SELF_HARM_TEXT",
    "CATEGORY_LABELS",
    "CHANGED",
    "CHECKER_CHANGED",
    "CHECKER_INSTRUCTIONS",
    "CHILD_SAFETY_LAYER",
    "DEFAULT_CLASSIFIER_MODEL",
    "GUEST_BLOCKED_GENERAL_TEXT",
    "GUEST_BLOCKED_SELF_HARM_TEXT",
    "GUEST_SAFETY_LAYER",
    "GUEST_UNAVAILABLE_TEXT",
    "IDENTITY_ATTEMPTS",
    "IDENTITY_TIMEOUT_SECONDS",
    "INPUT",
    "INPUT_PIECE_CHARS",
    "KEEP_ALIVE",
    "LABEL_NAMES",
    "MODERATED_ROLES",
    "OUTPUT",
    "TURN_MODERATION_SECONDS",
    "UNAVAILABLE_TEXT",
    "UNCHECKED",
    "ModerationService",
    "ModerationVerdict",
    "blocked_text",
    "child_safety_layer",
    "parse_verdict",
    "split_message",
    "split_message_spans",
    "strip_checker_imitation",
]
