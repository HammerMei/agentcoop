"""The operator's channel: the control socket's commands end to end through the CLI,
and the configuration edits the CLI makes."""

from __future__ import annotations

import asyncio
import shutil
import tempfile
import time
from pathlib import Path

import pytest
import yaml

from coop import cli, paths
from coop.config import load
from coop.control import ControlServer, send_command
from coop.room.classifier_jev import JevClassifier
from coop.room.gateway import AgentState

from .helpers import JevStub
from .test_service import CONFIG, connector, service, settle


@pytest.fixture
async def daemon(tmp_path, monkeypatch):
    """A service behind a control socket, with the CLI pointed at it."""
    fc = connector()
    svc = service(tmp_path, fc)
    (tmp_path / "config.yaml").write_text(CONFIG)
    await svc.start(listen=False)
    stopped = asyncio.Event()
    socket = short_socket()  # a pytest tmp_path is longer than AF_UNIX allows on macOS
    control = ControlServer(svc, socket, tmp_path / "config.yaml", stopped.set)
    await control.start()
    monkeypatch.setattr(paths, "SOCKET_FILE", socket)
    yield svc, fc, control, stopped, tmp_path
    await control.stop()
    await svc.stop()
    shutil.rmtree(socket.parent, ignore_errors=True)


def short_socket() -> Path:
    return Path(tempfile.mkdtemp(prefix="coop-")) / "coop.sock"


async def test_status_list_and_holds_round_trip_through_the_socket(daemon):
    svc, fc, control, _, _ = daemon
    status = await send_command(control.socket_path, {"cmd": "status"})
    assert status["ok"] and status["data"]["servers"] == {"fake": ["a", "b"]}
    listed = await send_command(control.socket_path, {"cmd": "list"})
    assert listed["data"] == {"fake:team": {"hosted": ["a", "b"], "bots": ["a_bot", "b_bot", "x_bot"], "people": 2, "room_id": "c1", "dm": False,
                                           "name": "team"}}
    assert (await send_command(control.socket_path, {"cmd": "pause", "agent": "a", "room": "fake:team"}))["ok"]
    assert svc.rooms["fake:team"].core.persisted["a_bot"].paused
    refused = await send_command(control.socket_path, {"cmd": "pause", "agent": "a", "room": "fake:zzz"})
    assert not refused["ok"] and "no hosted room" in refused["error"]
    assert "unknown command" in (await send_command(control.socket_path, {"cmd": "dance"}))["error"]


async def test_posts_answers_each_ids_text_through_a_hosted_bot_none_for_a_post_gone_and_a_reason_for_a_failure(daemon):
    svc, fc, control, _, _ = daemon
    post = await fc.human("c1", "H", "hello bots")
    fc.unreachable.add("m-down")
    answer = await send_command(control.socket_path, {"cmd": "posts", "room": "fake:team", "ids": [post.id, "m-gone", "m-down"]})
    assert answer["ok"] and answer["data"] == {"texts": {post.id: "hello bots", "m-gone": None},
                                                "errors": {"m-down": "fake: post m-down: the connection dropped"}}
    refused = await send_command(control.socket_path, {"cmd": "posts", "room": "fake:zzz", "ids": [post.id]})
    assert not refused["ok"] and "no hosted room" in refused["error"]


async def test_posts_answers_within_its_budget_with_the_ids_not_reached_marked_and_takes_a_windows_worth_of_ids_on_one_line(daemon):
    svc, fc, control, _, _ = daemon
    post = await fc.human("c1", "H", "quick")
    fc.slow.add("m-slow")  # Rocket.Chat's limiter: the eleventh call in a minute waits for the minute
    svc.posts_budget_seconds = 0.05
    answer = await asyncio.wait_for(send_command(control.socket_path, {"cmd": "posts", "room": "fake:team", "ids": [post.id, "m-slow", "m-after"]}), 2)
    assert answer["data"] == {"texts": {post.id: "quick"},
                              "errors": {i: "not fetched in time (the platform's rate limit?); ask for a narrower window" for i in ("m-slow", "m-after")}}
    svc.posts_budget_seconds = 50
    ids = [f"{post.id}{n:026d}" for n in range(3000)]  # a week of a busy room: past the 64 KiB a server reads by default
    answer = await send_command(control.socket_path, {"cmd": "posts", "room": "fake:team", "ids": ids})
    assert answer["ok"] and len(answer["data"]["texts"]) == 3000


async def test_reload_reads_the_file_and_a_bad_file_changes_nothing(daemon):
    svc, fc, control, _, base = daemon
    (base / "config.yaml").write_text(CONFIG.replace("agents: [a, b, x]", "agents: [a, x]"))
    reply = await send_command(control.socket_path, {"cmd": "reload"})
    assert reply["ok"] and svc.rooms["fake:team"].core.hosted == ["a_bot"]
    (base / "config.yaml").write_text("servers: {fake: {type: slack}}")
    reply = await send_command(control.socket_path, {"cmd": "reload"})
    assert not reply["ok"] and "not applied" in reply["error"] and svc.rooms["fake:team"].core.hosted == ["a_bot"]


async def test_stop_fires_the_callback_and_a_live_socket_refuses_a_second_server(daemon):
    svc, fc, control, stopped, base = daemon
    second = ControlServer(svc, control.socket_path, base / "config.yaml", lambda: None)
    with pytest.raises(RuntimeError, match="is live"):
        await second.start()
    assert (await send_command(control.socket_path, {"cmd": "stop"}))["ok"] and stopped.is_set()


async def test_a_stale_socket_file_is_replaced(tmp_path):
    socket = short_socket()
    socket.write_text("")  # not a socket at all: connecting fails, so it is stale
    control = ControlServer(None, socket, tmp_path / "config.yaml", lambda: None)
    await control.start()
    try:
        assert socket.is_socket()
    finally:
        await control.stop()
    assert not socket.exists()
    shutil.rmtree(socket.parent, ignore_errors=True)


def test_the_status_gateway_line_is_the_address_an_agent_host_writes_and_the_pin(monkeypatch, capsys):
    """The scheme says whether the gateway serves TLS; the fingerprint follows when it does,
    so the operator hands an agent host ``COOP_GATEWAY`` and ``COOP_FINGERPRINT`` from
    ``coop status`` rather than from openssl."""
    pin = "12:DB:3D:07:06:53:0B:02:E5:E7:6E:CC:46:88:60:32:39:DE:F1:B8:0E:58:87:DD:17:21:CD:3F:C7:0F:8F:8C"
    for listening, fingerprint, lines in [
        (None, None, ["gateway: not listening"]),
        ("127.0.0.1:7474", None, ["gateway: http://127.0.0.1:7474"]),
        ("::1:7474", None, ["gateway: http://[::1]:7474"]),  # `listen: localhost` binds this first on a dual-stack host
        ("0.0.0.0:7474", pin, ["gateway: https://<this host>:7474", f"fingerprint: {pin}"]),  # as `config add agent` prints it
    ]:
        monkeypatch.setattr(cli, "_ask", lambda _cmd: {"listening": listening, "fingerprint": fingerprint, "servers": {},
                                                       "health": {}, "agents": {}, "rooms": {}, "notes": [], "bio_max_age_days": 7})
        assert cli.main(["status"]) == 0
        assert capsys.readouterr().out.splitlines() == lines


def test_the_status_room_line_counts_a_bots_thread_subscriptions_when_it_has_any(monkeypatch, capsys):
    bot = {"cursor": 7, "unfinished": [], "paused": False, "wake": None, "agent": "alpha"}
    rooms = {"team": {"bots": {"a": {**bot, "subscribed": 2, "unsubscribed": 0}, "b": {**bot, "subscribed": 0, "unsubscribed": 1},
                               "c": dict(bot)}}}  # c: an older daemon's answer, without the counts
    monkeypatch.setattr(cli, "_ask", lambda _cmd: {"listening": None, "fingerprint": None, "servers": {}, "health": {},
                                                   "agents": {}, "rooms": rooms, "notes": [], "bio_max_age_days": 7})
    assert cli.main(["status"]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [
        "room team: alpha (a) cursor=7 unfinished=[] subscribed=2",
        "room team: alpha (b) cursor=7 unfinished=[] unsubscribed=1",
        "room team: alpha (c) cursor=7 unfinished=[]",
    ]


def test_config_commands_refuse_a_file_with_a_key_written_twice(tmp_path, capsys):
    """`coop config …` reads the file the way the daemon does: a key written twice is an
    [ERROR] naming it, not a rewrite that keeps whichever block came last."""
    config = tmp_path / "config.yaml"
    config.write_text("gateway:\n  listen: 0.0.0.0:7474\ngateway:\n  tls: {cert: c.pem, key: k.pem}\n")
    assert cli._read_yaml(config) is None
    err = capsys.readouterr().err
    assert err.startswith(f"[ERROR] {config}: ") and "the key 'gateway' is written twice (lines 1 and 3)" in err


async def test_the_cli_prints_status_list_and_holds(daemon, capsys):
    svc, fc, control, _, _ = daemon
    await fc.human("c1", "H", "@a_bot hi")
    await settle()
    assert await asyncio.to_thread(cli.main, ["status"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("gateway: not listening\n")  # the fixture's service does not listen
    assert "server fake: bots a, b" in out and "agent a: offline, bio v0 (never)" in out and "room fake:team: a (a_bot)" in out
    assert "bot 'a'" not in out  # up: no line
    assert "pending check" not in out  # nothing asks about these agents
    svc.gateway.pending("a")  # a doorbell asks: said beside the agent's own state, which stays offline
    assert await asyncio.to_thread(cli.main, ["status"]) == 0
    assert "agent a: offline, pending check 0s ago, bio v0 (never)" in capsys.readouterr().out
    # a refused login waits for the operator: an [ERROR] on stderr; a reconnect heals: a [WARNING] on stdout
    fc.health_of["a_bot"] = "login refused, not tried again until `coop reload`: POST /login: 401: Unauthorized"
    fc.health_of["b_bot"] = "reconnecting since 2026-12-10 13:14:50: LoginRefused: login refused: {'error': 403}"  # the DDP socket's shape
    assert await asyncio.to_thread(cli.main, ["status"]) == 0
    out, err = capsys.readouterr()
    assert "[ERROR] fake: bot 'a' (a_bot): login refused, not tried again until `coop reload`: POST /login: 401: Unauthorized" in err
    assert "[WARNING] fake: bot 'b' (b_bot): reconnecting since 2026-12-10 13:14:50: LoginRefused" in out and "bot 'b'" not in err
    fc.health_of.clear()
    assert "[WARNING] agent a: no bio pushed; the classifier sees it as `no profile`" in out
    # a bio older than the limit is said; one within it is not
    svc.gateway.agents["a"] = AgentState(bio="x", bio_version=1, bio_pushed_at=time.time() - 7.4 * 86400)
    svc.gateway.agents["b"] = AgentState(bio="y", bio_version=2, bio_pushed_at=time.time() - 1.9 * 86400)
    assert await asyncio.to_thread(cli.main, ["status"]) == 0
    out = capsys.readouterr().out
    assert "agent a: offline, bio v1 (7d)" in out and "agent b: offline, bio v2 (1d)" in out  # floored: 7.4 days
    assert "[WARNING] agent a: bio older than gateway.bio_max_age_days (7)" in out and "[WARNING] agent b" not in out
    # a bio from before the gateway kept the push time (an agents.json of the previous release):
    # the classifier has it, so not "no profile"; stale until pushed again
    svc.gateway.agents["a"] = AgentState(bio="x", bio_version=3, bio_pushed_at=None)
    assert await asyncio.to_thread(cli.main, ["status"]) == 0
    out = capsys.readouterr().out
    assert "agent a: offline, bio v3 (age unknown)" in out and "no profile" not in out
    assert "[WARNING] agent a: bio push time unknown (pushed before the gateway kept it); stale until the agent pushes again" in out
    assert await asyncio.to_thread(cli.main, ["list"]) == 0
    assert "fake:team: hosted a, b; bots a_bot, b_bot, x_bot; people 2" in capsys.readouterr().out
    assert await asyncio.to_thread(cli.main, ["pause", "a", "fake:team"]) == 0
    assert svc.rooms["fake:team"].core.persisted["a_bot"].paused
    assert await asyncio.to_thread(cli.main, ["resume", "a", "fake:team"]) == 0
    assert await asyncio.to_thread(cli.main, ["reset", "zz", "fake:team"]) == 1
    assert capsys.readouterr().err.startswith("[ERROR]")


def test_list_prints_a_group_messages_platform_name_after_its_digest_handle(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_ask", lambda _: {
        "fake:gdm:0123456789abcdef": {"hosted": ["a"], "bots": ["a_bot"], "people": 1, "room_id": "g1", "dm": False, "name": "H, a_bot"},
        "fake:dm:a_bot:H": {"hosted": ["a"], "bots": ["a_bot"], "people": 1, "room_id": "d1", "dm": True, "name": "H"}})
    assert cli.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "fake:gdm:0123456789abcdef: hosted a; bots a_bot; people 1 (H, a_bot)\n" in out and "fake:dm:a_bot:H: hosted a; bots a_bot; people 1 (dm)\n" in out


def test_the_cli_without_a_daemon_is_an_error_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(paths, "SOCKET_FILE", tmp_path / "none.sock")
    assert cli.main(["status"]) == 1
    assert "[ERROR] cannot reach the daemon" in capsys.readouterr().err


def _restart(tmp_path, monkeypatch, stop_code: int = 0) -> tuple[Path, list]:
    """``coop restart`` against recorded stop and start halves: what it called, in order."""
    calls: list = []
    monkeypatch.setattr("coop.daemon.stop_daemon", lambda: calls.append("stop") or stop_code)
    monkeypatch.setattr("coop.daemon.start_daemon", lambda path: calls.append(("start", path)) or 0)
    config = tmp_path / "config.yaml"
    config.write_text("servers:\n  lab:\n    type: mattermost\n    url: https://mm\n    team: t\n    owners: [glin]\n")
    return config, calls


def test_restart_stops_then_starts_on_the_file(tmp_path, monkeypatch):
    config, calls = _restart(tmp_path, monkeypatch)
    assert cli.main(["restart", "--config", str(config)]) == 0
    assert calls == ["stop", ("start", config)]


def test_restart_on_a_file_the_loader_refuses_stops_nothing(tmp_path, monkeypatch, capsys):
    config, calls = _restart(tmp_path, monkeypatch)
    config.write_text("servers: 3\n")
    assert cli.main(["restart", "--config", str(config)]) == 1
    assert calls == [] and "[ERROR]" in capsys.readouterr().err


def test_restart_does_not_start_over_a_daemon_that_did_not_stop(tmp_path, monkeypatch):
    config, calls = _restart(tmp_path, monkeypatch, stop_code=1)
    assert cli.main(["restart", "--config", str(config)]) == 1
    assert calls == ["stop"]


def test_config_add_agent_writes_the_entry_the_token_and_prints_what_the_host_needs(tmp_path, capsys):
    config = tmp_path / "config.yaml"
    config.write_text("servers:\n  lab:\n    type: mattermost\n    url: https://mm\n    team: t\n    owners: [glin]\n")
    (tmp_path / "lab-bot.token").write_text("platform-token\n")
    argv = ["config", "--config", str(config), "add", "agent", "laomei", "--server", "lab", "--username", "laomei_bot",
            "--bot-token-file", str(tmp_path / "lab-bot.token"), "--owner", "glin", "--owner", "pat"]
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    token = (tmp_path / "agents" / "laomei" / "token").read_text().strip()
    assert token and f"COOP_TOKEN={token}" in out and "COOP_GATEWAY=http://127.0.0.1:7474" in out
    assert "COOP_FINGERPRINT" not in out and "plain http" not in out  # loopback: nothing to say
    loaded = load(config, tmp_path)
    assert loaded.agents["laomei"].token_file == tmp_path / "agents/laomei/token"
    assert loaded.servers["lab"].bots["laomei"].owners == {"glin", "pat"}
    assert loaded.servers["lab"].bots["laomei"].token_file == tmp_path / "lab-bot.token"
    assert cli.main(argv) == 1  # twice is refused
    assert "already exists" in capsys.readouterr().err
    assert cli.main(argv[:5] + ["other", "--server", "nope", "--username", "u", "--bot-token-file", "f"]) == 1


def test_config_add_agent_says_when_the_listener_is_plain_http_off_loopback(tmp_path, capsys):
    config = tmp_path / "config.yaml"
    config.write_text("servers:\n  lab:\n    type: mattermost\n    url: https://mm\n    team: t\n    owners: [glin]\n"
                      "gateway:\n  listen: 0.0.0.0:7474\n")
    (tmp_path / "lab-bot.token").write_text("platform-token\n")
    argv = ["config", "--config", str(config), "add", "agent", "laomei", "--server", "lab", "--username", "laomei_bot",
            "--bot-token-file", str(tmp_path / "lab-bot.token"), "--owner", "glin"]
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert "COOP_GATEWAY=http://<this host>:7474" in out and "plain http off loopback" in out


def test_config_add_agent_refuses_what_the_loader_refuses_and_leaves_the_file_alone(tmp_path, capsys):
    config = tmp_path / "config.yaml"
    text = "servers:\n  lab:\n    type: mattermost\n    url: https://mm\n"  # no team
    config.write_text(text)
    argv = ["config", "--config", str(config), "add", "agent", "a", "--server", "lab", "--username", "u",
            "--bot-token-file", "t"]
    assert cli.main(argv) == 1 and "names its team" in capsys.readouterr().err
    assert config.read_text() == text


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl not installed")
def test_config_tls_makes_a_certificate_and_records_it(tmp_path, capsys):
    config = tmp_path / "config.yaml"
    config.write_text("servers: {}\n")
    assert cli.main(["config", "--config", str(config), "tls", "--host", "gw.local"]) == 0
    out = capsys.readouterr().out
    assert "COOP_FINGERPRINT=" in out
    doc = yaml.safe_load(config.read_text())
    assert doc["gateway"]["tls"] == {"cert": "gateway/cert.pem", "key": "gateway/key.pem"}
    assert (tmp_path / "gateway" / "key.pem").stat().st_mode & 0o777 == 0o600
    loaded = load(config, tmp_path)
    assert loaded.gateway.tls == (tmp_path / "gateway/cert.pem", tmp_path / "gateway/key.pem")


def test_config_add_agent_leaves_no_token_behind_when_the_configuration_is_refused(tmp_path, capsys):
    config = tmp_path / "config.yaml"
    config.write_text("servers:\n  lab:\n    type: mattermost\n    url: https://mm\n    team: t\n    bots:\n"
                      "      muse: {username: muse}\n")
    argv = ["config", "--config", str(config), "add", "agent", "muse", "--server", "lab", "--username", "muse",
            "--bot-token-file", "t"]
    assert cli.main(argv) == 1 and "already exists" in capsys.readouterr().err
    assert not (tmp_path / "agents").exists()


def test_config_add_agent_takes_a_password_file_in_place_of_a_token(tmp_path, capsys):
    config = tmp_path / "config.yaml"
    config.write_text("servers:\n  lab:\n    type: mattermost\n    url: https://mm\n    team: t\n    owners: [glin]\n")
    (tmp_path / "lab-bot.password").write_text("hunter2\n")
    head = ["config", "--config", str(config), "add", "agent", "laomei", "--server", "lab", "--username", "laomei_bot"]
    assert cli.main(head + ["--bot-password-file", str(tmp_path / "lab-bot.password")]) == 0
    bot = load(config, tmp_path).servers["lab"].bots["laomei"]
    assert bot.password_file == tmp_path / "lab-bot.password" and bot.token_file is None and bot.hosted
    assert "COOP_TOKEN=" in capsys.readouterr().out
    for argv in (head, head + ["--bot-token-file", "t", "--bot-password-file", "p"]):  # neither, both: usage errors
        with pytest.raises(SystemExit):
            cli.main(argv)


JEV_CONFIG = CONFIG + """
classifier:
  kind: jev
  api_key_file: jev.key
"""


@pytest.fixture
async def jev_daemon(tmp_path, monkeypatch):
    """The daemon with a Jev classifier configured and the Jev calls answered by a stub."""
    fc = connector()
    (tmp_path / "jev.key").write_text("jev-key\n")
    svc = service(tmp_path, fc, JEV_CONFIG)
    stub = JevStub({"a_bot": 0.93, "b_bot": 0.57, "x_bot": 0.12})
    calls = []

    def jev(config, room, model, ask_addressed):
        calls.append((room, model, ask_addressed))
        return JevClassifier("jev-key", room, model=model or config.classifier.model, threshold=config.classifier.threshold,
                             transport=stub.transport, ask_addressed=ask_addressed)

    svc._jev_factory = jev
    (tmp_path / "config.yaml").write_text(JEV_CONFIG)
    await svc.start(listen=False)
    socket = short_socket()
    control = ControlServer(svc, socket, tmp_path / "config.yaml", lambda: None)
    await control.start()
    monkeypatch.setattr(paths, "SOCKET_FILE", socket)
    yield svc, fc, control, stub, calls
    await control.stop()
    await svc.stop()
    shutil.rmtree(socket.parent, ignore_errors=True)


async def test_classify_rebuilds_the_request_for_a_held_post_and_scores_the_addressed_bot_too(jev_daemon):
    svc, fc, control, stub, calls = jev_daemon
    root = await fc.human("c1", "H", "earlier in the thread")
    post = await fc.human("c1", "H", "@a_bot what is the plan?", thread=root.id)
    later = await fc.human("c1", "G", "a later reply the classifier never saw", thread=root.id)
    await settle()
    answer = await send_command(control.socket_path, {"cmd": "classify", "room": "fake:team", "post": post.id})
    assert answer["ok"], answer
    data = answer["data"]
    assert data["post"] == post.id and data["author"] == "H" and data["addressed"] == ["a_bot"]
    assert "@a_bot what is the plan?" in data["state"] and "earlier in the thread" in data["state"]
    assert later.text not in data["state"]  # the thread as it stood before the post, not as it stands now
    assert data["probabilities"] == {"a_bot": 0.93, "b_bot": 0.57, "x_bot": 0.12} and data["served"] == "jev-1.14.0"
    assert data["would_add"] == ["b_bot"]  # a_bot is addressed: it replies anyway, whatever its score
    assert calls == [("fake:team", None, True)] and set(stub.requests[-1]["questions"]) == {"speak_a_bot", "speak_b_bot", "speak_x_bot", "take_turns", "count"}
    again = await send_command(control.socket_path, {"cmd": "classify", "room": "fake:team", "post": post.id,
                                                      "model": "jev-1.16.0", "ask_addressed": False})
    assert again["data"]["model"] == "jev-1.16.0" and "a_bot" not in again["data"]["probabilities"]
    assert calls[-1] == ("fake:team", "jev-1.16.0", False)


async def test_classify_dry_run_sends_nothing_and_a_post_the_room_no_longer_holds_is_refused(jev_daemon):
    svc, fc, control, stub, calls = jev_daemon
    post = await fc.human("c1", "H", "hello bots")
    await settle()
    dry = await send_command(control.socket_path, {"cmd": "classify", "room": "fake:team", "post": post.id, "dry_run": True})
    assert dry["ok"] and "hello bots" in dry["data"]["state"] and "probabilities" not in dry["data"] and calls == []
    gone = await send_command(control.socket_path, {"cmd": "classify", "room": "fake:team", "post": "m-gone"})
    assert not gone["ok"] and "no longer holds post 'm-gone'" in gone["error"]
    refused = await send_command(control.socket_path, {"cmd": "classify", "room": "fake:zzz", "post": post.id})
    assert not refused["ok"] and "no hosted room" in refused["error"]


async def test_classify_gives_up_on_a_silent_jev_at_the_rooms_classifier_timeout(tmp_path, monkeypatch):
    """Codex r1: the CLI gives up at 120 s but the daemon kept the call; now the room's
    ``classifier_timeout_seconds`` bounds it, as a live decision is bounded."""
    import httpx

    class Silent(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            await asyncio.sleep(30)
            return httpx.Response(200, json={})

    fc = connector()
    (tmp_path / "jev.key").write_text("jev-key\n")
    svc = service(tmp_path, fc, JEV_CONFIG.replace("lease_seconds: 60", "lease_seconds: 60, classifier_timeout_seconds: 0.05"))
    svc._jev_factory = lambda config, room, model, ask: JevClassifier("jev-key", room, transport=Silent(), ask_addressed=ask)
    (tmp_path / "config.yaml").write_text(JEV_CONFIG)
    await svc.start(listen=False)
    socket = short_socket()
    control = ControlServer(svc, socket, tmp_path / "config.yaml", lambda: None)
    await control.start()
    try:
        post = await fc.human("c1", "H", "hello bots")
        await settle()
        answer = await asyncio.wait_for(send_command(socket, {"cmd": "classify", "room": "fake:team", "post": post.id}), 5)
        assert answer["ok"] and answer["data"]["error"] == "jev: no answer in 0.05s (the room's classifier_timeout_seconds)"
        assert "probabilities" not in answer["data"] and "hello bots" in answer["data"]["state"]
    finally:
        await control.stop()
        await svc.stop()
        shutil.rmtree(socket.parent, ignore_errors=True)


async def test_classify_on_a_gateway_without_jev_is_refused_after_the_state(daemon):
    svc, fc, control, _, _ = daemon
    post = await fc.human("c1", "H", "hello bots")
    await settle()
    answer = await send_command(control.socket_path, {"cmd": "classify", "room": "fake:team", "post": post.id})
    assert not answer["ok"] and "kind 'cli'" in answer["error"]
    dry = await send_command(control.socket_path, {"cmd": "classify", "room": "fake:team", "post": post.id, "dry_run": True})
    assert dry["ok"] and "hello bots" in dry["data"]["state"]


async def test_the_cli_prints_the_state_then_every_bot_scored_highest_first(jev_daemon, capsys):
    svc, fc, control, stub, calls = jev_daemon
    post = await fc.human("c1", "H", "@a_bot what is the plan?")
    await settle()
    assert await asyncio.to_thread(cli.main, ["debug", "classify", "fake:team", post.id]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"# the state the classifier sees for post {post.id} by H in thread {post.id}"
    assert any(line.startswith("New post:") for line in out)
    assert out[-5:-2] == ["  a_bot            0.93  addressed: replies anyway",
                          "  b_bot            0.57  add",
                          "  x_bot            0.12  -"]
    assert "model jev-latest (served jev-1.14.0)  threshold 0.5" in out
    assert out[-2:] == ["take turns rather than answer at once: p=0.50  (recorded, not acted on)",
                        "bots the post asks to answer it: one (p=0.98)  (recorded, not acted on)"]
