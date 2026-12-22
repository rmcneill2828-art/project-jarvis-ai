"""Which safety checker is this? (ESR-0063 WP10, EIP-ESR0063-010 4A, EBG-0205.)

Child and Guest conversations are checked by `llama-guard3:1b` on Ollama. If
that model were replaced - over the network, by a website, or by a download
under the same name - JARVIS would carry on and trust its answers. This module
says whether the model Ollama holds under the checker's name is one JARVIS
knows.

**Not Ollama's label.** The fingerprint `/api/tags` reports differs between
Ollama versions for the same files (0.40.6 and 0.9.0 measured, 21 December
2026), so it cannot be relied on.

**The model's own identity.** `/api/show` returns the model's description (its
`modelfile`), which Ollama builds from the stored settings. It must hold:

* exactly one `FROM`, naming a stored file `sha256-<64 hex>`: the weights;
* exactly one `TEMPLATE`, and the `template` field's exact bytes must hash to
  the known value;
* `PARAMETER` lines equal, as a sorted set with spaces normalised, to the
  known set;
* `LICENSE`, which is ignored.

`SYSTEM`, `MESSAGE`, `ADAPTER` or a second `FROM` give the same weights other
behaviour, so the checker is **different**; so does a non-empty `system`,
`messages` or `projector_info` field. A setting JARVIS does not recognise, or a
reply it cannot read, is **unknown** ("JARVIS needs an update"), never a match.
Other top-level fields only describe the model and are ignored, because Ollama
versions differ in them.

Not in scope (EIP Section 6): a model file edited in place, or a false Ollama
on this computer; both need control of the computer account, and a false
Ollama can claim any identity.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

MATCH = "match"
DIFFERENT = "different"
UNKNOWN = "unknown"

# Why the identity is unknown, for the Administrator's screen.
NOT_RUNNING = "not_running"
NOT_DOWNLOADED = "not_downloaded"
UNREADABLE = "unreadable"
NEEDS_UPDATE = "needs_update"

# The settings JARVIS understands. Anything else is unknown (D-5).
_ALLOWED = frozenset({"FROM", "TEMPLATE", "PARAMETER", "LICENSE"})
_CHANGES_BEHAVIOUR = frozenset({"SYSTEM", "MESSAGE", "ADAPTER"})
_BLOB = re.compile(r"(?:^|[\\/])sha256-([0-9a-f]{64})$")
_DIRECTIVE = re.compile(r"^([A-Za-z]+)(?:[ \t]+(.*))?$", re.DOTALL)


@dataclass(frozen=True)
class KnownIdentity:
    """One known good checker: its weights, its template and its parameters."""

    weights_sha256: str
    template_sha256: str
    parameters: frozenset[tuple[str, str]]

    def complete(self) -> bool:
        return bool(
            re.fullmatch(r"[0-9a-f]{64}", self.weights_sha256)
            and re.fullmatch(r"[0-9a-f]{64}", self.template_sha256)
            and self.parameters
        )


@dataclass(frozen=True)
class CheckerIdentity:
    state: str
    reason: str | None = None

    @property
    def matches(self) -> bool:
        return self.state == MATCH


class ModelfileError(ValueError):
    """The description could not be read."""


_SETTING_LINE = re.compile(r"^[A-Z]+(?:[ \t]|$)")


def _plain(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _ends_quoted_value(lines: list[str], index: int) -> bool:
    """Whether the next line that is not blank or a comment starts a setting,
    or there is none."""

    while index < len(lines):
        line = lines[index].lstrip()
        if line.strip() and not line.startswith("#"):
            return bool(_SETTING_LINE.match(line))
        index += 1
    return True


def parse_modelfile(
    text: str, licence: str | None = None, template: str | None = None
) -> list[tuple[str, str]]:
    """(SETTING, value) pairs from the description `ollama show` writes.

    A setting starts a line; `#` starts a comment line. A value in triple
    quotes may run over several lines (the template). A licence over several
    lines is written in single double quotes without escaping, so its own
    text may hold quotes. Ollama also gives the licence texts on their own
    (`licence`, joined by line breaks), so a licence ends where its text, as
    given there, ends: at a line ending in `"`, followed by a setting line
    or the end, where the text so far is the next licence in `licence`
    (implementation review, Copilot M1: a guess from the text alone could
    end early on an unusual licence and lock out the genuine checker).
    Without `licence`, the first such line ends it. A template written in
    single double quotes (one over several lines with no `"` in it) ends the
    same way, where the text so far equals `template` (implementation review,
    Antigravity M1). Blank and comment lines may come between such a value
    and the next setting (Antigravity L1). Ending wrongly can only
    make licence lines read as settings - unknown or different, so the
    checker is refused, never wrongly trusted; `identify` also requires the
    licence texts read to equal the `license` field.

    Raises `ModelfileError` for text it cannot read."""

    settings: list[tuple[str, str]] = []
    # Lines end at "\n" only (a "\r" before it is dropped): `splitlines`
    # would also break at characters a licence's own text may hold.
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    while lines and not lines[-1].strip():
        lines.pop()
    remaining = None if licence is None else _plain(licence)
    whole_template = None if template is None else _plain(template)
    index = 0
    while index < len(lines):
        line = lines[index].lstrip()
        index += 1
        if not line.strip() or line.startswith("#"):
            continue
        match = _DIRECTIVE.match(line)
        if match is None:
            raise ModelfileError("A line that is not a setting.")
        name, value = match.group(1).upper(), (match.group(2) or "")
        if value.startswith('"""'):
            body = value[3:]
            while '"""' not in body:
                if index >= len(lines):
                    raise ModelfileError("A quoted value that never ends.")
                body += "\n" + lines[index]
                index += 1
            value, _, rest = body.partition('"""')
            if rest.strip():
                raise ModelfileError("Text after a quoted value.")
        elif name in ("LICENSE", "TEMPLATE") and value.startswith('"'):
            body = value[1:]
            while True:
                if body.endswith('"') and _ends_quoted_value(lines, index):
                    candidate = _plain(body[:-1])
                    if name == "TEMPLATE":
                        if whole_template is None or whole_template == candidate:
                            break
                    elif remaining is None:
                        break
                    elif remaining == candidate:
                        remaining = ""
                        break
                    elif remaining.startswith(candidate + "\n"):
                        remaining = remaining[len(candidate) + 1 :]
                        break
                if index >= len(lines):
                    raise ModelfileError("A quoted value that never ends.")
                body += "\n" + lines[index]
                index += 1
            value = body[:-1]
        settings.append((name, value))
    return settings


def _parameter(value: str) -> tuple[str, str]:
    parts = value.split(None, 1)
    if len(parts) != 2:
        raise ModelfileError("A parameter without a value.")
    return parts[0].lower(), " ".join(parts[1].split()).strip('"')


def _empty(value: object) -> bool:
    return value is None or value in ("", [], {})


def _same_text(first: str, second: str) -> bool:
    """Equal once line endings are made alike: a model made from a file with
    Windows line endings keeps "\r" in its stored text, which the
    description's lines lose."""

    return _plain(first) == _plain(second)


def _parameters_differ(show: Mapping, known: list[KnownIdentity]) -> bool:
    """Whether Ollama's own `parameters` field already shows settings no known
    checker has. Used only when the description cannot be read, so a changed
    checker is still named as changed (Antigravity M1); it never makes a
    match."""

    stated = show.get("parameters")
    if not isinstance(stated, str):
        return False
    try:
        parameters = frozenset(_parameter(line) for line in stated.split("\n") if line.strip())
    except ModelfileError:
        return True
    return all(parameters != identity.parameters for identity in known)


def identify(show: object, known: Iterable[KnownIdentity]) -> CheckerIdentity:
    """The identity of the model `/api/show` described in `show`."""

    if not isinstance(show, Mapping):
        return CheckerIdentity(UNKNOWN, UNREADABLE)
    modelfile, template = show.get("modelfile"), show.get("template")
    if not isinstance(modelfile, str) or not modelfile.strip() or not isinstance(template, str) or not template:
        return CheckerIdentity(UNKNOWN, UNREADABLE)
    known = list(known)
    # Different first, so a changed checker is named as changed - Ollama's
    # own fields before the description, which a changed checker's settings
    # can make unreadable (Antigravity M1).
    if not all(_empty(show.get(field)) for field in ("system", "messages", "projector_info")):
        return CheckerIdentity(DIFFERENT)
    stated = show.get("license")
    if isinstance(stated, list):
        stated = "\n".join(str(item) for item in stated)
    try:
        settings = parse_modelfile(modelfile, stated if isinstance(stated, str) else None, template)
    except ModelfileError:
        if _parameters_differ(show, known):
            return CheckerIdentity(DIFFERENT)
        return CheckerIdentity(UNKNOWN, UNREADABLE)
    names = [name for name, _ in settings]
    if any(name in _CHANGES_BEHAVIOUR for name in names):
        return CheckerIdentity(DIFFERENT)
    if any(name not in _ALLOWED for name in names):
        return CheckerIdentity(UNKNOWN, NEEDS_UPDATE)
    sources = [value for name, value in settings if name == "FROM"]
    if len(sources) != 1 or names.count("TEMPLATE") != 1:
        return CheckerIdentity(DIFFERENT)
    # The description must agree with Ollama's own fields, or it was not read
    # as Ollama meant it.
    if not _same_text(next(value for name, value in settings if name == "TEMPLATE"), template):
        return CheckerIdentity(UNKNOWN, UNREADABLE)
    licences = [value for name, value in settings if name == "LICENSE"]
    if licences and not (isinstance(stated, str) and _same_text(stated, "\n".join(licences))):
        return CheckerIdentity(UNKNOWN, UNREADABLE)
    weights = _BLOB.search(sources[0].strip().strip('"'))
    if weights is None:
        return CheckerIdentity(DIFFERENT)
    try:
        parameters = frozenset(_parameter(value) for name, value in settings if name == "PARAMETER")
    except ModelfileError:
        return CheckerIdentity(UNKNOWN, UNREADABLE)
    template_sha256 = hashlib.sha256(template.encode("utf-8")).hexdigest()
    for identity in known:
        if (
            identity.complete()
            and weights.group(1) == identity.weights_sha256
            and template_sha256 == identity.template_sha256
            and parameters == identity.parameters
        ):
            return CheckerIdentity(MATCH)
    return CheckerIdentity(DIFFERENT)


__all__ = [
    "DIFFERENT",
    "MATCH",
    "NEEDS_UPDATE",
    "NOT_DOWNLOADED",
    "NOT_RUNNING",
    "UNKNOWN",
    "UNREADABLE",
    "CheckerIdentity",
    "KnownIdentity",
    "ModelfileError",
    "identify",
    "parse_modelfile",
]
