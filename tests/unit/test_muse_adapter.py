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


def test_send_without_to_is_refused_locally(config):
    with pytest.raises(muse_coop.CoopError, match="needs `to`"):
        muse_coop.Client(config).send("hello", [], wake_id="w-1")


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
