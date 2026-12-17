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


def test_send_without_to_is_a_local_refusal_not_a_gateway_422(config):
    # The refusal is this CLI's and must say so: a fabricated gateway
    # 422 would send the worker debugging room rules for a local error.
    with pytest.raises(muse_coop.LocalRefusal, match="refused locally"):
        muse_coop.Client(config).send("hello", [], wake_id="w-1")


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

    def done(self, wake_id, answered=None, failed=None, misrouted=None):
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
