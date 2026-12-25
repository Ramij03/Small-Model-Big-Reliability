import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from bench.client import Client, ModelError, RejectedOutput


@pytest.fixture
def server():
    """A local stand-in for a provider. Set `server.answer` to (status, body)."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.server.seen = (self.path, dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            time.sleep(self.server.delay)
            status, body = self.server.answer
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    http.delay = 0
    http.url = f"http://127.0.0.1:{http.server_port}/v1"
    yield http
    http.shutdown()


GOOD = json.dumps({"choices": [{"message": {"role": "assistant", "content": "سلام"}}]})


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


@pytest.mark.parametrize("answer, kind", [
    ((400, "context too long"), RejectedOutput),
    ((500, "error parsing tool call: raw='{'"), RejectedOutput),
    ((500, "XML syntax error on line 8: element <function> closed by </parameter>"), RejectedOutput),  # Ollama, Qwen
    ((500, "expected element type <function> but have <tool>"), RejectedOutput),
    ((500, "out of memory"), ModelError),
    ((429, "slow down"), ModelError),
])
def test_the_models_own_mistakes_are_told_apart_from_provider_failures(server, answer, kind):
    server.answer = answer
    with pytest.raises((ModelError, RejectedOutput)) as error:
        Client(server.url, "m", "", {})([], [], seed=0, timeout=5)
    assert type(error.value) is kind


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
    threading.Thread(target=http.serve_forever, daemon=True).start()
    Client(f"http://127.0.0.1:{http.server_port}/v1", "m", "secret", {})([], [], seed=0, timeout=5)
    http.shutdown()
    assert len(seen) == 1 and "secret" not in str(seen)


def test_a_key_cut_in_half_by_a_long_error_is_still_hidden(server):
    server.answer = (401, "x" * 495 + "secretkey")
    with pytest.raises(ModelError) as error:
        Client(server.url, "m", "secretkey", {})([], [], seed=0, timeout=5)
    assert "secre" not in str(error.value)
