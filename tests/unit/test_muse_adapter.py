"""The Muse adapter's local behaviour: what never reaches the gateway.

Everything that talks to the doorbell API is tested against the real
gateway in tests/coop/test_muse_adapter.py (CONTRIBUTING's adapter rule).
What stays here is the adapter's own side of the contract: configuration
refusals, the inbox lease-expiry filing, and rendering a turn. None of it
needs a server, so none of it fakes one.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ADAPTER = Path(__file__).resolve().parents[2] / "adapters" / "muse" / "muse_coop.py"
spec = importlib.util.spec_from_file_location("muse_coop", ADAPTER)
muse_coop = importlib.util.module_from_spec(spec)
sys.modules["muse_coop"] = muse_coop
spec.loader.exec_module(muse_coop)

WAKE = {
    "wake_id": "w-1",
    "room": "team",
    "bot": "a",
    "source": "addressed",
    "starting_thread": "t1",
    "hint": {"threads": [{"thread": "t1", "group": "must-reply",
                          "posts_left": 3, "words_left": 400}]},
    "trigger": {"post_id": "p-1"},
    "rules_version": 11,
    "lease_expires_at": 9999999999.0,
}
POST = {
    "id": "p-1", "thread": "t1", "time": 1765700612.4, "author": "H",
    "author_role": "owner", "text": "@a what did we decide?", "attachments": [],
}


@pytest.fixture
def config(tmp_path):
    # A loopback address nothing listens on: these tests must not connect.
    return muse_coop.Config(
        gateway="http://127.0.0.1:1", token="test-token",
        state_dir=str(tmp_path / "state"), env={},
    )




def test_the_poller_waits_out_a_pending_turn_without_polling(config):
    state = muse_coop.State(config.state_dir)
    state.write_turn({"wake": WAKE, "posts": [POST]})
    poller = muse_coop.Poller(
        client=muse_coop.Client(config), state=state, wait=0,
        now=lambda: 1000.0, sleep=lambda s: None,
    )
    poller.step()  # would raise on connecting to the dead address
    assert len(state.pending()) == 1


def test_lease_expiry_files_the_turn_and_never_acks_done(config, capsys):
    state = muse_coop.State(config.state_dir)
    state.write_turn({"wake": {**WAKE, "lease_expires_at": 500.0}, "posts": [POST]})
    poller = muse_coop.Poller(
        client=muse_coop.Client(config), state=state, wait=0,
        now=lambda: 1000.0, sleep=lambda s: None,
    )
    poller.step()
    assert state.pending() == []
    filed = json.loads((state.failed_dir / "w-1.json").read_text())
    assert filed["wake"]["wake_id"] == "w-1"
    assert "lease expired" in capsys.readouterr().err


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
    assert "a in team" in text
    assert "t1: must-reply" in text
    assert "H (owner, trigger)" in text


def test_render_turn_shows_a_thread_subscription_and_says_what_a_subscribed_wake_is():
    wake = {**WAKE, "source": "subscribed",
            "hint": {"threads": [{**WAKE["hint"]["threads"][0], "subscription": "subscribed"}]}}
    text = muse_coop.render_turn({"wake": wake, "posts": [POST], "rules_version": 15})
    assert "t1: must-reply (3 posts, 400 words left) [you are subscribed]" in text
    assert "you are subscribed to t1, so every post there wakes you" in text
    plain = muse_coop.render_turn({"wake": WAKE, "posts": [POST], "rules_version": 15})
    assert "[you are" not in plain and "you are subscribed" not in plain


def test_a_subscription_rides_the_send_and_the_done_only_when_given(config, monkeypatch):
    sent = []
    monkeypatch.setattr(muse_coop.Client, "_json",
                        lambda self, method, path, body=None, **more: sent.append(body) or {"post": {"id": "p1"}, "done": True})
    client = muse_coop.Client(config)
    client.send("on it", ["H"], wake_id="w-1", subscription="subscribed")
    client.send("on it", ["H"], wake_id="w-1")
    assert sent[0]["subscription"] == "subscribed" and "subscription" not in sent[1]
    client.done("w-1", subscriptions={"t1": "unsubscribed"})
    client.done("w-1")
    assert sent[2]["subscriptions"] == {"t1": "unsubscribed"} and "subscriptions" not in sent[3]


def test_done_subscription_that_is_not_thread_equals_mode_is_a_usage_error(config, capsys, monkeypatch):
    sent = []
    monkeypatch.setattr(muse_coop.Client, "_json", lambda self, *a, **k: sent.append(a) or {"done": True})
    state = muse_coop.State(config.state_dir)
    state.write_turn({"wake": WAKE, "posts": [POST]})
    for bad in ("t1", "t1=loud", "=subscribed"):
        assert muse_coop.main(["--gateway", config.gateway, "--token", "t", "--state-dir", str(config.state_dir),
                               "done", "--wake", "w-1", "--subscription", bad]) == 2
        assert "THREAD=MODE" in capsys.readouterr().err
    assert sent == [] and [p.stem for p in state.pending()] == ["w-1"]  # nothing sent, the turn still open


def test_done_subscription_takes_spaces_as_the_coop_cli_does():
    assert muse_coop._subscriptions(["t1 = subscribed", "t2=default "]) == {"t1": "subscribed", "t2": "default"}


def test_send_without_to_is_a_local_refusal_not_a_gateway_422(config):
    # The refusal is this CLI's and must say so: a fabricated gateway
    # 422 would send the worker debugging room rules for a local error.
    with pytest.raises(muse_coop.LocalRefusal, match="refused locally"):
        muse_coop.Client(config).send("hello", [], wake_id="w-1")


def test_an_open_question_passes_the_local_check_and_rides_the_body(config, monkeypatch):
    # The reason is what stands in for `to`; judging it is the gateway's.
    sent = {}
    monkeypatch.setattr(muse_coop.Client, "_json",
                        lambda self, method, path, body=None, **more: sent.update(body) or {"post": {"id": "p1"}})
    muse_coop.Client(config).send("who knows the deploy?", [], room="team", open_question="no bio mentions deploys")
    assert sent["open_question"] == "no bio mentions deploys" and sent["to"] == []
    sent.clear()
    muse_coop.Client(config).send("hello", ["H"], wake_id="w-1")
    assert "open_question" not in sent  # an ordinary send does not carry the field


def test_inline_token_config_must_be_0600(tmp_path):
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[connection]\ngateway = "https://gateway-host:7474"\n'
        'token = "secret"\n'
    )
    config_file.chmod(0o644)
    with pytest.raises(muse_coop.ConfigError, match="inline token"):
        muse_coop.Config(config_file=str(config_file), env={})
    config_file.chmod(0o600)
    assert muse_coop.Config(config_file=str(config_file), env={}).token == "secret"


def test_a_non_json_200_is_a_protocol_error_not_an_empty_answer(config, monkeypatch):
    client = muse_coop.Client(config)
    monkeypatch.setattr(
        client, "_request", lambda *a, **k: (200, b"<html>proxy</html>", {}))
    with pytest.raises(muse_coop.ProtocolError, match="not a JSON object"):
        client.poll(wait=0)


class _HandOffClient:
    """Just the poller-facing surface, failing where the test says."""

    def __init__(self, fail_at):
        self.fail_at = fail_at
        self.done_calls = []

    def poll(self, wait):
        return {"wake_id": "w-1", "room": "team", "source": "addressed",
                "rules_version": 11}

    def rules(self):
        return 11, "the rules"

    def read_wake(self, wake_id):
        if self.fail_at == "read":
            raise OSError("connection reset")
        return WAKE, [POST]

    def done(self, wake_id, answered=None, failed=None, misrouted=None, subscriptions=None):
        self.done_calls.append((wake_id, failed))
        return True


def test_a_hand_off_failure_closes_the_turn_as_failed(config, monkeypatch):
    # A failure between poll and inbox write must not burn the lease:
    # the poller closes the turn as failed so it redelivers, then the
    # original error propagates into run_forever's backoff.
    state = muse_coop.State(config.state_dir)
    state.write_rules(11, "the rules")
    client = _HandOffClient(fail_at="read")
    poller = muse_coop.Poller(client, state, wait=0, sleep=lambda s: None)
    with pytest.raises(OSError, match="connection reset"):
        poller.step()
    assert client.done_calls[0][0] == "w-1"
    assert "hand-off failed" in client.done_calls[0][1]
    assert state.pending() == []


def test_an_inbox_write_failure_also_closes_the_turn(config, monkeypatch):
    state = muse_coop.State(config.state_dir)
    state.write_rules(11, "the rules")

    def no_disk(turn):
        raise OSError("no space left on device")

    monkeypatch.setattr(state, "write_turn", no_disk)
    client = _HandOffClient(fail_at=None)
    poller = muse_coop.Poller(client, state, wait=0, sleep=lambda s: None)
    with pytest.raises(OSError, match="no space"):
        poller.step()
    assert client.done_calls and "hand-off failed" in client.done_calls[0][1]


def test_run_forever_backs_off_on_tls_and_os_errors(config):
    import ssl

    state = muse_coop.State(config.state_dir)
    poller = muse_coop.Poller(
        muse_coop.Client(config), state, wait=0, sleep=lambda s: None)
    failures = iter([ssl.SSLError("handshake failed"), OSError("disk"),
                     muse_coop.CoopError(401, "unknown token")])

    def step():
        raise next(failures)

    poller.step = step
    # Transient errors retry; the 401 stops with the fatal exit status
    # the systemd unit refuses to restart on.
    assert poller.run_forever() == muse_coop.EXIT_FATAL == 78


def test_main_reports_an_unreachable_gateway_in_one_line(tmp_path, capsys, monkeypatch):
    for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY",
                 "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
    code = muse_coop.main([
        "--gateway", "http://127.0.0.1:1", "--token", "t",
        "--state-dir", str(tmp_path / "state"), "status",
    ])
    err = capsys.readouterr().err
    assert code == 1
    assert "cannot reach the gateway" in err
    assert "Traceback" not in err and err.count("\n") == 1


def test_a_failure_after_the_inbox_write_does_not_fail_the_turn(config, monkeypatch):
    state = muse_coop.State(config.state_dir)
    state.write_rules(11, "the rules")
    real_write = state.write_turn

    def write_then_fail(turn):
        real_write(turn)
        raise OSError("log sink gone")

    monkeypatch.setattr(state, "write_turn", write_then_fail)
    client = _HandOffClient(fail_at=None)
    poller = muse_coop.Poller(client, state, wait=0, sleep=lambda s: None)
    with pytest.raises(OSError, match="log sink"):
        poller.step()
    assert client.done_calls == []  # handed off: the worker owns the turn
    assert len(state.pending()) == 1


def test_local_os_errors_are_not_reported_as_gateway_unreachable(tmp_path, capsys):
    # A missing --attach file and a missing bio --file are local paths;
    # "cannot reach the gateway" would send the worker debugging the
    # network. The message must carry the path instead.
    base = ["--gateway", "http://127.0.0.1:1", "--token", "t",
            "--state-dir", str(tmp_path / "state")]
    missing = tmp_path / "nope.txt"
    code = muse_coop.main(base + ["send", "--wake", "w-1", "--to", "h",
                                  "--attach", str(missing), "hi"])
    err = capsys.readouterr().err
    assert code == 1
    assert str(missing) in err and "cannot reach" not in err

    code = muse_coop.main(base + ["bio", "--file", str(missing)])
    err = capsys.readouterr().err
    assert code == 1
    assert str(missing) in err and "cannot reach" not in err

    # An attachment name that resolves to a directory (".." via --out).
    code = muse_coop._report_error(IsADirectoryError(21, "Is a directory", ".."))
    err = capsys.readouterr().err
    assert code == 1
    assert ".." in err and "cannot reach" not in err


def test_a_truncated_send_response_is_a_lost_response(config, monkeypatch):
    # http.client.HTTPException is not an OSError: a response cut off
    # mid-read during a send is a lost response (exit 3, read the
    # room), never a traceback and never a blind retry.
    import http.client

    def cut_off(request, timeout=None, context=None):
        raise http.client.IncompleteRead(b'{"post":')

    monkeypatch.setattr(muse_coop.urllib.request, "urlopen", cut_off)
    client = muse_coop.Client(config)
    with pytest.raises(muse_coop.LostResponse, match="read the room"):
        client.send("hello", ["h"], wake_id="w-1")
    # Outside a send it propagates as itself, for the poller/CLI
    # handlers that now name HTTPException explicitly.
    with pytest.raises(http.client.HTTPException):
        client.poll(wait=0)


def test_a_truncated_error_body_on_a_send_is_a_lost_response(config, monkeypatch):
    # A 504 whose body is cut off mid-read: exc.read() raising must not
    # bypass LostResponse (exit 3, read the room before reposting).
    import http.client
    import io
    import urllib.error

    class CutOffBody(io.BytesIO):
        def read(self, *args):
            raise http.client.IncompleteRead(b'{"error":')

    def gateway_504(request, timeout=None, context=None):
        raise urllib.error.HTTPError(
            request.full_url, 504, "Gateway Timeout", {},
            CutOffBody(b'{"error": "platform silent"}'))

    monkeypatch.setattr(muse_coop.urllib.request, "urlopen", gateway_504)
    client = muse_coop.Client(config)
    with pytest.raises(muse_coop.LostResponse, match="read the room"):
        client.send("hello", ["h"], wake_id="w-1")
    # Outside a send it propagates as itself, for the one-line
    # HTTPException handler in main / the poller's backoff.
    with pytest.raises(http.client.HTTPException):
        client.poll(wait=0)


def test_the_launcher_works_symlinked_onto_path(tmp_path):
    # README says symlink muse-coop onto PATH; the launcher must
    # resolve the symlink to find muse_coop.py beside the real script.
    import os
    import subprocess

    link = tmp_path / "muse-coop"
    link.symlink_to(ADAPTER.parent / "muse-coop")
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}
    for argv in ([str(link), "--help"], ["muse-coop", "--help"]):
        result = subprocess.run(argv, env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert "usage: muse-coop" in result.stdout


def test_run_forever_backs_off_on_http_exceptions(config):
    import http.client

    state = muse_coop.State(config.state_dir)
    poller = muse_coop.Poller(
        muse_coop.Client(config), state, wait=0, sleep=lambda s: None)
    failures = iter([http.client.IncompleteRead(b""),
                     http.client.BadStatusLine("garbage"),
                     muse_coop.CoopError(401, "unknown token")])

    def step():
        raise next(failures)

    poller.step = step
    assert poller.run_forever() == muse_coop.EXIT_FATAL == 78


def test_a_hand_off_done_answering_false_is_logged_accurately(config, capsys):
    # {"done": false} means no live lease: this call closed nothing,
    # and the log must not claim it closed the turn as failed.
    state = muse_coop.State(config.state_dir)
    state.write_rules(11, "the rules")
    client = _HandOffClient(fail_at="read")
    client.done = lambda wake_id, answered=None, failed=None: False
    poller = muse_coop.Poller(client, state, wait=0, sleep=lambda s: None)
    with pytest.raises(OSError, match="connection reset"):
        poller.step()
    err = capsys.readouterr().err
    assert "done answered false" in err and "no live lease" in err
    assert "closed the turn as failed" not in err


def test_missing_token_file_and_malformed_toml_are_config_errors(tmp_path, capsys):
    # Both are broken configs: ConfigError, so main exits 2 and the
    # systemd unit's RestartPreventExitStatus stops the restart loop.
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[connection]\ngateway = "https://gateway-host:7474"\n'
        f'token_file = "{tmp_path / "missing-token"}"\n'
    )
    with pytest.raises(muse_coop.ConfigError, match="token file"):
        muse_coop.Config(config_file=str(config_file), env={})
    assert muse_coop.main(["--config", str(config_file), "poller"]) == 2
    assert "Traceback" not in capsys.readouterr().err

    config_file.write_text("[connection\ngateway = ")
    with pytest.raises(muse_coop.ConfigError, match="config file"):
        muse_coop.Config(config_file=str(config_file), env={})
    assert muse_coop.main(["--config", str(config_file), "poller"]) == 2
    assert "Traceback" not in capsys.readouterr().err


# --- certificate pinning through a proxy ---------------------------------
# The pinned-certificate fetch must take the same route as the API calls:
# urllib honors the proxy environment for those, so a gateway reachable
# only through a proxy needs its certificate fetched through a CONNECT
# tunnel too. The route choice is urllib's own (getproxies/proxy_bypass),
# never a reimplementation that could disagree with the API calls. A
# proxy that refuses or drops the tunnel is a transient network failure
# (ConnectionError, poller backs off), never a certificate mismatch.


def _serve_once(reply):
    import socket
    import threading

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    seen = {}

    def run():
        conn, _ = server.accept()
        seen["request"] = conn.recv(4096).decode()
        if reply is not None:
            conn.sendall(reply)
        conn.close()
        server.close()

    threading.Thread(target=run, daemon=True).start()
    return server.getsockname()[1], seen


def _proxy_env(monkeypatch, proxy=None, no_proxy=None):
    for name in ("HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    if proxy is not None:
        monkeypatch.setenv("https_proxy", proxy)
    if no_proxy is not None:
        monkeypatch.setenv("no_proxy", no_proxy)


def test_cert_fetch_through_a_refusing_proxy_is_transient(monkeypatch):
    port, seen = _serve_once(b"HTTP/1.1 403 Forbidden\r\n\r\n")
    _proxy_env(monkeypatch, proxy=f"http://127.0.0.1:{port}")
    with pytest.raises(ConnectionError, match="refused the CONNECT tunnel"):
        muse_coop._fetch_cert_pem("gw.example", 7474, 5)
    assert seen["request"].splitlines()[0] == "CONNECT gw.example:7474 HTTP/1.1"


def test_cert_fetch_through_a_closing_proxy_is_transient(monkeypatch):
    port, _seen = _serve_once(None)
    _proxy_env(monkeypatch, proxy=f"http://127.0.0.1:{port}")
    with pytest.raises(ConnectionError, match="closed the CONNECT tunnel"):
        muse_coop._fetch_cert_pem("gw.example", 7474, 5)


def test_cert_fetch_sends_proxy_authorization(monkeypatch):
    import base64

    port, seen = _serve_once(b"HTTP/1.1 403 Forbidden\r\n\r\n")
    _proxy_env(monkeypatch, proxy=f"http://user:secret@127.0.0.1:{port}")
    with pytest.raises(ConnectionError, match="refused the CONNECT tunnel"):
        muse_coop._fetch_cert_pem("gw.example", 7474, 5)
    expected = base64.b64encode(b"user:secret").decode()
    assert f"Proxy-Authorization: Basic {expected}" in seen["request"]


def test_cert_fetch_ipv6_host_is_bracketed_in_connect(monkeypatch):
    port, seen = _serve_once(b"HTTP/1.1 403 Forbidden\r\n\r\n")
    _proxy_env(monkeypatch, proxy=f"http://127.0.0.1:{port}")
    with pytest.raises(ConnectionError, match="refused the CONNECT tunnel"):
        muse_coop._fetch_cert_pem("::1", 7474, 5)
    assert seen["request"].splitlines()[0] == "CONNECT [::1]:7474 HTTP/1.1"


def test_cert_fetch_oversized_proxy_response_is_transient(monkeypatch):
    port, _seen = _serve_once(b"HTTP/1.1 200 OK\r\nX-Pad: " + b"a" * 70000)
    _proxy_env(monkeypatch, proxy=f"http://127.0.0.1:{port}")
    with pytest.raises(ConnectionError, match="too large"):
        muse_coop._fetch_cert_pem("gw.example", 7474, 5)


def test_cert_fetch_through_a_proxy_returns_the_certificate(monkeypatch, tmp_path):
    import shutil
    import socket
    import ssl
    import subprocess
    import threading

    if shutil.which("openssl") is None:
        pytest.skip("openssl generates the test certificate")
    cert_file = tmp_path / "cert.pem"
    key_file = tmp_path / "key.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
         "-days", "2", "-subj", "/CN=gw.example",
         "-keyout", str(key_file), "-out", str(cert_file)],
        check=True, capture_output=True,
    )
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    errors = []
    sni_names = []

    def run():
        try:
            conn, _ = server.accept()
            conn.recv(4096)
            conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert_file, key_file)
            context.sni_callback = (
                lambda _sock, server_name, _ctx: sni_names.append(server_name)
            )
            with context.wrap_socket(conn, server_side=True):
                pass
        except Exception as exc:  # surfaced below, not swallowed
            errors.append(exc)
        finally:
            server.close()

    threading.Thread(target=run, daemon=True).start()
    _proxy_env(monkeypatch, proxy=f"http://127.0.0.1:{server.getsockname()[1]}")
    pem = muse_coop._fetch_cert_pem("gw.example", 7474, 5)
    assert errors == []
    assert pem.strip() == cert_file.read_text().strip()
    # The fetch is unverified but must still send SNI for the gateway
    # host: a frontend that picks a certificate by SNI would otherwise
    # present its default certificate and the pin would refuse it.
    assert sni_names == ["gw.example"]


def test_cert_fetch_no_proxy_host_goes_direct(monkeypatch):
    calls = []
    monkeypatch.setattr(
        muse_coop.ssl, "get_server_certificate",
        lambda addr, timeout=None: calls.append(addr) or "PEM",
    )
    _proxy_env(monkeypatch, proxy="http://127.0.0.1:3128", no_proxy="gw.example")
    assert muse_coop._fetch_cert_pem("gw.example", 7474, 5) == "PEM"
    assert calls == [("gw.example", 7474)]


def test_cert_fetch_route_choice_is_urllibs(monkeypatch):
    # urllib does not treat "*.example.com" as a NO_PROXY wildcard, so
    # the certificate fetch must not either: same route as the API calls.
    port, seen = _serve_once(b"HTTP/1.1 403 Forbidden\r\n\r\n")
    _proxy_env(
        monkeypatch,
        proxy=f"http://127.0.0.1:{port}",
        no_proxy="*.example.com",
    )
    with pytest.raises(ConnectionError, match="refused the CONNECT tunnel"):
        muse_coop._fetch_cert_pem("sub.example.com", 7474, 5)
    assert seen["request"].splitlines()[0].startswith("CONNECT sub.example.com:7474")


def test_cert_fetch_empty_lowercase_proxy_means_no_proxy(monkeypatch):
    # urllib: an empty https_proxy overrides HTTPS_PROXY and disables
    # proxying; the certificate fetch follows.
    calls = []
    monkeypatch.setattr(
        muse_coop.ssl, "get_server_certificate",
        lambda addr, timeout=None: calls.append(addr) or "PEM",
    )
    _proxy_env(monkeypatch, proxy="")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:3128")
    assert muse_coop._fetch_cert_pem("gw.example", 7474, 5) == "PEM"
    assert calls == [("gw.example", 7474)]


def test_cert_fetch_proxy_url_without_scheme_is_a_config_error(monkeypatch):
    calls = []
    monkeypatch.setattr(
        muse_coop.ssl, "get_server_certificate",
        lambda addr, timeout=None: calls.append(addr) or "PEM",
    )
    _proxy_env(monkeypatch, proxy="127.0.0.1:3128")
    with pytest.raises(muse_coop.ConfigError, match="not a proxy URL"):
        muse_coop._fetch_cert_pem("gw.example", 7474, 5)
    assert calls == []  # never silently falls back to a direct fetch


def test_cert_fetch_proxy_url_without_a_port_is_a_config_error(monkeypatch):
    # No port is not guessed: the conventional 8080 may not be what
    # urllib uses for the API calls, so guessing could take a
    # different route than they do.
    _proxy_env(monkeypatch, proxy="http://127.0.0.1")
    with pytest.raises(muse_coop.ConfigError, match="not a proxy URL"):
        muse_coop._fetch_cert_pem("gw.example", 7474, 5)


def test_cert_fetch_proxy_url_with_a_bad_port_is_a_config_error(monkeypatch):
    # urlsplit raises ValueError for a non-numeric port only when .port
    # is read; that is a broken config, not a traceback.
    _proxy_env(monkeypatch, proxy="http://127.0.0.1:notaport")
    with pytest.raises(muse_coop.ConfigError, match="invalid port"):
        muse_coop._fetch_cert_pem("gw.example", 7474, 5)


def test_main_exits_2_on_a_lazily_found_proxy_config_error(
        tmp_path, capsys, monkeypatch):
    # A broken HTTPS_PROXY surfaces only when the pinned certificate is
    # fetched on the first request, after Config construction. main
    # must still exit 2 (the status the poller's unit refuses to
    # restart on), never traceback into a restart loop.
    _proxy_env(monkeypatch, proxy="http://127.0.0.1")
    code = muse_coop.main([
        "--gateway", "https://gw.example:7474", "--token", "t",
        "--fingerprint", "AA:BB", "--state-dir", str(tmp_path / "state"),
        "status",
    ])
    err = capsys.readouterr().err
    assert code == 2
    assert "HTTPS_PROXY" in err and "Traceback" not in err


# ---------------------------------------------------------------------------
# Boot-scoped claim markers: a VM restart mid-turn must not leave the
# turn claimed by a dead worker until the lease expires.

BOOT_A = "11111111-2222-3333-4444-555555555555"
BOOT_B = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
HOOK = ADAPTER.parent / "templates" / "hook-detect.sh"


def _run_hook(tmp_path, boot_id=BOOT_A, boot_time=1_000_000):
    """One hook poll against a state dir under tmp_path. The boot id
    and boot time come from fixture files, so a restart is simulated
    by polling again with a different boot id. boot_id=None points
    the script at a missing file (the unreadable-boot-id fallback)."""
    import os
    import subprocess

    boot_id_file = tmp_path / "boot_id"
    if boot_id is not None:
        boot_id_file.write_text(boot_id + "\n")
    proc_stat = tmp_path / "proc_stat"
    proc_stat.write_text(f"cpu  1 2 3\nbtime {boot_time}\n")
    env = {
        key: value for key, value in os.environ.items()
        if not key.startswith("MUSE_COOP_")
    }
    env.update({
        "HOME": str(tmp_path),
        "MUSE_COOP_STATE_DIR": str(tmp_path / "state"),
        "MUSE_COOP_BOOT_ID_FILE": str(boot_id_file),
        "MUSE_COOP_PROC_STAT_FILE": str(proc_stat),
    })
    result = subprocess.run(
        ["sh", str(HOOK)], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout


def _pending_turn(tmp_path, wake_id="w-1"):
    pending = tmp_path / "state" / "pending"
    pending.mkdir(parents=True, exist_ok=True)
    (pending / f"{wake_id}.json").write_text("{}")
    claimed = tmp_path / "state" / "claimed"
    claimed.mkdir(parents=True, exist_ok=True)
    return claimed


def test_the_hook_claims_once_per_boot_and_rewakes_after_a_restart(tmp_path):
    claimed = _pending_turn(tmp_path)
    out = _run_hook(tmp_path, boot_id=BOOT_A)
    assert "wake w-1" in out
    marker = (claimed / f"w-1.{BOOT_A}").read_text()
    # The marker carries the claim id handed to the worker, and when
    # it was claimed, for the expiry fallback and cleanup verify.
    claim_id = next(line.split("=", 1)[1] for line in marker.splitlines()
                    if line.startswith("claim_id="))
    assert f"--claim {claim_id}" in out
    assert "claimed_at=" in marker and "hook_pid=" in marker
    # Same boot, fresh claim, worker presumably still running: no
    # second wake.
    assert _run_hook(tmp_path, boot_id=BOOT_A) == ""
    # The VM restarted mid-turn: the worker that held the claim is
    # dead, so the first poll of the new boot re-wakes the turn
    # instead of leaving it claimed until the lease expires.
    assert "wake w-1" in _run_hook(tmp_path, boot_id=BOOT_B)
    assert (claimed / f"w-1.{BOOT_B}").is_file()
    assert _run_hook(tmp_path, boot_id=BOOT_B) == ""


def test_a_pre_upgrade_claim_from_this_boot_still_blocks(tmp_path):
    # Upgrading the hook script mid-turn: the old script's unscoped
    # claim was made during this boot and is still fresh, so its
    # worker may be alive.
    import os
    import time

    claimed = _pending_turn(tmp_path)
    legacy = claimed / "w-1"
    legacy.write_text("")
    now = time.time()
    os.utime(legacy, (now, now))  # this boot, and fresh
    assert _run_hook(tmp_path, boot_id=BOOT_A, boot_time=int(now) - 100) == ""
    assert not (claimed / f"w-1.{BOOT_A}").exists()


def test_a_pre_upgrade_claim_from_before_the_boot_is_stale(tmp_path):
    # The old script claimed the turn, then the VM restarted: the
    # claim predates the boot, its worker is dead, re-wake.
    import os

    claimed = _pending_turn(tmp_path)
    legacy = claimed / "w-1"
    legacy.write_text("")
    os.utime(legacy, (999_900, 999_900))  # before btime 1_000_000
    assert "wake w-1" in _run_hook(tmp_path, boot_id=BOOT_A)
    assert (claimed / f"w-1.{BOOT_A}").is_file()


def test_the_legacy_claim_mtime_falls_back_to_bsd_stat(tmp_path, monkeypatch):
    # On macOS there is no GNU `stat -c %Y`; the hook must fall back
    # to BSD `stat -f %m`, or a stale pre-upgrade claim would block
    # the re-wake forever (an unreadable mtime errs on blocking).
    # Simulate BSD stat with a stub that rejects -c.
    import os
    import stat as stat_module

    claimed = _pending_turn(tmp_path)
    legacy = claimed / "w-1"
    legacy.write_text("")
    os.utime(legacy, (999_900, 999_900))  # before btime 1_000_000
    stub_dir = tmp_path / "bin"
    stub_dir.mkdir()
    stub = stub_dir / "stat"
    stub.write_text(
        "#!/bin/sh\n"
        "if [ \"$1\" = \"-f\" ] && [ \"$2\" = \"%m\" ]; then\n"
        "    exec python3 -c 'import os,sys;"
        " print(int(os.stat(sys.argv[1]).st_mtime))' \"$3\"\n"
        "fi\n"
        "exit 1\n")
    stub.chmod(stub.stat().st_mode | stat_module.S_IXUSR)
    monkeypatch.setenv(
        "PATH", f"{stub_dir}:{os.environ['PATH']}")
    assert "wake w-1" in _run_hook(tmp_path, boot_id=BOOT_A)
    assert (claimed / f"w-1.{BOOT_A}").is_file()


def test_without_a_boot_id_the_hook_keeps_the_unscoped_claim(tmp_path):
    claimed = _pending_turn(tmp_path)
    assert "wake w-1" in _run_hook(tmp_path, boot_id=None)
    assert (claimed / "w-1").is_file()
    assert _run_hook(tmp_path, boot_id=None) == ""


def test_without_a_boot_id_a_scoped_claim_still_blocks(tmp_path):
    # The boot id was readable when the turn was claimed, then stops
    # being readable: the fallback must not create the unscoped
    # marker and wake a second worker for the same turn. Another
    # turn's claim does not block.
    claimed = _pending_turn(tmp_path)
    (claimed / f"w-2.{BOOT_A}").write_text("")
    assert "wake w-1" in _run_hook(tmp_path, boot_id=None)
    (claimed / "w-1").unlink()
    (claimed / f"w-1.{BOOT_A}").write_text("")
    assert _run_hook(tmp_path, boot_id=None) == ""
    assert not (claimed / "w-1").exists()


def test_without_a_boot_id_an_expired_marker_before_a_fresh_one_blocks(tmp_path):
    # No boot id, and the turn carries two scoped markers: an expired
    # one from an old boot that sorts first (BOOT_A starts with "1",
    # BOOT_B with "a") and a fresh one whose worker may still be
    # running. Judging by the first marker alone would reclaim the
    # turn and wake a second worker; any fresh marker must block.
    # Only once every marker is expired is the turn reclaimable.
    import time

    claimed = _pending_turn(tmp_path)
    now = int(time.time())
    (claimed / f"w-1.{BOOT_A}").write_text(
        f"claim_id=old-claim\nclaimed_at={now - 661}\n")
    fresh = claimed / f"w-1.{BOOT_B}"
    fresh.write_text(f"claim_id=fresh-claim\nclaimed_at={now}\n")
    assert _run_hook(tmp_path, boot_id=None) == ""
    assert not (claimed / "w-1").exists()

    fresh.write_text(f"claim_id=fresh-claim\nclaimed_at={now - 661}\n")
    assert "wake w-1" in _run_hook(tmp_path, boot_id=None)


def test_clearing_a_turn_removes_every_boot_claim_and_no_other(config):
    state = muse_coop.State(config.state_dir)
    state.write_turn({"wake": WAKE, "posts": [POST]})
    state.claimed_dir.mkdir(parents=True, exist_ok=True)
    for name in ("w-1", f"w-1.{BOOT_A}", f"w-1.{BOOT_B}",
                 f"w-2.{BOOT_A}", "w-1.not-a-boot-id"):
        (state.claimed_dir / name).write_text("")
    state.clear_turn("w-1")
    assert state.pending() == []
    # This turn's markers from both boots and the legacy form are
    # gone; another turn's claim, and a suffix that is not a boot
    # id, are not this turn's to clear.
    assert sorted(p.name for p in state.claimed_dir.iterdir()) == [
        "w-1.not-a-boot-id", f"w-2.{BOOT_A}"]


def test_expiring_a_turn_removes_its_boot_claims(config):
    state = muse_coop.State(config.state_dir)
    path = state.write_turn({"wake": WAKE, "posts": [POST]})
    state.claimed_dir.mkdir(parents=True, exist_ok=True)
    (state.claimed_dir / f"w-1.{BOOT_A}").write_text("")
    state.expire_turn(path)
    assert list(state.claimed_dir.iterdir()) == []


def _claim_id_of(marker):
    return next(line.split("=", 1)[1]
                for line in marker.read_text().splitlines()
                if line.startswith("claim_id="))


def _age_claim(marker, seconds):
    import time

    lines = [
        f"claimed_at={int(time.time()) - seconds}"
        if line.startswith("claimed_at=") else line
        for line in marker.read_text().splitlines()
    ]
    marker.write_text("\n".join(lines) + "\n")


def test_a_worker_killed_by_timeout_is_rewoken_after_claim_expiry(tmp_path):
    # The worker was claimed, then killed by its 10-minute timeout
    # without running done. While the claim is fresh the hook stays
    # silent; past the 11-minute expiry fallback it reclaims the
    # turn and re-wakes it with a new claim id, flagged as a
    # re-wake so the new worker checks the thread before posting.
    claimed = _pending_turn(tmp_path)
    assert "wake w-1" in _run_hook(tmp_path, boot_id=BOOT_A)
    marker = claimed / f"w-1.{BOOT_A}"
    first_id = _claim_id_of(marker)

    _age_claim(marker, 659)
    assert _run_hook(tmp_path, boot_id=BOOT_A) == ""
    assert _claim_id_of(marker) == first_id

    _age_claim(marker, 661)
    out = _run_hook(tmp_path, boot_id=BOOT_A)
    assert "wake w-1" in out
    assert "re-wake" in out
    second_id = _claim_id_of(marker)
    assert second_id != first_id
    assert f"--claim {second_id}" in out
    # The reclaimed claim is fresh again: no third wake.
    assert _run_hook(tmp_path, boot_id=BOOT_A) == ""


def test_a_late_cleanup_does_not_delete_the_newer_claim(config):
    # The old worker finally runs its cleanup after the hook
    # reclaimed the turn: verified inside the per-wake lock, its
    # claim id is no longer current, so neither the newer claim
    # nor the pending file under it is deleted. The newer worker's
    # own cleanup still clears both.
    import time

    state = muse_coop.State(config.state_dir)
    state.write_turn({"wake": WAKE, "posts": [POST]})
    state.claimed_dir.mkdir(parents=True, exist_ok=True)
    marker = state.claimed_dir / f"w-1.{BOOT_A}"
    marker.write_text(
        f"claim_id=new-claim\nclaimed_at={int(time.time())}\n"
        f"boot_id={BOOT_A}\nhook_pid=1\n")
    assert state.claim_is_current("w-1", "old-claim") is False
    assert state.clear_turn("w-1", claim_id="old-claim") is False
    assert state.pending() != []
    assert marker.is_file()
    assert state.claim_is_current("w-1", "new-claim") is True
    assert state.clear_turn("w-1", claim_id="new-claim") is True
    assert state.pending() == []
    assert list(state.claimed_dir.iterdir()) == []


def test_done_with_a_stale_claim_closes_nothing(config, capsys, monkeypatch):
    # A worker whose claim was reclaimed must not close the newer
    # worker's turn at the gateway either.
    import time

    sent = []
    monkeypatch.setattr(muse_coop.Client, "_json",
                        lambda self, *a, **k: sent.append(a) or {"done": True})
    state = muse_coop.State(config.state_dir)
    state.write_turn({"wake": WAKE, "posts": [POST]})
    state.claimed_dir.mkdir(parents=True, exist_ok=True)
    (state.claimed_dir / f"w-1.{BOOT_A}").write_text(
        f"claim_id=new-claim\nclaimed_at={int(time.time())}\n")
    code = muse_coop.main([
        "--gateway", config.gateway, "--token", "t",
        "--state-dir", str(config.state_dir),
        "done", "--wake", "w-1", "--claim", "old-claim"])
    assert code == 1
    assert sent == []
    assert "stale claim" in capsys.readouterr().err
    assert state.pending() != []


def test_a_stolen_wake_lock_does_not_raise_on_release(config):
    # A holder that runs past the 30-second stale threshold can have
    # its lock stolen; releasing it afterwards must not raise, or a
    # done the gateway already closed would report an error.
    state = muse_coop.State(config.state_dir)
    with state._wake_lock("w-1"):
        (state.claimed_dir / "w-1.lock").rmdir()
