"""The Muse adapter (adapters/muse/): a stdlib-only path-one client, poller
and CLI, tested against a fake gateway HTTP server.

The fake gateway is local to this suite, not tests/helpers.py: it serves
the doorbell API's JSON shapes for an adapter that deliberately imports
nothing from the coop package, so a shared builder would fuse the adapter
to the gateway internals it must stay independent of.
"""

from __future__ import annotations

import importlib.util
import json
import ssl
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ADAPTER = Path(__file__).resolve().parents[2] / "adapters" / "muse" / "muse_coop.py"
spec = importlib.util.spec_from_file_location("muse_coop", ADAPTER)
muse_coop = importlib.util.module_from_spec(spec)
sys.modules["muse_coop"] = muse_coop
spec.loader.exec_module(muse_coop)

WAKE = {
    "wake_id": "w-1",
    "room": "mm:team",
    "room_id": "mm:abc",
    "bot": "alpha",
    "source": "addressed",
    "starting_thread": "p-1",
    "hwm": [1765700612400, "p-1"],
    "hint": {
        "source": "addressed",
        "starting_thread": "p-1",
        "threads": [{"thread": "p-1", "group": "must-reply", "closed_by": [],
                     "posts_left": 3, "words_left": 400}],
        "refused_last_turn": [],
        "previous_failure": None,
        "backoff_until": None,
        "degraded": False,
    },
    "trigger": {"post_id": "p-1", "author": "pat", "author_id": "u_1",
                "author_role": "owner", "thread_root": "p-1", "relayed": False},
    "rules_version": 11,
    "lease_expires_at": 9999999999.0,
    "reset": False,
}
POST = {
    "id": "p-1", "position": [1765700612400, "p-1"], "time": 1765700612.4,
    "thread": "p-1", "author": "pat", "author_id": "u_1",
    "author_role": "owner", "text": "@alpha what did we decide?",
    "kind": "human", "mentions": ["alpha"], "words": 5, "attachments": [],
}


class FakeGateway:
    """Scripted doorbell API. ``routes`` maps (method, path) to a list of
    (status, body) answers consumed in order; every request is recorded."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], list[tuple[int, dict]]] = {}
        self.requests: list[dict] = []
        gateway = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # keep test output clean
                pass

            def _answer(self, method):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                path = self.path.split("?")[0]
                gateway.requests.append({
                    "method": method, "path": self.path,
                    "headers": dict(self.headers), "raw": raw,
                    "json": json.loads(raw) if raw[:1] == b"{" else None,
                })
                answers = gateway.routes.get((method, path)) or [(404, {"error": "no route"})]
                status, body = answers.pop(0) if len(answers) > 1 else answers[0]
                payload = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                self._answer("GET")

            def do_POST(self):
                self._answer("POST")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()

    def seen(self, method, path):
        return [r for r in self.requests
                if r["method"] == method and r["path"].split("?")[0] == path]


@pytest.fixture()
def gateway():
    fake = FakeGateway()
    yield fake
    fake.close()


@pytest.fixture()
def config(gateway, tmp_path):
    return muse_coop.Config(
        gateway=gateway.address, token="test-token",
        state_dir=str(tmp_path / "state"), env={},
    )


@pytest.fixture()
def client(config):
    return muse_coop.Client(config)


def test_poll_sends_bearer_and_returns_wake(gateway, client):
    gateway.routes[("GET", "/v1/agents/me/wake")] = [(200, {"wake": WAKE})]
    assert client.poll(wait=0)["wake_id"] == "w-1"
    request = gateway.requests[0]
    assert request["headers"]["Authorization"] == "Bearer test-token"
    assert "wait=0" in request["path"]


def test_wake_to_inbox_fetches_rules_then_reads(gateway, config, tmp_path):
    gateway.routes[("GET", "/v1/agents/me/wake")] = [(200, {"wake": WAKE})]
    gateway.routes[("GET", "/v1/rules")] = [(200, {"version": 11, "text": "the rules"})]
    gateway.routes[("GET", "/v1/agents/me/posts")] = [
        (200, {"wake": WAKE, "posts": [POST]})
    ]
    state = muse_coop.State(config.state_dir)
    muse_coop.Poller(client=muse_coop.Client(config), state=state, wait=0).step()

    pending = state.pending()
    assert [p.name for p in pending] == ["w-1.json"]
    turn = json.loads(pending[0].read_text())
    assert turn["wake"]["wake_id"] == "w-1"
    assert turn["posts"][0]["author"] == "pat"
    assert (state.root / "rules.md").read_text() == "the rules"
    assert state.rules_version() == 11
    # The read went through the API with the wake id: that records the read
    # on the lease, so the worker's done is not a no-read failure.
    assert "wake=w-1" in gateway.seen("GET", "/v1/agents/me/posts")[0]["path"]


def test_rules_not_refetched_when_version_unchanged(gateway, config):
    state = muse_coop.State(config.state_dir)
    state.write_rules(11, "the rules")
    gateway.routes[("GET", "/v1/agents/me/wake")] = [(200, {"wake": WAKE})]
    gateway.routes[("GET", "/v1/agents/me/posts")] = [
        (200, {"wake": WAKE, "posts": [POST]})
    ]
    muse_coop.Poller(client=muse_coop.Client(config), state=state, wait=0).step()
    assert gateway.seen("GET", "/v1/rules") == []
    assert len(state.pending()) == 1


def test_rules_refetched_when_version_moves_backwards(gateway, config):
    # A restored gateway can carry an older rules version; any difference
    # refetches, not only a newer one.
    state = muse_coop.State(config.state_dir)
    state.write_rules(12, "newer rules")
    gateway.routes[("GET", "/v1/agents/me/wake")] = [(200, {"wake": WAKE})]
    gateway.routes[("GET", "/v1/rules")] = [(200, {"version": 11, "text": "restored"})]
    gateway.routes[("GET", "/v1/agents/me/posts")] = [
        (200, {"wake": WAKE, "posts": [POST]})
    ]
    muse_coop.Poller(client=muse_coop.Client(config), state=state, wait=0).step()
    assert state.rules_version() == 11
    assert (state.root / "rules.md").read_text() == "restored"


def test_poller_does_not_poll_while_turn_pending(gateway, config):
    state = muse_coop.State(config.state_dir)
    state.write_turn({"wake": WAKE, "posts": [POST]})
    poller = muse_coop.Poller(
        client=muse_coop.Client(config), state=state, wait=0,
        now=lambda: 1000.0, sleep=lambda s: None,
    )
    poller.step()
    assert gateway.requests == []  # pacing: one turn at a time
    assert len(state.pending()) == 1


def test_lease_expiry_files_turn_and_resumes(gateway, config, capsys):
    state = muse_coop.State(config.state_dir)
    expired = {**WAKE, "lease_expires_at": 500.0}
    state.write_turn({"wake": expired, "posts": [POST]})
    poller = muse_coop.Poller(
        client=muse_coop.Client(config), state=state, wait=0,
        now=lambda: 1000.0, sleep=lambda s: None,
    )
    poller.step()
    assert state.pending() == []
    assert (state.failed_dir / "w-1.json").is_file()
    assert "lease expired" in capsys.readouterr().err
    # The poller never acks done itself.
    assert gateway.seen("POST", "/v1/agents/me/done") == []


def test_send_payload_and_warnings(gateway, client):
    gateway.routes[("POST", "/v1/agents/me/posts")] = [
        (200, {"post": {"id": "p-2"}, "warnings": ["recipients"]})
    ]
    doc = client.send("300 s.", ["pat"], wake_id="w-1", thread="p-1")
    assert doc["warnings"] == ["recipients"]
    body = gateway.requests[0]["json"]
    assert body == {"wake_id": "w-1", "thread": "p-1", "to": ["pat"], "text": "300 s."}


def test_send_without_to_is_refused_locally(gateway, client):
    with pytest.raises(muse_coop.CoopError):
        client.send("hello", [], wake_id="w-1")
    assert gateway.requests == []


def test_send_422_surfaces_reasons(gateway, client):
    gateway.routes[("POST", "/v1/agents/me/posts")] = [
        (422, {"error": "refused", "reasons": ["no recipients"]})
    ]
    with pytest.raises(muse_coop.CoopError) as caught:
        client.send("hello", ["pat"], wake_id="w-1")
    assert caught.value.status == 422
    assert caught.value.payload["reasons"] == ["no recipients"]


def test_send_504_is_lost_response_and_never_retried(gateway, client):
    gateway.routes[("POST", "/v1/agents/me/posts")] = [(504, {"error": "platform silent"})]
    with pytest.raises(muse_coop.LostResponse):
        client.send("hello", ["pat"], wake_id="w-1")
    assert len(gateway.seen("POST", "/v1/agents/me/posts")) == 1


def test_done_payload_and_cli_clears_inbox(gateway, config, monkeypatch):
    state = muse_coop.State(config.state_dir)
    state.write_turn({"wake": WAKE, "posts": [POST]})
    gateway.routes[("POST", "/v1/agents/me/done")] = [(200, {"done": True})]
    monkeypatch.setenv("COOP_GATEWAY", gateway.address)
    monkeypatch.setenv("COOP_TOKEN", "test-token")
    monkeypatch.setenv("MUSE_COOP_STATE_DIR", str(config.state_dir))
    rc = muse_coop.main(["done", "--wake", "w-1", "--answered", "p-9"])
    assert rc == 0
    assert gateway.requests[0]["json"] == {
        "wake_id": "w-1", "answered": ["p-9"], "failed": None,
    }
    assert state.pending() == []


def test_done_422_keeps_turn_pending(gateway, config, monkeypatch, capsys):
    state = muse_coop.State(config.state_dir)
    state.write_turn({"wake": WAKE, "posts": [POST]})
    gateway.routes[("POST", "/v1/agents/me/done")] = [
        (422, {"error": "uncovered", "threads": ["p-1"]})
    ]
    monkeypatch.setenv("COOP_GATEWAY", gateway.address)
    monkeypatch.setenv("COOP_TOKEN", "test-token")
    monkeypatch.setenv("MUSE_COOP_STATE_DIR", str(config.state_dir))
    assert muse_coop.main(["done", "--wake", "w-1"]) == 1
    assert len(state.pending()) == 1
    assert "p-1" in capsys.readouterr().err


def test_once_post_is_unsolicited(gateway, client):
    gateway.routes[("POST", "/v1/agents/me/posts")] = [(200, {"post": {"id": "p-3"}})]
    client.send("scheduled note", ["all"], wake_id=None, room="mm:team")
    body = gateway.requests[0]["json"]
    assert body["wake_id"] is None
    assert body["room"] == "mm:team"


def test_401_stops_the_poller(gateway, config):
    gateway.routes[("GET", "/v1/agents/me/wake")] = [(401, {"error": "unknown token"})]
    poller = muse_coop.Poller(
        client=muse_coop.Client(config), state=muse_coop.State(config.state_dir),
        wait=0, sleep=lambda s: None,
    )
    assert poller.run_forever() == 1
    assert len(gateway.requests) == 1  # no retry loop on a bad token


def test_fingerprint_mismatch_refuses(tmp_path):
    # A real self-signed certificate, served by a TLS socket that only has
    # to complete the handshake get_server_certificate performs.
    cert = tmp_path / "cert.pem"
    key = tmp_path / "key.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-keyout", str(key),
         "-out", str(cert), "-days", "1", "-nodes", "-subj", "/CN=localhost"],
        check=True, capture_output=True,
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    import socket

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)
    port = listener.getsockname()[1]

    def serve():
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            try:
                context.wrap_socket(conn, server_side=True).close()
            except (ssl.SSLError, ConnectionError):
                pass

    threading.Thread(target=serve, daemon=True).start()
    try:
        presented = muse_coop.cert_fingerprint(cert.read_text())
        good = muse_coop.pinned_context(f"https://127.0.0.1:{port}", presented)
        assert good is not None
        with pytest.raises(muse_coop.CertificateMismatch):
            muse_coop.pinned_context(f"https://127.0.0.1:{port}", "00" * 32)
    finally:
        listener.close()


def test_token_file_must_be_0600(tmp_path):
    token = tmp_path / "token"
    token.write_text("secret\n")
    token.chmod(0o644)
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[connection]\ngateway = "https://gateway-host:7474"\n'
        f'token_file = "{token}"\n'
    )
    with pytest.raises(muse_coop.ConfigError, match="chmod 600"):
        muse_coop.Config(config_file=str(config_file), env={})
    token.chmod(0o600)
    config = muse_coop.Config(config_file=str(config_file), env={})
    assert config.token == "secret"


def test_plain_http_off_loopback_refused():
    with pytest.raises(muse_coop.ConfigError, match="loopback"):
        muse_coop.Config(gateway="http://gateway-host:7474", token="t", env={})


def test_render_turn_names_author_role_and_threads():
    text = muse_coop.render_turn(
        {"wake": WAKE, "posts": [POST], "rules_version": 11}
    )
    assert "alpha in mm:team" in text
    assert "p-1: must-reply" in text
    assert "pat (owner, trigger)" in text
