"""A provider endpoint must be an http:// or https:// address (ESR-0062 WP2,
EIP-ESR0062-002 F3; WR-ESR0061-002 F3).

`urllib` would otherwise open `file://` or `ftp://`. Kept inside `sentinel`,
which does not depend on `jarvis`, so it stays extractable.

`open_url` (ESR-0063 WP7, EIP-ESR0063-007 F5, EBG-0204) is how every request
to Ollama is made. `urllib` follows the computer's proxy settings, and the
usual Windows "bypass for local addresses" setting covers `localhost` but not
`127.0.0.1`, so a conversation with the local model could otherwise be sent
to a proxy and leave the computer. A request to this computer's own address
never uses a proxy; any other address still follows the settings.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse
import urllib.request
from typing import Any

from sentinel.providers import ProviderError


def require_http_endpoint(endpoint: str, provider: str) -> str:
    """Return `endpoint`, or raise a non-retryable ProviderError that never
    repeats the address (it may hold a user name or password)."""

    try:
        parsed = urllib.parse.urlparse(endpoint)
        hostname = parsed.hostname
    except ValueError:
        parsed, hostname = None, None
    if parsed is None or parsed.scheme.lower() not in {"http", "https"} or not hostname:
        msg = f"{provider} endpoint must start with http:// or https:// and name a host."
        raise ProviderError(msg, transient=False)
    return endpoint


# Digits and dots only: some systems' inet_aton ignores whatever follows a
# space character (post-commit review, Copilot L1).
_NUMERIC_SHORTHAND = re.compile(r"[0-9]+(?:\.[0-9]+){0,3}")

_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def is_this_computer(url: str) -> bool:
    """Whether `url` names this computer itself: `localhost` or a loopback
    address such as 127.0.0.1 or ::1."""

    try:
        hostname = urllib.parse.urlparse(url).hostname
    except ValueError:
        return False
    if not hostname:
        return False
    hostname = hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        # Shorthand such as 127.1, which the connection itself accepts.
        if _NUMERIC_SHORTHAND.fullmatch(hostname) is None:
            return False
        try:
            address = ipaddress.ip_address(socket.inet_aton(hostname))
        except (OSError, ValueError):
            return False
    # 0.0.0.0 also connects to this computer (implementation review, Copilot).
    return address.is_loopback or address.is_unspecified


def open_url(request: str | urllib.request.Request, timeout: float) -> Any:
    """`urllib.request.urlopen`, except that a request to this computer never
    goes through a proxy."""

    url = request.full_url if isinstance(request, urllib.request.Request) else request
    if is_this_computer(url):
        return _DIRECT_OPENER.open(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout)
