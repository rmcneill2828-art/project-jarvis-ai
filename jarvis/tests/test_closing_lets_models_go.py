"""Closing lets the local models go, even mid-reply (ESR-0063 WP12, EIP-ESR0063-012 C1-C4, EBG-0213).

Every HTTP call is faked: each fake Ollama records the body it was sent.
"""

from __future__ import annotations

import io
import json
import threading
import time

import pytest

from jarvis.config.ollama_models import CLASSIFIER
from jarvis.guardian.runtime import GuardianRuntime
from jarvis.identity.service import ProfileService
from jarvis.identity.store import ProfileStore
from jarvis.interfaces.conversation import ConversationResponse
from jarvis.interfaces.model_warmup import FAILED, KEEP_ALIVE_WHILE_RUNNING, KeepAlive, ModelWarmup
from jarvis.interfaces.moderation import ModerationService
from jarvis.interfaces.stdio_rpc import StdioRpcServer, build_default_runtime
from jarvis.tests.checker_fixture import with_known_checker
from jarvis.tests.household import ensure_administrator_with_pin, rpc
from sentinel.ollama_provider import OllamaProvider
from sentinel.provider_config import ProviderConfiguration
from sentinel.providers import ProviderError, ProviderRequest

CONVERSATION = "http://127.0.0.1:11434"
CHECKER = "http://127.0.0.1:11500"


class _Ollama:
    """Records (address, body) for every call; answers like Ollama."""

    def __init__(self, reply: dict | None = None, fail: Exception | None = None) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.reply = reply or {"done": True}
        self.fail = fail
        self.lock = threading.Lock()

    def __call__(self, url, body, *rest):
        with self.lock:
            self.calls.append((url, json.loads(body)))
        if self.fail is not None:
            raise self.fail
        return json.dumps(self.reply).encode()

    def unloads(self) -> set[tuple[str, str]]:
        with self.lock:
            return {
                (url.rsplit("/api/", 1)[0], body["model"])
                for url, body in self.calls
                if body.get("keep_alive") == 0 and "prompt" not in body and "messages" not in body
            }


def _inline(target):
    target()


# --- C1: KeepAlive ---------------------------------------------------------------------------------------


def test_minus_one_while_running_then_zero_once_closing():
    keep_alive = KeepAlive(_Ollama())
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b") as value:
        assert value == KEEP_ALIVE_WHILE_RUNNING == -1
    keep_alive.close()
    with keep_alive.scope(CONVERSATION, "qwen3.5:2b") as value:
        assert value == 0
    # Only a model sent -1 is recorded.
    assert keep_alive.pinned == ((CONVERSATION, "qwen3.5:4b"),)


def test_every_model_sent_minus_one_is_recorded_at_its_own_address():
    keep_alive = KeepAlive(_Ollama())
    for endpoint, model in ((CONVERSATION, "qwen3.5:4b"), (CONVERSATION + "/", "qwen3.5:2b"), (CHECKER, CLASSIFIER.tag)):
        with keep_alive.scope(endpoint, model):
            pass
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b"):
        pass
    assert keep_alive.pinned == ((CONVERSATION, "qwen3.5:4b"), (CONVERSATION, "qwen3.5:2b"), (CHECKER, CLASSIFIER.tag))


@pytest.mark.parametrize("failure", [TimeoutError(), OSError("refused"), RuntimeError("anything")])
def test_a_request_that_fails_still_counts_as_ended(failure):
    keep_alive = KeepAlive(_Ollama())
    with pytest.raises(type(failure)), keep_alive.scope(CONVERSATION, "qwen3.5:4b"):
        assert keep_alive.running == 1
        raise failure
    assert keep_alive.running == 0


def test_the_lock_is_never_held_during_a_request():
    keep_alive = KeepAlive(_Ollama())
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b"):
        # Another thread can read and close while this request is "on the wire".
        seen = []
        thread = threading.Thread(target=lambda: seen.append((keep_alive.closing, keep_alive.running)))
        thread.start()
        thread.join(1)
        assert seen == [(False, 1)]


# --- C2: closing -------------------------------------------------------------------------------------------


def test_closing_lets_every_recorded_model_go_at_its_own_address():
    ollama = _Ollama()
    keep_alive = KeepAlive(ollama, start_thread=_inline)
    for endpoint, model in ((CONVERSATION, "qwen3.5:4b"), (CONVERSATION, "qwen3.5:2b"), (CHECKER, CLASSIFIER.tag)):
        with keep_alive.scope(endpoint, model):
            pass
    keep_alive.close()
    assert ollama.unloads() == {(CONVERSATION, "qwen3.5:4b"), (CONVERSATION, "qwen3.5:2b"), (CHECKER, CLASSIFIER.tag)}
    assert all(url.endswith("/api/generate") for url, _ in ollama.calls)
    ollama.calls.clear()
    keep_alive.close()  # a second close does nothing
    assert ollama.calls == []


def test_an_idle_close_unloads_once_and_the_exit_does_not_unload_again():
    ollama = _Ollama()
    started = []
    keep_alive = KeepAlive(ollama, start_thread=started.append)
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b"):
        pass
    keep_alive.close()
    assert len(ollama.calls) == 1 and started == []  # nothing running, so no repeat
    keep_alive.finish()
    assert len(ollama.calls) == 1  # C3


def test_the_unload_repeats_while_a_request_runs_and_once_after_it_ends():
    ollama = _Ollama()
    keep_alive = KeepAlive(ollama, repeat_seconds=0.05)
    entered, release = threading.Event(), threading.Event()

    def reply():
        with keep_alive.scope(CONVERSATION, "qwen3.5:4b"):
            entered.set()
            release.wait(5)

    worker = threading.Thread(target=reply)
    worker.start()
    entered.wait(5)
    keep_alive.close()
    time.sleep(0.3)
    while_running = len(ollama.calls)
    assert while_running >= 3  # the first, then repeats every 0.05 s
    release.set()
    worker.join(5)
    deadline = time.monotonic() + 3
    while keep_alive.running and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.3)
    after = len(ollama.calls)
    assert after > while_running  # once more after the last request ended
    time.sleep(0.3)
    assert len(ollama.calls) == after  # and then it stops
    assert ollama.unloads() == {(CONVERSATION, "qwen3.5:4b")}


def test_the_exit_unloads_again_when_a_request_was_running_at_closing():
    ollama = _Ollama()
    keep_alive = KeepAlive(ollama, start_thread=lambda target: None)  # no repeat thread
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b"):
        keep_alive.close()
    count = len(ollama.calls)
    keep_alive.finish()
    assert len(ollama.calls) == count + 1
    keep_alive.finish()  # once only
    assert len(ollama.calls) == count + 1


def test_the_exit_unloads_again_when_a_request_started_after_an_idle_close():
    """Antigravity WP12 implementation review L2: a request that starts after
    an idle close (it sends 0, but a load may already be under way) still
    earns the last unload at exit."""

    ollama = _Ollama()
    started = []
    keep_alive = KeepAlive(ollama, start_thread=started.append)
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b"):
        pass
    keep_alive.close()
    assert len(ollama.calls) == 1 and started == []
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b") as value:
        assert value == 0
    keep_alive.finish()
    assert len(ollama.calls) == 2
    assert ollama.unloads() == {(CONVERSATION, "qwen3.5:4b")}


def test_the_exit_unloads_when_closing_never_began():
    ollama = _Ollama()
    keep_alive = KeepAlive(ollama)
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b"):
        pass
    keep_alive.finish()
    assert ollama.unloads() == {(CONVERSATION, "qwen3.5:4b")}
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b") as value:
        assert value == 0


def test_closing_never_waits_much_over_a_second_whatever_ollama_does():
    def slow(url, body, timeout):
        time.sleep(5)
        return b"{}"

    keep_alive = KeepAlive(slow)
    for model in ("qwen3.5:4b", "qwen3.5:2b"):
        with keep_alive.scope(CONVERSATION, model):
            pass
    started = time.monotonic()
    keep_alive.close()
    assert time.monotonic() - started < 1.3


# --- C1: the provider, the checker and the start-up load use it ---------------------------------------------


def _provider(ollama, keep_alive=None, model=lambda: "qwen3.5:4b"):
    configuration = ProviderConfiguration(
        provider_name="ollama", default_capability="text-generation", default_model="qwen3.5:4b", endpoint=CONVERSATION
    )
    return OllamaProvider(configuration, transport=ollama, model_source=model, keep_alive=keep_alive)


def _request():
    return ProviderRequest(capability="text-generation", prompt="hello")


def test_the_conversation_sends_what_keep_alive_says_and_is_recorded():
    ollama = _Ollama({"response": "hi"})
    keep_alive = KeepAlive(_Ollama())
    provider = _provider(ollama, keep_alive)
    provider.execute(_request())
    assert ollama.calls[-1][1]["keep_alive"] == -1
    assert keep_alive.pinned == ((CONVERSATION, "qwen3.5:4b"),) and keep_alive.running == 0
    keep_alive.close()
    provider.execute(_request())
    assert ollama.calls[-1][1]["keep_alive"] == 0


def test_without_keep_alive_sentinel_still_sends_minus_one():
    ollama = _Ollama({"response": "hi"})
    _provider(ollama).execute(_request())
    assert ollama.calls[-1][1]["keep_alive"] == -1


def test_a_conversation_request_that_times_out_still_counts_as_ended():
    keep_alive = KeepAlive(_Ollama())
    with pytest.raises(ProviderError):
        _provider(_Ollama(fail=TimeoutError()), keep_alive).execute(_request())
    assert keep_alive.running == 0


def test_the_checker_sends_what_keep_alive_says_at_its_own_address():
    ollama = _Ollama({"message": {"content": "safe"}})
    keep_alive = KeepAlive(_Ollama())
    checker = ModerationService(CHECKER, transport=with_known_checker(ollama), keep_alive=keep_alive)
    checker.check_input("hello")
    assert ollama.calls[-1][1]["keep_alive"] == -1
    assert keep_alive.pinned == ((CHECKER, CLASSIFIER.tag),)
    keep_alive.close()
    checker.check_input("hello")
    assert ollama.calls[-1][1]["keep_alive"] == 0


def test_the_start_up_load_is_recorded_through_the_shared_keep_alive():
    ollama = _Ollama()
    keep_alive = KeepAlive(ollama, start_thread=_inline)
    checker = ModerationService(CHECKER, transport=with_known_checker(ollama), keep_alive=keep_alive)
    warmup = ModelWarmup(CONVERSATION, lambda: "qwen3.5:4b", checker, transport=ollama, start_thread=_inline, keep_alive=keep_alive)
    warmup.start()
    assert warmup.keep_alive is keep_alive
    assert keep_alive.pinned == ((CONVERSATION, "qwen3.5:4b"), (CHECKER, CLASSIFIER.tag))


def test_a_load_that_finishes_after_closing_began_never_starts_the_checker_load():
    ollama = _Ollama()
    keep_alive = KeepAlive(ollama, start_thread=lambda target: None)
    checker_calls = []

    class _Checker:
        endpoint, model = CHECKER, CLASSIFIER.tag

        def prewarm(self):
            checker_calls.append(1)
            return True

    def load_then_close(url, body, timeout):
        if body and json.loads(body).get("prompt") == "":
            keep_alive.close()  # the app closes while the conversation model loads
        return b'{"done": true}'

    warmup = ModelWarmup(CONVERSATION, lambda: "qwen3.5:4b", _Checker(), transport=load_then_close, start_thread=_inline, keep_alive=keep_alive)
    warmup.start()
    assert checker_calls == []
    assert warmup.state == FAILED


def test_a_child_turn_closed_between_the_reply_and_its_check_sends_zero_to_the_checker():
    ollama = _Ollama({"message": {"content": "safe"}})
    keep_alive = KeepAlive(_Ollama(), start_thread=lambda target: None)
    checker = ModerationService(CHECKER, transport=with_known_checker(ollama), keep_alive=keep_alive)

    class _ClosingProvider:
        name = "fake"

        def generate(self, request):
            keep_alive.close()  # the app is closed while the reply is written
            return ConversationResponse(message="A story.", provider="fake", is_model_reply=True)

    runtime = GuardianRuntime(conversation_provider=_ClosingProvider(), moderation=checker, keep_alive=keep_alive)
    runtime.start()
    runtime.converse("Tell me a story", "child-1", role="Child")
    chats = [body for url, body in ollama.calls if url.endswith("/api/chat")]
    # The input check sent -1; every check of the reply, after closing began, sends 0.
    assert chats[0]["keep_alive"] == -1
    assert len(chats) > 1 and all(body["keep_alive"] == 0 for body in chats[1:])


# --- C1 wiring, C2 in the server -------------------------------------------------------------------------------


def test_the_runtime_shares_one_keep_alive_with_the_provider_the_checker_and_the_warm_up(tmp_path, monkeypatch):
    from jarvis.interfaces import stdio_rpc

    built = []

    class _Recorded(OllamaProvider):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            built.append(self)

    monkeypatch.setattr(stdio_rpc, "OllamaProvider", _Recorded)
    runtime = build_default_runtime(
        environ={"JARVIS_OLLAMA_ENDPOINT": "http://127.0.0.1:1", "JARVIS_MEMORY_DB_PATH": str(tmp_path / "personal.db")}
    )
    keep_alive = runtime.keep_alive
    assert isinstance(keep_alive, KeepAlive)
    assert runtime.moderation._keep_alive is keep_alive
    assert [provider._keep_alive for provider in built] == [keep_alive]
    server = StdioRpcServer(runtime, identity_service=ProfileService(ProfileStore(tmp_path / "profiles.db")))
    # The real construction: nothing listens on port 1, so the load fails at once.
    warmup = server.enable_model_warmup()
    assert warmup is not None and warmup.keep_alive is keep_alive


def test_a_model_changed_after_start_is_recorded_too(tmp_path, monkeypatch):
    runtime = build_default_runtime(
        environ={"JARVIS_OLLAMA_ENDPOINT": "http://127.0.0.1:1", "JARVIS_MEMORY_DB_PATH": str(tmp_path / "personal.db")}
    )
    server = StdioRpcServer(runtime, identity_service=ProfileService(ProfileStore(tmp_path / "profiles.db")))
    setup = runtime.ollama_setup
    ollama = _Ollama()
    warmup = ModelWarmup(
        "http://127.0.0.1:1", setup.choice.current, None, transport=ollama, start_thread=_inline, keep_alive=runtime.keep_alive
    )
    server.enable_model_warmup(warmup)
    first = setup.choice.current()
    ensure_administrator_with_pin(server)
    monkeypatch.setattr(setup, "installed_models", lambda: {"qwen3.5:4b", "qwen3.5:2b"})
    other = "qwen3.5:2b" if first != "qwen3.5:2b" else "qwen3.5:4b"
    rpc(server, "ollama.useModel", model=other)
    assert {model for _, model in runtime.keep_alive.pinned} >= {first, other}


class _WaitingProvider:
    name = "waiting"

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def generate(self, request):
        self.entered.set()
        self.release.wait(5)
        return ConversationResponse(message="done", provider=self.name, is_model_reply=True)


class _BlockingInput:
    """One request, then end of input only once the slow request has started."""

    def __init__(self, line, started):
        self.line = line
        self.started = started

    def __iter__(self):
        yield self.line
        self.started.wait(5)


def test_the_server_lets_the_models_go_before_waiting_for_a_reply_and_still_answers_it(tmp_path):
    provider = _WaitingProvider()
    ollama = _Ollama()
    keep_alive = KeepAlive(ollama, start_thread=lambda target: None)
    with keep_alive.scope(CONVERSATION, "qwen3.5:4b"):
        pass
    runtime = GuardianRuntime(conversation_provider=provider, keep_alive=keep_alive)
    runtime.start()
    server = StdioRpcServer(runtime, heartbeat_interval_seconds=9999.0, identity_service=ProfileService(ProfileStore(tmp_path / "profiles.db")))
    line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "guardian.converse", "params": {"message": "a long story"}}) + "\n"
    out = io.StringIO()

    def release_once_unloaded():
        deadline = time.monotonic() + 5
        while not ollama.unloads() and time.monotonic() < deadline:
            time.sleep(0.01)
        provider.release.set()

    threading.Thread(target=release_once_unloaded, daemon=True).start()
    server.serve_forever(in_stream=_BlockingInput(line, provider.entered), out_stream=out)

    assert ollama.unloads() == {(CONVERSATION, "qwen3.5:4b")}  # sent while the reply was still being written
    replies = [json.loads(text) for text in out.getvalue().splitlines() if '"id"' in text]
    assert replies[0]["result"]["message"] == "done"  # and the reply was still answered
