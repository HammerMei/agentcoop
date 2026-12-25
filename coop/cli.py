"""The operator's commands (design §3.1): the daemon's life, what it hosts, and the
holds on one bot in one room. They talk to the daemon over the control socket.
The agent's commands are a different program, :mod:`coop.agent`, and share
nothing with this one on purpose: the agent side stays small.

    coop start [--config PATH] [--foreground]
    coop stop
    coop restart [--config PATH]  stop, then start on the file; a file the loader refuses stops nothing
    coop status
    coop list
    coop pause  AGENT ROOM        ROOM is the handle `list` shows: <server>:<room name>, <server>:dm:<bot>:<person>, <server>:gdm:<digest>
    coop resume AGENT ROOM
    coop reset  AGENT ROOM
    coop reload                   the daemon re-reads the configuration and applies it in place
    coop config add agent NAME --server S --username U --bot-token-file F [--owner O ...]
    coop config tls               a self-signed certificate for the gateway, with its fingerprint
"""

from __future__ import annotations

import argparse
import asyncio
import json
import secrets
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

from . import paths
from .config import ConfigError, read_yaml
from .connectors.base import is_login_refused
from .control import send_command
from .fingerprint import fingerprint_of_file


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    return args.run(args)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="coop", description="the AgentCoop gateway daemon, for the operator")
    sub = p.add_subparsers(dest="command", required=True)

    start = sub.add_parser("start", help="start the daemon")
    start.add_argument("--config", type=Path, default=paths.CONFIG_FILE)
    start.add_argument("--foreground", action="store_true", help="run in this terminal, log to stderr")
    start.set_defaults(run=cmd_start)
    sub.add_parser("stop", help="stop the daemon").set_defaults(run=cmd_stop)
    restart = sub.add_parser("restart", help="stop the daemon, then start it on the configuration")
    restart.add_argument("--config", type=Path, default=paths.CONFIG_FILE)
    restart.set_defaults(run=cmd_restart)
    sub.add_parser("status", help="what the daemon hosts and who is online").set_defaults(run=cmd_status)
    sub.add_parser("list", help="the hosted rooms and their bots").set_defaults(run=cmd_list)
    for name, doc in (("pause", "no wake for the bot in the room until resume"),
                      ("resume", "lift the pause"),
                      ("reset", "the bot's next wake in the room starts a fresh session")):
        c = sub.add_parser(name, help=doc)
        c.add_argument("agent")
        c.add_argument("room", help="the room's handle as `list` shows it: <server>:<room name>, "
                                    "<server>:dm:<bot>:<person> or <server>:gdm:<digest>")
        c.set_defaults(run=cmd_hold, hold=name)
    sub.add_parser("reload", help="re-read the configuration and apply it in place").set_defaults(run=cmd_reload)

    debug = sub.add_parser("debug", help="read what happened")
    dsub = debug.add_subparsers(dest="what", required=True)
    conv = dsub.add_parser("conversation", help="one room's window as a timeline: posts, classifier decisions, agent turns")
    conv.add_argument("room", metavar="handle", help="the room handle, as `coop list` shows it")
    conv.add_argument("start", metavar="from", help="local time: 2026-12-11T19:27 or 19:27 (today); seconds optional")
    conv.add_argument("end", metavar="to", help="same form; a turn seen inside the window is followed to its end")
    conv.add_argument("--by", choices=("post", "turn", "time"), default=None,
                      help="the blocks: post (default: each post with the turns it was delivered in), "
                           "turn (each turn with the posts it made), time (one line per event, in order)")
    conv.add_argument("--json", action="store_true", help="one JSON object per line, in time order (not with --by post|turn)")
    conv.add_argument("--log", type=Path, default=paths.LOG_FILE, help="the daemon's log (default: the runtime directory's coop.log)")
    conv.set_defaults(run=cmd_debug_conversation)
    cls = dsub.add_parser("classify", help="ask Jev again about one post, as the room holds it: the state it sees and "
                                           "every bot's probability, the addressed bots included")
    cls.add_argument("room", metavar="handle", help="the room handle, as `coop list` shows it")
    cls.add_argument("post", metavar="post-id", help="the post's id, as `coop debug conversation` shows it")
    cls.add_argument("--model", metavar="ID", help="ask this model instead of the configured one (jev-1.14.0, jev-1.16.0)")
    cls.add_argument("--no-addressed", dest="ask_addressed", action="store_false",
                     help="leave the addressed bots out, as a live decision does")
    cls.add_argument("--dry-run", action="store_true", help="print the state only; nothing is sent")
    cls.set_defaults(run=cmd_debug_classify)

    config = sub.add_parser("config", help="edit the configuration file")
    config.add_argument("--config", type=Path, default=paths.CONFIG_FILE)
    csub = config.add_subparsers(dest="what", required=True)
    add = csub.add_parser("add", help="add an entry")
    asub = add.add_subparsers(dest="kind", required=True)
    agent = asub.add_parser("agent", help="a remote agent and its bot on one server")
    agent.add_argument("name")
    agent.add_argument("--server", required=True)
    agent.add_argument("--username", required=True, help="the bot's username on the server")
    secret = agent.add_mutually_exclusive_group(required=True)
    secret.add_argument("--bot-token-file", type=Path,
                        help="the bot's platform token (a bot access token or a personal access token)")
    secret.add_argument("--bot-password-file", type=Path,
                        help="the bot account's password instead, for a server that gives out no tokens")
    agent.add_argument("--owner", action="append", default=[], help="an owner of this bot (default: the server's)")
    agent.set_defaults(run=cmd_config_add_agent)
    tls = csub.add_parser("tls", help="a self-signed certificate and key for the gateway")
    tls.add_argument("--host", default="localhost", help="the name on the certificate")
    tls.set_defaults(run=cmd_config_tls)
    return p


# ── the daemon ──────────────────────────────────────────────────────────────


def cmd_start(args) -> int:
    from . import daemon

    if args.foreground:
        return daemon.run_foreground(args.config)
    return daemon.start_daemon(args.config)


def cmd_stop(args) -> int:
    from . import daemon

    return daemon.stop_daemon()


def cmd_restart(args) -> int:
    from . import daemon
    from .config import load

    # the file is checked before the stop, not by the start half: a file the loader
    # refuses would otherwise take a running daemon down and then not bring it back
    try:
        load(args.config)
    except (ConfigError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    code = daemon.stop_daemon()
    if code != 0:
        return code
    return daemon.start_daemon(args.config)


def bio_age(version: int, pushed_at: float | None) -> str:
    """``never``; ``age unknown`` for a bio from before the gateway kept the push time;
    else the days since the push, floored, so the age printed and the warning agree."""
    if pushed_at is None:
        return "never" if version == 0 else "age unknown"
    return f"{int(max(time.time() - pushed_at, 0.0) // 86400)}d"


def doorbell_note(checked_at: float | None) -> str:
    """What `status` adds for an agent something asks about with a pending check: when
    it last asked, in whole seconds, minutes or hours. Not the agent's own sign of life."""
    if checked_at is None:
        return ""
    age = max(time.time() - checked_at, 0.0)
    said = f"{int(age)}s" if age < 120 else f"{int(age // 60)}m" if age < 7200 else f"{int(age // 3600)}h"
    return f", pending check {said} ago"


def _print_gateway(data: dict) -> None:
    """Where the daemon listens for agents, as an agent host would write it (the scheme
    says whether it serves TLS), and the served certificate's fingerprint to pin."""
    if data["listening"] is None:
        print("gateway: not listening")
        return
    print(f"gateway: {_address(data['listening'], data['fingerprint'] is not None)}")
    if data["fingerprint"] is not None:
        print(f"fingerprint: {data['fingerprint']}")


def _print_servers(data: dict) -> None:
    """Each server's bots, and under it every bot that is not up: a refused login is an
    ``[ERROR]`` (it waits for the operator), a reconnect a ``[WARNING]`` (it heals)."""
    for server, bots in data["servers"].items():
        print(f"server {server}: bots {', '.join(bots) or 'none'}")
        for agent, state in data.get("health", {}).get(server, {}).items():
            level = "[ERROR]" if is_login_refused(state["says"]) else "[WARNING]"
            print(f"{level} {server}: bot {agent!r} ({state['bot']}): {state['says']}",
                  file=sys.stderr if level == "[ERROR]" else sys.stdout)


def cmd_status(args) -> int:
    data = _ask({"cmd": "status"})
    if data is None:
        return 1
    _print_gateway(data)
    _print_servers(data)
    limit = data["bio_max_age_days"]
    for name, state in data["agents"].items():
        print(f"agent {name}: {'online' if state['online'] else 'offline'}"
              f"{', in a turn' if state['lease'] else ''}{doorbell_note(state.get('last_pending_check'))}, bio v{state['bio_version']} ({bio_age(state['bio_version'], state['bio_pushed_at'])})")
        if state["bio_pushed_at"] is None and state["bio_version"] == 0:
            print(f"[WARNING] agent {name}: no bio pushed; the classifier sees it as `no profile` (design §3.3)")
        elif state["bio_pushed_at"] is None:
            print(f"[WARNING] agent {name}: bio push time unknown (pushed before the gateway kept it); "
                  "stale until the agent pushes again")
        elif time.time() - state["bio_pushed_at"] > limit * 86400:
            print(f"[WARNING] agent {name}: bio older than gateway.bio_max_age_days ({limit}); `coop agent run` pushes it again within about an hour of polling, so past that its bio command is failing (its stderr says); an agent on its own schedule has not pushed")
    for handle, room in data["rooms"].items():
        for bot, state in room["bots"].items():
            flags = [f for f, on in (("paused", state["paused"]), ("wake", state["wake"] is not None)) if on]
            # the bot's thread subscriptions, shown only when it has any (absent from an older daemon's answer)
            flags += [f"{mode}={state[mode]}" for mode in ("subscribed", "unsubscribed") if state.get(mode)]
            who = f"{state['agent']} ({bot})" if state.get("agent") else bot
            print(f"room {handle}: {who} cursor={state['cursor']} unfinished={state['unfinished']}"
                  f"{' ' + ' '.join(flags) if flags else ''}")
    for note in data["notes"]:
        print(note, file=sys.stderr if note.startswith("[ERROR]") else sys.stdout)
    return 0


def cmd_list(args) -> int:
    data = _ask({"cmd": "list"})
    if data is None:
        return 1
    if not data:
        print("no hosted rooms")
    for handle, room in data.items():
        name = "" if handle.endswith(":" + room["name"]) else f" ({room['name']})"  # a group message: its digest, then the platform's name
        print(f"{handle}: hosted {', '.join(room['hosted'])}; bots {', '.join(room['bots'])}; "
              f"people {room['people']}{' (dm)' if room['dm'] else ''}{name}")
    return 0


def cmd_hold(args) -> int:
    data = _ask({"cmd": args.hold, "agent": args.agent, "room": args.room})
    if data is None:
        return 1
    print(f"{args.hold}: {args.agent} in {args.room}")
    return 0


def cmd_reload(args) -> int:
    data = _ask({"cmd": "reload"}, timeout=120)
    if data is None:
        return 1
    for note in data["notes"]:
        print(note)
    print("configuration applied.")
    return 0


def cmd_debug_conversation(args) -> int:
    """The window from the log, the texts from the daemon; without the daemon the
    output is the log's alone, said once on stderr."""
    from .debug import parse_when, read_window

    if args.json and args.by in ("post", "turn"):
        print(f"[ERROR] --json is one line per event in time order; it does not go with --by {args.by}", file=sys.stderr)
        return 2
    today = datetime.now().date()
    try:
        start, end = parse_when(args.start, today), parse_when(args.end, today)
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    if end < start:
        print(f"[ERROR] the window ends before it starts ({args.end} < {args.start})", file=sys.stderr)
        return 2
    try:
        window = read_window(args.log, args.room, start, end)
    except OSError as exc:
        print(f"[ERROR] cannot read the log: {exc}", file=sys.stderr)
        return 1
    for warning in window.warnings:
        print(warning, file=sys.stderr)
    texts: dict[str, str | None] = {}
    errors: dict[str, str] = {}
    ids = window.post_ids if args.json or args.by == "time" else window.named_posts
    if ids:
        texts, errors, why = _post_texts(args.room, ids)
        if why is not None:
            print(f"[WARNING] no post text ({why}); the output is the log's alone", file=sys.stderr)
    out = _rendered(args, start, end, window, texts, errors)
    if out:
        print(out)
    return 0


def cmd_debug_classify(args) -> int:
    data = _ask({"cmd": "classify", "room": args.room, "post": args.post, "model": args.model,
                 "ask_addressed": args.ask_addressed, "dry_run": args.dry_run}, 120)
    if data is None:
        return 1
    addressed = set(data["addressed"])
    print(f"# the state the classifier sees for post {data['post']} by {data['author']} in thread {data['thread']}")
    print("# (the thread as it stood before the post; the bots' bios and the people as the room holds them now)")
    print(data["state"])
    if args.dry_run:
        return 0
    if "error" in data:
        print(f"[ERROR] {data['error']}", file=sys.stderr)
        return 1
    served = f" (served {data['served']})" if data.get("served") and data["served"] != data["model"] else ""
    print(f"\nmodel {data['model']}{served}  threshold {data['threshold']}")
    for bot, p in sorted(data["probabilities"].items(), key=lambda kv: -kv[1]):
        verdict = "addressed: replies anyway" if bot in addressed else ("add" if bot in data["would_add"] else "-")
        print(f"  {bot:<16} {p:.2f}  {verdict}")
    if not data["probabilities"]:
        print("  (nobody to ask)")
        return 0
    if data.get("take_turns") is not None:
        print(f"take turns rather than answer at once: p={data['take_turns']:.2f}  (recorded, not acted on)")
    if data.get("count") is not None:
        print(f"bots the post asks to answer it: {data['count']} (p={data['count_p']:.2f})  (recorded, not acted on)")
    if data.get("open_question_grading") is not None:
        print(f"an open question from an author who does not know whom to ask: p={data['open_question_grading']:.2f}  "
              "(recorded, not acted on)")
    return 0


def _rendered(args, start: datetime, end: datetime, window, texts: dict[str, str | None], errors: dict[str, str]) -> str:
    from .debug import grouped, json_lines, timeline

    if args.json:
        return json_lines(window, texts, errors)
    if args.by == "time":
        return timeline(args.room, start, end, window, texts, errors)
    return grouped(args.room, start, end, window, texts, errors, args.by or "post")


def _post_texts(room: str, ids: list[str]) -> tuple[dict[str, str | None], dict[str, str], str | None]:
    """The daemon's ``posts`` answer, or why there is none: unreachable, or refused
    (an older daemon, a handle it does not host)."""
    try:
        response = asyncio.run(send_command(paths.SOCKET_FILE, {"cmd": "posts", "room": room, "ids": ids}, 60))
    except (OSError, asyncio.TimeoutError, ValueError) as exc:
        return {}, {}, f"cannot reach the daemon at {paths.SOCKET_FILE}: {str(exc) or type(exc).__name__}"
    if not response.get("ok"):
        return {}, {}, f"the daemon refused: {response.get('error', '')}"
    return response["data"]["texts"], response["data"]["errors"], None


def _ask(request: dict, timeout: float = 60) -> dict | None:
    """One command to the daemon; on failure an ``[ERROR]`` line and ``None``."""
    try:
        response = asyncio.run(send_command(paths.SOCKET_FILE, request, timeout))
    except (OSError, asyncio.TimeoutError, ValueError) as exc:
        print(f"[ERROR] cannot reach the daemon at {paths.SOCKET_FILE}: {exc}", file=sys.stderr)
        return None
    if not response.get("ok"):
        print(f"[ERROR] {response.get('error', 'the daemon refused')}", file=sys.stderr)
        return None
    return response.get("data")


# ── the configuration ───────────────────────────────────────────────────────


def cmd_config_add_agent(args) -> int:
    """Adds the agent with a fresh bearer token and its bot on the server, then prints
    what the agent's host needs once: the token, the address, the fingerprint. The
    daemon picks it up on ``coop reload``."""
    raw = _read_yaml(args.config)
    if raw is None:
        return 1
    servers = raw.setdefault("servers", {}) or {}
    if args.server not in servers:
        print(f"[ERROR] servers.{args.server} is not in {args.config}", file=sys.stderr)
        return 1
    agents = raw.setdefault("agents", {}) or {}
    if args.name in agents:
        print(f"[ERROR] agents.{args.name} already exists", file=sys.stderr)
        return 1
    base = args.config.parent
    token_file = base / "agents" / args.name / "token"
    agents[args.name] = {"type": "remote", "token_file": str(token_file.relative_to(base))}
    bot: dict = {"username": args.username}
    if args.bot_token_file is not None:
        bot["token_file"] = str(_relative(args.bot_token_file, base))
    else:
        bot["password_file"] = str(_relative(args.bot_password_file, base))
    if args.owner:
        bot["owners"] = list(args.owner)
    server = servers[args.server] or {}
    bots = server.get("bots") or {}
    if args.name in bots:
        print(f"[ERROR] servers.{args.server}.bots.{args.name} already exists", file=sys.stderr)
        return 1
    bots[args.name] = bot
    server["bots"] = bots
    servers[args.server] = server
    raw["agents"], raw["servers"] = agents, servers
    try:
        config = _validate(raw, base)  # the loader never reads the token file, so this runs before it exists
    except ConfigError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(secrets.token_urlsafe(32) + "\n")
    token_file.chmod(0o600)
    _write_yaml(args.config, raw)
    print(f"agent {args.name} added to {args.config}; run `coop reload` to host it.")
    print("Give the agent's host, once:")
    print(f"  COOP_GATEWAY={_address(config.gateway.address, config.gateway.tls is not None)}")
    if config.gateway.plain_off_loopback:
        print("  (plain http off loopback: the token travels in clear unless a proxy in front terminates TLS)")
    print(f"  COOP_TOKEN={token_file.read_text().strip()}")
    if config.gateway.tls is not None:
        print(f"  COOP_FINGERPRINT={fingerprint_of_file(config.gateway.tls[0])}")
    return 0


def cmd_config_tls(args) -> int:
    raw = _read_yaml(args.config)
    if raw is None:
        return 1
    base = args.config.parent
    cert, key = base / "gateway" / "cert.pem", base / "gateway" / "key.pem"
    gateway = raw.setdefault("gateway", {}) or {}
    gateway["tls"] = {"cert": str(cert.relative_to(base)), "key": str(key.relative_to(base))}
    raw["gateway"] = gateway
    try:
        _validate(raw, base)  # before the files exist: a bad configuration leaves the live pair alone
    except ConfigError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    cert.parent.mkdir(parents=True, exist_ok=True)
    command = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
               "-subj", f"/CN={args.host}", "-keyout", str(key), "-out", str(cert)]
    try:
        subprocess.run(command, check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = exc.stderr.decode(errors="replace").strip() if isinstance(exc, subprocess.CalledProcessError) else exc
        print(f"[ERROR] openssl failed: {detail}", file=sys.stderr)
        return 1
    key.chmod(0o600)
    _write_yaml(args.config, raw)
    print(f"certificate {cert}, key {key}; restart the daemon to serve it.")
    print(f"  COOP_FINGERPRINT={fingerprint_of_file(cert)}")
    return 0


def _read_yaml(path: Path) -> dict | None:
    try:
        raw = read_yaml(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, yaml.YAMLError) as exc:
        print(f"[ERROR] {path}: {exc}", file=sys.stderr)
        return None
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        print(f"[ERROR] {path}: the document is not a mapping", file=sys.stderr)
        return None
    return raw


def _write_yaml(path: Path, raw: dict) -> None:
    """Rewritten whole: comments in the file do not survive an edit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(yaml.safe_dump(raw, sort_keys=False, allow_unicode=True), encoding="utf-8")
    tmp.replace(path)


def _validate(raw: dict, base: Path):
    from .config import parse

    return parse(json.loads(json.dumps(raw)), base)


def _relative(path: Path, base: Path) -> Path:
    try:
        return path.resolve().relative_to(base.resolve())
    except ValueError:
        return path


def _address(listen: str, tls: bool) -> str:
    host, _, port = listen.rpartition(":")
    if host in ("0.0.0.0", "::", ""):
        host = "<this host>"
    elif ":" in host and not host.startswith("["):  # the kernel's bound address is never bracketed
        host = f"[{host}]"
    return f"{'https' if tls else 'http'}://{host}:{port}"


if __name__ == "__main__":
    sys.exit(main())
