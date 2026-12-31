"""Ollama by address, never through a proxy, and a quick close (ESR-0063 WP7,
EIP-ESR0063-007 F5, EBG-0204).

The proxy tests run a real fake Ollama and a real fake proxy on this computer:
with a proxy set and no bypass list, no request to this computer may reach
the proxy, at any of the places JARVIS calls Ollama.
"""

from __future__ import annotations

import http.server
import json
import threading
import time
import urllib.request
from collections.abc import Iterator

import pytest

from jarvis.interfaces import model_warmup, moderation, ollama_setup
from jarvis.interfaces.model_warmup import ModelWarmup
from jarvis.tests.checker_fixture import with_known_checker
from sentinel import ollama_provider
from sentinel.endpoints import is_this_computer, open_url


def test_the_default_address_is_ipv4_loopback_not_localhost():
    assert ollama_setup.DEFAULT_ENDPOINT == "http://127.0.0.1:11434"
    assert ollama_provider.DEFAULT_ENDPOINT == "http://127.0.0.1:11434"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:11434",
        "http://127.8.9.10/x",
        "http://localhost:11434/api",
        "http://LOCALHOST.:1",
        "http://ollama.localhost:1",
        "http://[::1]:11434",
        "http://0.0.0.0:11434",
        "http://127.1:11434",
    ],
)
def test_this_computers_addresses_are_recognised(url):
    assert is_this_computer(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://192.168.1.20:11434",
        "http://localhost.example.com",
        "http://notlocalhost",
        "https://api.anthropic.com",
        "http://[::2]",
        "http://",
        "not a url",
        "http://[bad",
        "http://128.1:11434",
        "http://127.0.0.1\x0cexample.com",
        "http://127.0.0.1 example.com",
    ],
)
def test_other_addresses_are_not(url):
    assert not is_this_computer(url)


class _Recorder(http.server.BaseHTTPRequestHandler):
    hits: list[str]

    def _answer(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        type(self).hits.append(self.path)
        body = json.dumps({"response": "ok", "message": {"content": "safe"}, "status": "success"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = _answer
    do_POST = _answer

    def log_message(self, *_args) -> None:
        return


def _serve(hits: list[str]) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = type("Handler", (_Recorder,), {"hits": hits})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


@pytest.fixture
def proxy_and_ollama(monkeypatch) -> Iterator[tuple[list[str], list[str], str]]:
    proxy_hits: list[str] = []
    ollama_hits: list[str] = []
    proxy, proxy_url = _serve(proxy_hits)
    ollama, ollama_url = _serve(ollama_hits)
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy"):
        monkeypatch.setenv(name, proxy_url)
    # urllib reads the proxy settings once, when its shared opener is first
    # built; start each test from fresh settings.
    monkeypatch.setattr(urllib.request, "_opener", None)
    try:
        yield proxy_hits, ollama_hits, ollama_url
    finally:
        proxy.shutdown()
        ollama.shutdown()


def _post(transport_url: str) -> list[object]:
    return [transport_url, json.dumps({"model": "m"}).encode(), 5.0]


def test_every_ollama_call_site_bypasses_the_proxy(proxy_and_ollama):
    proxy_hits, ollama_hits, ollama_url = proxy_and_ollama
    port = ollama_url.rsplit(":", 1)[1]

    for base in (ollama_url, f"http://localhost:{port}"):
        moderation._default_transport(*_post(f"{base}/api/chat"))
        model_warmup._default_transport(*_post(f"{base}/api/generate"))
        ollama_setup._default_http_get(f"{base}/api/tags", 5.0)
        ollama_provider._default_transport(f"{base}/api/generate", b"{}", {"Content-Type": "application/json"}, 5.0)
        request = urllib.request.Request(f"{base}/api/pull", data=b"{}", method="POST")
        manager = ollama_setup.PullManager(base, ())
        with manager._opener(request, timeout=5.0) as response:
            response.read()

    assert proxy_hits == []
    assert ollama_hits.count("/api/chat") == 2 and ollama_hits.count("/api/pull") == 2
    assert len(ollama_hits) == 10


def test_without_the_helper_the_proxy_would_have_been_used(proxy_and_ollama):
    """Shows the test above proves something: plain urllib goes to the proxy."""

    proxy_hits, ollama_hits, ollama_url = proxy_and_ollama

    with urllib.request.urlopen(f"{ollama_url}/api/tags", timeout=5.0) as response:
        response.read()

    assert len(proxy_hits) == 1 and ollama_hits == []


def test_other_addresses_still_follow_the_proxy(proxy_and_ollama):
    proxy_hits, ollama_hits, _ = proxy_and_ollama

    with open_url("http://ollama-elsewhere.invalid:11434/api/tags", 5.0) as response:
        response.read()

    assert proxy_hits == ["http://ollama-elsewhere.invalid:11434/api/tags"]
    assert ollama_hits == []


def _slow_transport(seconds: float, calls: list[str]):
    def transport(url: str, body: bytes, timeout: float) -> bytes:
        calls.append(json.loads(body)["model"])
        time.sleep(seconds)
        return b"{}"

    return transport


def test_the_models_are_let_go_at_the_same_time():
    calls: list[str] = []
    # Never the real Ollama: before ESR-0063 WP12 this checker had no fake, so
    # every run loaded the real checker on the computer and left it loaded.
    service = moderation.ModerationService("http://127.0.0.1:11434", transport=with_known_checker(lambda url, body, timeout: b"{}"))
    chosen = {"model": "qwen3.5:4b"}
    warmup = ModelWarmup(
        "http://127.0.0.1:11434",
        lambda: chosen["model"],
        service,
        transport=_slow_transport(0.7, calls),
        start_thread=lambda target: target(),
    )
    warmup.start()
    chosen["model"] = "qwen3.5:2b"
    calls.clear()

    started = time.monotonic()
    warmup.unload()
    elapsed = time.monotonic() - started

    assert sorted(calls) == sorted(["qwen3.5:4b", service.model, "qwen3.5:2b"])
    assert elapsed < 1.3  # three at 0.7 s each one after another would be 2.1 s


def test_closing_never_waits_much_over_a_second_whatever_ollama_does():
    calls: list[str] = []
    warmup = ModelWarmup(
        "http://127.0.0.1:11434",
        lambda: "qwen3.5:4b",
        moderation.ModerationService("http://127.0.0.1:11434", transport=with_known_checker(lambda url, body, timeout: b"{}")),
        transport=_slow_transport(5.0, calls),
        start_thread=lambda _target: None,
    )

    started = time.monotonic()
    warmup.unload()

    assert time.monotonic() - started < model_warmup.UNLOAD_TIMEOUT_SECONDS + 0.3
    assert len(calls) == 2
