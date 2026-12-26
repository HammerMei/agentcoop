# SPDX-License-Identifier: Apache-2.0
"""The agent-facing commands (design §3.3), thin clients of the doorbell API:

```
coop read  (--wake W | --room R [--after ID | --last N])
coop send  (--wake W | --unsolicited) [--room R | --thread T] [--to a,b | --open-question WHY] [--control mute=a,b] [--subscription MODE] [--attach PATH]... [TEXT]
coop done  --wake W [--answered T1,T2] [--failed REASON] [--misrouted WHY] [--subscription T1=MODE,T2=MODE]
coop bio   --file bio.md
coop rooms
coop attachment ID [--out PATH]
coop agent run  --kind claude|opencode|codex [--program P] [--workdir D] [--state D] [--wait S]
coop agent once --kind claude|opencode|codex --room R [--history N] [--timeout S] [--program P] [--workdir D] [--state D] TEXT
coop agent bio  --kind claude|opencode|codex [--timeout S] [--program P] [--workdir D] [--state D]
coop doorbell run [--after S] [--timeout S] [--wait S] -- COMMAND [ARG]...
```

They are the ``coop`` binary's agent family (coop/entry.py); ``python -m coop <command>`` is the same.
The gateway address and the token come from ``--gateway`` / ``--token``, the
environment (``COOP_GATEWAY``, ``COOP_TOKEN``; ``COOP_TRANSFER_TIMEOUT`` matches the gateway's
``transfer_timeout_seconds`` when it is raised above 120) or the connection file,
``~/.coop/agent.toml`` or the one ``--config`` names. A failure prints one ``[ERROR]`` line
on stderr and exits 1; a usage error exits 2. A ``send`` a room that does not enforce
let through against a rule prints a ``[WARNING]`` line per rule and exits 0. A ``done``
that leaves a must-reply thread without a reply, where the room enforces, is refused:
the ``[ERROR]`` names the thread and the two commands that cover it, and the turn stays
open for one of them.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import ipaddress
import mimetypes
import os
import secrets
import shutil
import signal
import sys
import tomllib
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn
from urllib.parse import urlsplit

import httpx

from ..errors import (
    CertificateMismatch,
    DoorbellError,
    InvalidReply,
    LostResponse,
    NoLiveLease,
    RefusedDone,
    RefusedSend,
)
from ..room.attachments import AttachmentRefused
from ..room.hint import one_line, render_hint
from ..room.model import ALL, SUBSCRIPTIONS, Attachment, Post, Reply, Upload, Wake
from ..room.platform import RefusedAttachment, RefusedPost
from .adapters import ADAPTERS
from .client import HttpDoorbell

if TYPE_CHECKING:
    from .run import RoomModels

PROG = "coop"


AGENT_TOML = Path.home() / ".coop" / "agent.toml"
CONNECTION_KEYS = ("gateway", "token", "fingerprint", "transfer_timeout")
# every command's --help ends with this: the connection options are the top parser's, which
# no --help reaches (coop/entry.py answers `coop --help` itself)
CONNECTION_HELP = ("the connection goes before the command: coop [--config FILE] [--gateway URL --token T] "
                   "[--fingerprint F] [--transfer-timeout S] <command> ...; else the COOP_* variables, else "
                   "~/.coop/agent.toml")


def defaults(config: Path | None = None) -> dict[str, str]:
    """The connection: the ``COOP_*`` variables, and for what they leave out the
    ``[connection]`` table (``gateway``, ``token``, ``fingerprint``, ``transfer_timeout``)
    of the connection file, ``~/.coop/agent.toml`` or the one ``--config`` names in
    its place, so a service unit carries no token on its command line (design §3.4);
    two agents on one host each name their own file. The file is not read when the
    variables cover all four: the child of ``coop agent run`` gets them so and never
    opens the file the utility was not given."""
    path = AGENT_TOML if config is None else config
    found = {key: value for key in CONNECTION_KEYS if (value := os.environ.get(f"COOP_{key.upper()}")) is not None}
    if len(found) == len(CONNECTION_KEYS):
        return found
    try:
        section = tomllib.loads(path.read_text()).get("connection", {})
    except OSError as exc:
        if config is not None:  # a file the operator named must be there
            print(f"[ERROR] {path}: {exc}", file=sys.stderr)
            raise SystemExit(1) from None
        section = {}  # no file: nothing to read
    except tomllib.TOMLDecodeError as exc:  # a malformed one is an error, said as the CLI says errors
        print(f"[ERROR] {path}: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    if not isinstance(section, dict):
        print(f"[ERROR] {path}: [connection] must be a table", file=sys.stderr)
        raise SystemExit(1)
    for key in CONNECTION_KEYS:
        if key not in found and isinstance(section.get(key), (str, int, float)):
            found[key] = str(section[key])
    return found


def room_models(config: Path | None = None) -> RoomModels:
    """``[rooms."<pattern>"] model = "<id>"`` tables of the connection file, in file order:
    which model the CLI runs in which room (``coop agent run`` and ``once``). Patterns
    are the gateway's room patterns, matched against the room handle, first match wins,
    so one rule per naming convention (``"mm:dev-*"``) serves rooms made after the agent
    started. A file without the table, or no file, means the CLI's own default everywhere."""
    from ..room_pattern import InvalidRoomPattern, RoomPattern

    path = AGENT_TOML if config is None else config
    # errors are handled here, not left to ``defaults``: that does not open the file when
    # the four COOP_* variables cover the connection (Codex r1 on #291)
    try:
        table = tomllib.loads(path.read_text()).get("rooms", {})
    except OSError as exc:
        if config is not None:  # a file the operator named must be there
            print(f"[ERROR] {path}: {exc}", file=sys.stderr)
            raise SystemExit(1) from None
        return ()  # no default file: no rules
    except tomllib.TOMLDecodeError as exc:
        print(f"[ERROR] {path}: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    if not isinstance(table, dict):
        print(f"[ERROR] {path}: [rooms] must be a table of tables", file=sys.stderr)
        raise SystemExit(1)
    rules = []
    for pattern, entry in table.items():
        model = entry.get("model") if isinstance(entry, dict) else None
        if not isinstance(model, str) or not model:
            print(f"[ERROR] {path}: [rooms.\"{pattern}\"] needs model = \"<id>\"", file=sys.stderr)
            raise SystemExit(1)
        try:
            rules.append((RoomPattern(pattern), model))
        except InvalidRoomPattern as exc:
            print(f"[ERROR] {path}: [rooms.\"{pattern}\"]: {exc}", file=sys.stderr)
            raise SystemExit(1) from None
    return tuple(rules)


def config_flag(argv: list[str] | None) -> Path | None:
    """``--config`` is read before the parser is built: its file supplies the defaults.
    Only the words before the command are looked at (``coop --config F read …``), so a
    command's own option is never taken for it by abbreviation."""
    argv = sys.argv[1:] if argv is None else argv
    i = 0
    while i < len(argv) and argv[i].startswith("-") and argv[i] not in ("-h", "--help"):
        i += 1 if "=" in argv[i] else 2  # ``--opt value`` takes two words, ``--opt=value`` one
    pre = argparse.ArgumentParser(prog=PROG, add_help=False)
    pre.add_argument("--config", type=Path)
    return pre.parse_known_args(argv[:i])[0].config


def usage_error(message: str) -> NoReturn:
    """A usage error (exit 2) said without reading the connection file again."""
    argparse.ArgumentParser(prog=PROG).error(message)


def parser(config: Path | None = None) -> argparse.ArgumentParser:
    given = defaults(config)
    top = argparse.ArgumentParser(prog=PROG, description="the agent's side of the room")
    top.add_argument("--config", type=Path, default=config, metavar="FILE",
                     help="the connection file, [connection] with gateway, token, fingerprint, transfer_timeout "
                          "(default ~/.coop/agent.toml); the COOP_* variables and the options below win over it")
    top.add_argument("--gateway", default=given.get("gateway"), help="gateway address (COOP_GATEWAY, or the connection file)")
    top.add_argument("--token", default=given.get("token"), help="bearer token (COOP_TOKEN, or the connection file)")
    top.add_argument("--transfer-timeout", type=float, default=float(given.get("transfer_timeout", "120")),
                     metavar="S", help="how long a file transfer may take, the gateway's transfer_timeout_seconds "
                     "(COOP_TRANSFER_TIMEOUT, default 120)")
    top.add_argument("--fingerprint", default=given.get("fingerprint"),
                     help="the gateway certificate's SHA-256 fingerprint to pin (COOP_FINGERPRINT, or the connection file)")
    sub = top.add_subparsers(dest="command", required=True)

    read = sub.add_parser("read", epilog=CONNECTION_HELP, help="the hint and the posts of a wake, or a room's posts after the cursor")
    where = read.add_mutually_exclusive_group(required=True)
    where.add_argument("--wake", metavar="W")
    where.add_argument("--room", metavar="R")
    start = read.add_mutually_exclusive_group()
    start.add_argument("--after", metavar="ID", help="with --room: start after this post instead of the cursor")
    start.add_argument("--last", type=positive_count, metavar="N", help="with --room: the newest N posts, whatever the cursor")

    send = sub.add_parser("send", epilog=CONNECTION_HELP, help="one reply, as the bot")
    mode = send.add_mutually_exclusive_group(required=True)
    mode.add_argument("--wake", metavar="W", help="the wake this reply answers")
    mode.add_argument("--unsolicited", action="store_true", help="a send outside any wake")
    place = send.add_mutually_exclusive_group()
    place.add_argument("--room", metavar="R", help="a new top-level post in room R")
    place.add_argument("--thread", metavar="T", help="a reply in thread T")
    whom = send.add_mutually_exclusive_group()
    whom.add_argument("--to", metavar="a,b", help="who the reply is for")
    whom.add_argument("--open-question", metavar="WHY", dest="open_question",
                      help="instead of --to, for a question you do not know whom to ask: why you name nobody "
                           "(recorded for the operator, not posted)")
    send.add_argument("--attach", action="append", default=[], type=Path, metavar="PATH",
                      help="post this file, the text as its caption; repeat for several")
    send.add_argument("--control", action="append", default=[], metavar="mute=a,b",
                      help="a control word (mute, unmute); repeatable")
    send.add_argument("--subscription", choices=SUBSCRIPTIONS, metavar="MODE",
                      help="your thread subscription in the thread this send lands in: subscribed (every post "
                           "there wakes you), unsubscribed (only an @mention and the catch-up do), or default")
    send.add_argument("text", nargs="?", help="the reply text; `-` reads it from stdin")

    done = sub.add_parser("done", epilog=CONNECTION_HELP, help="end the turn")
    done.add_argument("--wake", metavar="W", required=True)
    done.add_argument("--answered", metavar="T1,T2", help="threads answered without a send")
    done.add_argument("--failed", metavar="REASON")
    done.add_argument("--misrouted", metavar="WHY",
                      help="the wake needed nothing from you: say why, for the operator tuning the classifier")
    done.add_argument("--subscription", metavar="T1=MODE,T2=MODE",
                      help="your thread subscription per thread, set as the turn closes: subscribed, unsubscribed or default")

    bio = sub.add_parser("bio", epilog=CONNECTION_HELP, help="push the bot's wake preference (the command keeps the name `bio`)")
    bio.add_argument("--file", required=True, type=Path)
    sub.add_parser("rooms", epilog=CONNECTION_HELP, help="the rooms you are in, one handle per line")

    attachment = sub.add_parser("attachment", epilog=CONNECTION_HELP, help="download one attachment by the handle read printed")
    attachment.add_argument("id")
    attachment.add_argument("--out", type=Path, help="where to write it (default: its name, here)")
    agent = sub.add_parser("agent", epilog=CONNECTION_HELP, help="the utility for CLI agents")
    asub = agent.add_subparsers(dest="what", required=True)
    run_ = asub.add_parser("run", epilog=CONNECTION_HELP, help="one command per wake, done --failed when the agent sent none (design §3.4)")
    run_.add_argument("--kind", required=True, choices=sorted(ADAPTERS), help="which CLI drives the turns")
    run_.add_argument("--program", help="the CLI's program (default: its name on PATH)")
    run_.add_argument("--workdir", type=Path, default=Path.cwd(), help="the command's working directory (default: here)")
    run_.add_argument("--state", type=Path, help="where the sessions and the rules are kept "
                      "(default: ~/.coop/agents/<id>, the id derived from the connection, so two agents on one host do not share)")
    run_.add_argument("--wait", type=positive_seconds, default=30.0, metavar="S", help="the long-poll wait (default 30)")
    once = asub.add_parser("once", epilog=CONNECTION_HELP, help="one command for a scheduled task in a room, outside any wake (design §3.4)")
    once.add_argument("--kind", required=True, choices=sorted(ADAPTERS), help="which CLI runs the task")
    once.add_argument("--room", required=True, metavar="R", help="the room the task is about: its handle, as list shows it")
    once.add_argument("--history", type=count_from_zero, default=10, metavar="N",
                      help="the room's newest N posts go in the prompt as context (default 10; 0 for none)")
    once.add_argument("--timeout", type=positive_seconds, default=600.0, metavar="S",
                      help="the command is ended after S seconds (default 600)")
    once.add_argument("--program", help="the CLI's program (default: its name on PATH)")
    once.add_argument("--workdir", type=Path, default=Path.cwd(), help="the command's working directory (default: here)")
    once.add_argument("--state", type=Path, help="where the rules are kept (default: run's directory for this kind and connection)")
    once.add_argument("text", help="the task")
    bio_ = asub.add_parser("bio", epilog=CONNECTION_HELP, help="one command that writes the wake preference and pushes it, by hand or from a scheduler; what `coop agent run` runs at every start and when the gateway reports the text missing or stale (design §3.4)")
    bio_.add_argument("--kind", required=True, choices=sorted(ADAPTERS), help="which CLI writes the wake preference")
    bio_.add_argument("--timeout", type=positive_seconds, default=600.0, metavar="S",
                      help="the command is ended after S seconds (default 600)")
    bio_.add_argument("--program", help="the CLI's program (default: its name on PATH)")
    bio_.add_argument("--workdir", type=Path, default=Path.cwd(), help="the command's working directory (default: here)")
    bio_.add_argument("--state", type=Path, help="where the rules are kept (default: run's directory for this kind and connection)")
    bell = sub.add_parser("doorbell", epilog=CONNECTION_HELP, help="the doorbell alone: one command when a wake waits unclaimed")
    bsub = bell.add_subparsers(dest="what", required=True)
    ring = bsub.add_parser("run", epilog=CONNECTION_HELP,
                           help="watch for a wake nobody has claimed and run COMMAND; the wake is left for the agent to poll")
    ring.add_argument("--after", type=seconds_from_zero, default=0.0, metavar="S",
                      help="run the command for a wake that has waited S seconds unclaimed (default 0: at once)")
    ring.add_argument("--timeout", type=positive_seconds, default=300.0, metavar="S",
                      help="the command is ended after S seconds (default 300)")
    ring.add_argument("--wait", type=positive_seconds, default=30.0, metavar="S", help="the long-poll wait (default 30)")
    ring.add_argument("ring", nargs=argparse.REMAINDER, metavar="-- COMMAND ...",
                      help="the command and its arguments; it is told nothing about the wake")
    return top


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(run(argv))


async def run(argv: list[str] | None = None) -> int:
    config = config_flag(argv)
    args = parser(config).parse_args(argv)
    if not args.gateway or not args.token:
        usage_error("--gateway and --token (or COOP_GATEWAY and COOP_TOKEN) are required")
    try:
        async with HttpDoorbell(args.gateway, args.token, fingerprint=args.fingerprint or None,
                                transfer_timeout=args.transfer_timeout) as doorbell:
            return await COMMANDS[args.command](doorbell, args)
    except (DoorbellError, NoLiveLease, InvalidReply, RefusedSend, RefusedDone, RefusedPost, RefusedAttachment, AttachmentRefused,
            LostResponse, CertificateMismatch, httpx.HTTPError, OSError, ValueError) as exc:  # ValueError: a malformed address
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


# ── commands ────────────────────────────────────────────────────────────────


async def cmd_read(doorbell: HttpDoorbell, args) -> int:
    trigger = None
    if args.wake is not None and (args.after is not None or args.last is not None):
        usage_error("read --after and --last go with --room")
    if args.wake is not None:
        wake, posts = await doorbell.read(args.wake)
        trigger = wake.trigger.post_id if wake.trigger is not None else None
        print(reminder(wake))
        print(render_hint(wake.hint))
        for line in cover_lines(wake.wake_id, wake.hint.must_reply):
            print(line)
        print()
    else:
        posts = await doorbell.read_room(args.room, args.after, args.last)
    for post in posts:
        print(post_line(post, trigger))
        for found in post.attachments:
            print(attachment_line(found))
    return 0


def _open_question(why: str | None, text: str | None) -> str | None:
    """``--open-question``'s reason, checked: it says something, and it comes with the question."""
    if why is None:
        return None
    if not why.strip():
        usage_error("send --open-question: say why you name nobody")
    if text is None:
        usage_error("send --open-question: the question is the text")
    return why.strip()


async def cmd_send(doorbell: HttpDoorbell, args) -> int:
    text = sys.stdin.read() if args.text == "-" else args.text
    text = text.strip() if text else None
    control = parse_controls(args.control) if args.control else None
    if text is None and control is None and not args.attach:
        usage_error("send: text, --control or --attach")
    for path in args.attach:
        if not path.is_file():
            usage_error(f"send --attach: no file {path}")
    why = _open_question(args.open_question, text)
    if text is not None and not args.to and why is None:
        usage_error("send: text needs --to (or --open-question WHY, for a question you do not know whom to ask)")
    if args.to and any("<" in n or ">" in n or " " in n for n in names(args.to)):
        usage_error("send --to: fill in the placeholder with a username")  # a copied `<username of who you answer>`
    if args.unsolicited and args.room is None and args.thread is None:
        usage_error("send --unsolicited: --room or --thread")
    # --room is a new top-level post there (its own thread); --thread a reply; a wake's
    # send with neither goes to the wake's starting thread, which the gateway fills in
    reply = Reply(thread=args.thread, to=names(args.to) if args.to else None, text=text, control=control,
                  wake_id=None if args.unsolicited else args.wake, files=tuple(upload_of(p) for p in args.attach),
                  open_question=why, subscription=args.subscription)
    sent = await doorbell.send(reply, room=args.room)
    for broken in sent.warnings:
        # the room does not enforce: posted, counted, and said (design §3.5)
        print(f"[WARNING] the send broke a rule this room does not enforce: {broken}", file=sys.stderr)
    if sent.post is not None:
        print(post_line(sent.post))
    return 0


def parse_subscriptions(csv: str | None) -> dict[str, str]:
    """``T1=unsubscribed,T2=subscribed`` as thread → mode; a usage error for anything else."""
    found: dict[str, str] = {}
    for item in names(csv or ""):
        thread, eq, mode = item.partition("=")
        if not eq or not thread.strip() or mode.strip() not in SUBSCRIPTIONS:
            usage_error(f"done --subscription: {item!r} is not THREAD=MODE, MODE one of {', '.join(SUBSCRIPTIONS)}")
        found[thread.strip()] = mode.strip()
    return found


async def cmd_done(doorbell: HttpDoorbell, args) -> int:
    subscriptions = parse_subscriptions(args.subscription)
    try:
        ok = await doorbell.done(args.wake, tuple(names(args.answered)) if args.answered else (), args.failed,
                                 args.misrouted, subscriptions)
    except RefusedDone as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        named = names(args.answered) if args.answered else []
        for line in cover_lines(args.wake, exc.threads, named, answered_first=True):
            print(line, file=sys.stderr)
        return 1
    if not ok:
        print(f"[WARNING] wake {args.wake} holds no live lease: nothing moved", file=sys.stderr)
    return 0


async def cmd_bio(doorbell: HttpDoorbell, args) -> int:
    version = await doorbell.bio(args.file.read_text())
    print(f"bio v{version}")
    return 0


async def cmd_rooms(doorbell: HttpDoorbell, args) -> int:
    rooms, _, _ = await doorbell.me()
    for handle in rooms:
        print(handle)
    return 0


async def cmd_attachment(doorbell: HttpDoorbell, args) -> int:
    # streamed into a file under a temporary name, renamed when complete: a transfer that
    # broke leaves nothing at the name the agent will read (design §3.3)
    out = args.out if args.out is not None else Path(args.id)
    # a fresh file under a random name, created exclusively (never a name already there,
    # never through a symlink), with the permissions a new file gets here
    part = out.with_name(f".{out.name}.{secrets.token_hex(4)}.part")
    try:
        with part.open("xb") as sink:
            name = await doorbell.download(args.id, sink.write)
        if args.out is None:
            out = Path(Path(name).name or args.id)
        part.replace(out)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    print(out)
    return 0


def upload_of(path: Path) -> Upload:
    """A file from disk as a send posts it: read in chunks while the gateway takes them."""
    content_type, _ = mimetypes.guess_type(path.name)

    async def chunks() -> AsyncIterator[bytes]:
        with path.open("rb") as source:
            while chunk := source.read(64 * 1024):
                yield chunk

    return Upload(path.name, content_type or "application/octet-stream", path.stat().st_size, chunks())


def positive_seconds(text: str) -> float:
    """A long-poll wait: positive and finite, or the utility would poll in a tight loop."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds") from None
    if not (value > 0) or value == float("inf"):
        raise argparse.ArgumentTypeError("the wait must be a positive number of seconds")
    return value


def seconds_from_zero(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds") from None
    if not (value >= 0) or value == float("inf"):
        raise argparse.ArgumentTypeError("a number of seconds, 0 or more")
    return value


def positive_count(value: str) -> int:
    count = count_from_zero(value)
    if count < 1:
        raise argparse.ArgumentTypeError("a count is 1 or more")
    return count


def count_from_zero(value: str) -> int:
    try:
        count = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a count") from None
    if count < 0:
        raise argparse.ArgumentTypeError("a count is 0 or more")
    return count


def child_env(args) -> dict[str, str]:
    """The child command's connection, whole: all four ``COOP_*`` variables (a pin the
    utility has none of is the empty string), so the bare ``coop read`` it runs never
    opens a connection file — the default one is another agent's when the utility ran
    with ``--config``."""
    return {"COOP_GATEWAY": args.gateway, "COOP_TOKEN": args.token, "COOP_FINGERPRINT": args.fingerprint or "",
            "COOP_TRANSFER_TIMEOUT": str(args.transfer_timeout), "PATH": os.environ.get("PATH", "")}


def default_state(kind: str, gateway: str, token: str) -> Path:
    """``~/.coop/agents/<id>``, the id from the CLI kind and the connection: two agents
    on one host, or one agent switched to another CLI, never share a session file."""
    digest = hashlib.sha256(f"{kind}\n{gateway}\n{token}".encode()).hexdigest()[:12]
    return Path.home() / ".coop" / "agents" / f"{kind}-{digest}"


def plain_http_off_loopback(address: str) -> bool:
    """A plain ``http://`` gateway address other than loopback: the token travels in
    clear on the wire. The gateway warns about its own listener; this is the address
    the agent was given, which a proxy or tunnel in front can make a different one.
    Said once, by ``coop agent run`` at start, where the operator is — never by
    ``read``/``send``/``done``, whose output is the agent's context."""
    parts = urlsplit(address)
    host = (parts.hostname or "").lower()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        loopback = host == "localhost"
    else:
        mapped = ip.ipv4_mapped if ip.version == 6 else None  # ::ffff:127.0.0.1: False on 3.12.0-3.12.3
        loopback = ip.is_loopback or (mapped is not None and mapped.is_loopback)
    return parts.scheme == "http" and not loopback


async def cmd_agent(doorbell: HttpDoorbell, args) -> int:
    """``coop agent run``: the utility's loop until SIGTERM/SIGINT. ``coop agent once``:
    one command for a scheduled task, then exit. ``coop agent bio``: one command that
    writes and pushes the bio, then exit."""
    from .adapters import DEFAULT_PROGRAM
    from .run import Bio, Once, Runner

    adapter = ADAPTERS[args.kind](args.program or DEFAULT_PROGRAM[args.kind])
    env = child_env(args)
    # the child runs a bare ``coop``: this interpreter's own, when its scripts directory has
    # one, ahead of any other installation's on PATH
    scripts = Path(sys.executable).resolve().parent
    if (scripts / "coop").exists():
        env["PATH"] = f"{scripts}{os.pathsep}{env['PATH']}"
    elif shutil.which("coop") is None:
        print("[WARNING] no `coop` on PATH: the agent's `coop read` will not run", file=sys.stderr)
    state = args.state or default_state(args.kind, args.gateway, args.token)
    # absolute: the command runs in ``--workdir``, and the rules path is passed to it
    state, workdir = state.expanduser().resolve(), args.workdir.expanduser().resolve()
    models = room_models(args.config)
    loop = asyncio.get_running_loop()
    if args.what == "once":
        once = Once(doorbell, adapter, state, workdir, env, models=models)
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, once.stop)
        return await once.run(args.room, args.text, history=args.history, timeout=args.timeout)
    if args.what == "bio":
        bio = Bio(doorbell, adapter, state, workdir, env)
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, bio.stop)
        return await bio.run(timeout=args.timeout)
    runner = Runner(doorbell, adapter, state, workdir, env, models=models)
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, runner.stop)
    rules = f", {len(models)} room model rule{'s' if len(models) != 1 else ''}" if models else ""
    print(f"coop agent run: {adapter.kind} ({adapter.program}) in {runner.workdir}, state in {runner.state_dir}{rules}",
          file=sys.stderr)
    if plain_http_off_loopback(args.gateway):
        print(f"[WARNING] {args.gateway} is plain http off loopback: the token travels in clear on the wire. "
              "A trusted network may accept that; the internet does not. Give the gateway TLS "
              "(`coop config tls`) or reach it through a tunnel to loopback.", file=sys.stderr)
    return await runner.serve(args.wait)


async def cmd_doorbell(doorbell: HttpDoorbell, args) -> int:
    """``coop doorbell run``: watch for an unclaimed wake until SIGTERM/SIGINT."""
    from .bell import Bell

    command = args.ring[1:] if args.ring[:1] == ["--"] else args.ring
    if not command:
        usage_error("doorbell run: the command to run goes after `--`")
    if shutil.which(command[0]) is None:
        usage_error(f"doorbell run: no program {command[0]!r}")
    bell = Bell(doorbell, command, after=args.after, timeout=args.timeout)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, bell.stop)
    when = "at once" if not args.after else f"after {args.after:.0f} s unclaimed"
    print(f"coop doorbell run: {when}, {' '.join(command)}", file=sys.stderr)
    if plain_http_off_loopback(args.gateway):
        print(f"[WARNING] {args.gateway} is plain http off loopback: the token travels in clear on the wire. "
              "A trusted network may accept that; the internet does not. Give the gateway TLS "
              "(`coop config tls`) or reach it through a tunnel to loopback.", file=sys.stderr)
    return await bell.serve(args.wait)


COMMANDS = {"read": cmd_read, "send": cmd_send, "done": cmd_done, "bio": cmd_bio, "rooms": cmd_rooms, "attachment": cmd_attachment,
            "agent": cmd_agent, "doorbell": cmd_doorbell}


# ── rendering ───────────────────────────────────────────────────────────────


def reminder(wake: Wake) -> str:
    return (f"you are {wake.bot} in {wake.room}, rules v{wake.rules_version}, "
            f"reply with `send --wake {wake.wake_id}` or `done`")


RECIPIENT = "<username of who you answer>"  # the agent fills it in: whom to answer depends on the context


def cover_lines(wake_id: str, threads: tuple[str, ...], named: list[str] | None = None,
                answered_first: bool = False) -> list[str]:
    """For each thread the send that answers it, with ``--to`` left for the agent (a
    placeholder a copied line cannot run with: the shell reads the brackets as a
    redirect, and a quoted one is a usage error in ``cmd_send``), and the one done that
    closes the turn, as they are typed. ``named``: threads an ``--answered`` already carries, kept on the done
    line. ``answered_first``: after a refused done, when the reply may already be in the
    thread. Empty when the wake asks for no reply."""
    named = named or []
    sends = [f"  to answer {t}:  coop send --wake {wake_id} --thread {t} --to {RECIPIENT} \"...\"" for t in threads]
    if not sends:
        return []
    close = f"coop done --wake {wake_id} --answered {','.join([*named, *(t for t in threads if t not in named)])}"
    if answered_first:
        lines = [f"  if the thread is already answered (by someone else, or by you earlier), close the turn:  {close}",
                 *sends]
    else:
        lines = [*sends, f"  then, --answered naming each thread you did not send in:  {close}"]
    return [*lines, "  `send --room` posts at the room's root: a new thread, which answers none of these."]


def post_line(post: Post, trigger: str | None = None) -> str:
    """``[thread] #id YYYY-MM-DD HH:MM author (role): text``, the time in this host's
    local zone (left out for a post that carries none); the post that caused the wake
    is marked."""
    labels = [label for label in (post.author_role, "trigger" if post.id == trigger else "") if label]
    role = f" ({', '.join(labels)})" if labels else ""
    when = f" {datetime.fromtimestamp(post.time):%Y-%m-%d %H:%M}" if post.time else ""
    return f"[{post.thread}] #{post.id}{when} {post.author}{role}: {one_line(post.text)}"


def attachment_line(found: Attachment) -> str:
    """One line per attachment; the name and type pass through ``one_line`` like post
    text, so a file name cannot forge a header line either (design §3.3)."""
    return (f"  attachment {found.id}: {one_line(found.name)} {one_line(found.content_type)} "
            f"{human_size(found.size)} -> coop attachment {found.id}")


def human_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def names(csv: str) -> list[str]:
    return [n.strip() for n in csv.split(",") if n.strip()]


def parse_controls(items: list[str]) -> dict:
    control: dict = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key or not value:
            usage_error(f"--control takes key=names, not {item!r}")
        control[key] = ALL if value == ALL else names(value)
    return control


if __name__ == "__main__":
    sys.exit(main())
