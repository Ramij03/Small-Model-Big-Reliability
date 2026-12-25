import http.client
import io
import json
import ssl
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from bench import client as client_module
from bench.client import Client, ModelError, RejectedOutput


@pytest.fixture
def server():
    """A local stand-in for a provider. Set `server.answer` to (status, body)."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.server.seen = (self.path, dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            if self.server.delay:
                time.sleep(self.server.delay)
            busy = self.server.busy.pop(0) if self.server.busy else None
            status, body = busy or self.server.answer
            self.send_response(status)
            if self.server.retry_after:
                self.send_header("Retry-After", self.server.retry_after)
            if self.server.cut_off:
                self.send_header("Content-Length", "9999")
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
    http.delay, http.busy, http.retry_after, http.cut_off = 0, [], None, False
    http.url = f"http://127.0.0.1:{http.server_port}/v1"
    yield http
    http.shutdown()


GOOD = json.dumps({"choices": [{"message": {"role": "assistant", "content": "سلام"}}]})


def test_no_key_means_no_authorization_header(server):
    server.answer = (200, GOOD)
    Client(server.url, "m", "", {})([], [], seed=0, timeout=5)
    assert "Authorization" not in server.seen[1]


def test_sends_the_settings_and_returns_the_reply(server):
    server.answer = (200, GOOD)
    client = Client(server.url, "m", "secret", {"temperature": 0.7})
    answer = client([{"role": "user", "content": "hi"}], [{"x": 1}], seed=4, timeout=5)
    assert answer["choices"][0]["message"]["content"] == "سلام"
    path, headers, body = server.seen
    assert path == "/v1/chat/completions" and headers["Authorization"] == "Bearer secret"
    assert body == {"model": "m", "messages": [{"role": "user", "content": "hi"}], "tools": [{"x": 1}], "seed": 4, "temperature": 0.7}


@pytest.mark.parametrize("answer", [(500, "boom"), (200, "not json"), (200, "{}"), (200, '{"choices": []}')])
def test_a_bad_answer_is_a_model_error(server, answer):
    server.answer = answer
    with pytest.raises(ModelError):
        Client(server.url, "m", "", {})([], [], seed=0, timeout=5)


def test_an_unreachable_provider_is_a_model_error():
    with pytest.raises(ModelError):
        Client("http://127.0.0.1:9/v1", "m", "", {})([], [], seed=0, timeout=2)


def test_the_key_never_appears_in_an_error(server):
    server.answer = (401, "bad key: secret")
    with pytest.raises(ModelError) as error:
        Client(server.url, "m", "secret\n", {})([], [], seed=0, timeout=5)
    assert "secret" not in str(error.value) and "401" in str(error.value)
    with pytest.raises(ModelError) as error:
        Client(server.url, "m", "sec\nret", {})([], [], seed=0, timeout=5)
    assert "ret" not in str(error.value)


def test_a_slow_answer_is_a_timeout(server):
    server.answer, server.delay = (200, GOOD), 1
    with pytest.raises(TimeoutError):
        Client(server.url, "m", "", {})([], [], seed=0, timeout=0.2)


@pytest.mark.parametrize("hang", [
    TimeoutError(),  # while waiting for the answer
    urllib.error.URLError(TimeoutError()),  # while connecting or sending
    urllib.error.URLError(ssl.SSLEOFError("EOF occurred in violation of protocol")),
    ConnectionResetError(),
    http.client.IncompleteRead(b"{"),  # while reading the answer
    ssl.SSLError("record layer failure"),
])
def test_a_hosted_request_that_gets_lost_is_sent_again(monkeypatch, naps, hang):
    limits, replies = [], [hang, io.BytesIO(GOOD.encode())]

    def urlopen(_, timeout):
        limits.append(timeout)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(client_module.urllib.request, "urlopen", urlopen)
    assert "waited" in Client("http://x/v1", "m", "", {}, stall=60)([], [], seed=0, timeout=100)
    assert limits == [60, 60]


def test_running_out_of_the_tasks_own_time_is_still_a_timeout(server):
    server.answer, server.delay = (200, GOOD), 1
    with pytest.raises(TimeoutError):
        Client(server.url, "m", "", {}, stall=60)([], [], seed=0, timeout=0.2)


@pytest.mark.parametrize("answer, kind", [
    ((400, "context too long"), RejectedOutput),
    ((500, "error parsing tool call: raw='{'"), RejectedOutput),
    ((500, "XML syntax error on line 8: element <function> closed by </parameter>"), RejectedOutput),  # Ollama, Qwen
    ((500, "expected element type <function> but have <tool>"), RejectedOutput),
    ((500, "out of memory"), ModelError),
])
def test_the_models_own_mistakes_are_told_apart_from_provider_failures(server, answer, kind):
    server.answer = answer
    with pytest.raises((ModelError, RejectedOutput)) as error:
        Client(server.url, "m", "", {})([], [], seed=0, timeout=5)
    assert type(error.value) is kind


@pytest.fixture
def naps(monkeypatch):
    taken = []
    monkeypatch.setattr(client_module.time, "sleep", taken.append)
    return taken


@pytest.mark.parametrize("busy", [(429, "slow down"), (503, "try later"), (504, ""), (400, "DEGRADED function cannot be invoked")])
def test_a_busy_provider_is_asked_again(server, naps, busy):
    server.answer, server.busy = (200, GOOD), [busy, busy]
    answer = Client(server.url, "m", "", {})([], [], seed=0, timeout=5)
    assert answer["choices"] and "waited" in answer
    assert naps == [5, 10]


def test_the_wait_the_provider_asks_for_is_used(server, naps):
    server.answer, server.busy, server.retry_after = (200, GOOD), [(429, "")] * 3, "7"
    Client(server.url, "m", "", {})([], [], seed=0, timeout=5)
    assert naps == [7, 7, 7]
    server.busy, server.retry_after = [(429, "")], "Wed, 21 Oct 2026 07:28:00 GMT"
    Client(server.url, "m", "", {})([], [], seed=0, timeout=5)
    assert naps[3:] == [5]


def test_a_provider_that_stays_busy_is_a_model_error(server, naps):
    server.answer = (429, "slow down")
    with pytest.raises(ModelError, match="429"):
        Client(server.url, "m", "", {})([], [], seed=0, timeout=5)
    assert 300 < sum(naps) <= client_module.MAX_WAIT


def test_the_time_of_a_failed_request_counts_toward_the_longest_wait(monkeypatch, naps):
    clock, asked = [0], []

    def ask(*_):
        asked.append(1)
        clock[0] += 290
        raise client_module.Busy("HTTP 504", 0)

    monkeypatch.setattr(client_module.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(Client, "_ask", ask)
    with pytest.raises(ModelError, match="504"):
        Client("http://x/v1", "m", "", {})([], [], seed=0, timeout=300)
    assert len(asked) == 3


def test_an_answer_at_the_first_try_did_not_wait(server):
    server.answer = (200, GOOD)
    assert "waited" not in Client(server.url, "m", "", {})([], [], seed=0, timeout=5)


@pytest.mark.parametrize("answer", [(500, "half an ans"), (200, GOOD[:20])])
def test_an_answer_that_is_cut_off_is_a_model_error(server, answer):
    server.answer, server.cut_off = answer, True
    with pytest.raises(ModelError):
        Client(server.url, "m", "", {})([], [], seed=0, timeout=5)


def test_an_absurd_wait_is_a_model_error(server, naps):
    server.answer, server.retry_after = (429, ""), "9" * 5000
    with pytest.raises(ModelError, match="429"):
        Client(server.url, "m", "", {})([], [], seed=0, timeout=5)


def test_the_provider_cannot_claim_that_we_waited(server):
    server.answer = (200, json.dumps({**json.loads(GOOD), "waited": "long"}))
    assert "waited" not in Client(server.url, "m", "", {})([], [], seed=0, timeout=5)


def test_a_broken_connection_is_a_model_error(monkeypatch):
    import http.client
    import urllib.request

    def broken(*_, **__):
        raise http.client.IncompleteRead(b"")

    monkeypatch.setattr(urllib.request, "urlopen", broken)
    with pytest.raises(ModelError):
        Client("http://x/v1", "m", "", {})([], [], seed=0, timeout=5)


def test_the_key_is_not_sent_on_when_the_provider_redirects():
    seen = []

    class Elsewhere(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()

        def do_GET(self):
            seen.append(dict(self.headers))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(GOOD.encode())

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Elsewhere)
    threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
    Client(f"http://127.0.0.1:{http.server_port}/v1", "m", "secret", {})([], [], seed=0, timeout=5)
    http.shutdown()
    assert len(seen) == 1 and "secret" not in str(seen)


def test_a_key_cut_in_half_by_a_long_error_is_still_hidden(server):
    server.answer = (401, "x" * 495 + "secretkey")
    with pytest.raises(ModelError) as error:
        Client(server.url, "m", "secretkey", {})([], [], seed=0, timeout=5)
    assert "secre" not in str(error.value)
