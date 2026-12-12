"""The gateway's configuration file (design §4).

Four sections. ``servers`` are the chat servers and, under each, the ``bots``: the
accounts the gateway posts as, keyed by agent name, each with its own ``owners``
(the server's ``owners`` by default). A bot's ``token_file`` holds a bearer token
(Mattermost: a bot access token or a personal access token; Rocket.Chat: a personal
access token); ``password_file`` the account's password instead, for a server that
gives out no tokens (the connector logs in with it). A bot with neither is roster only (another
gateway's, or nobody's, §3.1): the gateway knows it is a bot and never speaks for
it. A server's ``verify_tls: false`` turns certificate checking off for a lab's
self-signed certificate; the daemon says so at start. ``agents`` are the remote agents, each with the bearer token
the doorbell authenticates. ``rooms`` are patterns over the room's handle
(:func:`~coop.connectors.base.handle_for`: ``<server>:<channel>``, ``<server>:dm:<bot
username>:<person>``, ``<server>:gdm:<digest>``), first match wins, each naming the
agents in that room and the room's parameters.
``gateway`` is the doorbell listener and the attachment limits (design §3.3).

Who is a bot, whose instructions a bot takes and who moderates a room all come from
here, through :class:`~coop.room.roster.Roster`, never from the platform alone.

```yaml
servers:
  lab-mm:
    type: mattermost
    url: https://mm.example
    team: lab
    owners: [glin]
    guests: [pat]
    verify_tls: false                                     # a self-signed certificate
    bots:
      laomei:  {username: laomei_bot, token_file: servers/lab-mm/laomei.token}
      wavebro: {username: wavebro_bot, password_file: servers/lab-mm/wavebro.password, owners: [wave]}
      muse:    {username: muse_bot}                      # roster only
agents:
  laomei:  {type: remote, token_file: agents/laomei/token}
  wavebro: {type: remote, token_file: agents/wavebro/token}
gateway:
  listen: 127.0.0.1:7474
  tls: {cert: gateway/cert.pem, key: gateway/key.pem}
  attachments: {max_size_mb: 0, max_per_post: 0, transfer_timeout_seconds: 120}
classifier:
  command: [claude, -p, --output-format, text]
rooms:
  "lab-mm:team":
    agents: [laomei, wavebro, muse]
    enforce: false
```

Relative paths are relative to the directory the configuration file is in, which
in a normal install is the runtime directory (``coop/paths.py``).
"""

from __future__ import annotations

import ipaddress
import math
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, get_type_hints

import httpx
import yaml

from .paths import RUNTIME_DIR
from .room.attachments import Limits
from .room.classifier_cli import DEFAULT_COMMAND as DEFAULT_CLASSIFIER_COMMAND
from .room.classifier_jev import DEFAULT_BASE_URL as DEFAULT_JEV_BASE_URL
from .room.classifier_jev import DEFAULT_MODEL as DEFAULT_JEV_MODEL
from .room.classifier_jev import DEFAULT_THRESHOLD as DEFAULT_JEV_THRESHOLD
from .room.model import Params
from .room.roster import Roster
from .room_pattern import InvalidRoomPattern, RoomPattern

DESIGN = "docs/design/remote-agent-gateway.md"
SERVER_TYPES = ("mattermost", "rocketchat")
CLASSIFIER_KINDS = ("cli", "jev")
# Fields of the frozen gateway's ``agents:`` entries that have no meaning here: the
# agent runs on its own host, under its own permissions (design §3.4, §4).
REJECTED_AGENT_FIELDS = ("permissions", "owner_allowed_tools", "guest_allowed_tools", "tool_presets",
                         "command", "working_directory")
_PARAM_FIELDS = {f.name for f in fields(Params)}
# What each room parameter must be: the annotation, with the Literal (classifier_fallback)
# read as str. A bool is not an int here, and "false" is not a bool.
_PARAM_TYPES = {name: (hint if hint in (bool, int, float, str) else str)
                for name, hint in get_type_hints(Params).items()}


class ConfigError(ValueError):
    """The file is not a configuration the daemon can run; the message says where."""


@dataclass(frozen=True)
class Bot:
    """One agent's account on one server. ``token_file`` holds a bearer token (a bot
    access token or a personal access token on Mattermost, a personal access token on
    Rocket.Chat), ``password_file`` the account's password for the platform's login
    call; one of the two, or neither for a roster-only bot."""

    agent: str
    username: str
    token_file: Path | None
    owners: frozenset[str]
    password_file: Path | None = None

    @property
    def hosted(self) -> bool:
        return self.token_file is not None or self.password_file is not None


@dataclass(frozen=True)
class Server:
    name: str
    type: str
    url: str
    team: str | None
    owners: frozenset[str]
    guests: frozenset[str]
    bots: dict[str, Bot]  # by agent name
    verify_tls: bool = True  # ``False``: the server's certificate is not checked (a lab's self-signed one)

    def bot_by_username(self, username: str) -> Bot | None:
        for bot in self.bots.values():
            if bot.username == username:
                return bot
        return None


@dataclass(frozen=True)
class Agent:
    name: str
    token_file: Path
    heartbeat: str = "gateway"
    bio_source: str = "pushed"


@dataclass(frozen=True)
class RoomRule:
    pattern: RoomPattern
    agents: tuple[str, ...]
    params: Params


def is_loopback_host(host: str) -> bool:
    """``127.0.0.0/8``, ``::1``, the mapped ``::ffff:127.x`` and the name ``localhost``."""
    host = host.lower()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host == "localhost"
    mapped = ip.ipv4_mapped if ip.version == 6 else None  # ::ffff:127.0.0.1: False on 3.12.0-3.12.3
    return ip.is_loopback or (mapped is not None and mapped.is_loopback)


@dataclass(frozen=True)
class Listen:
    address: str = "127.0.0.1:7474"
    tls: tuple[Path, Path] | None = None  # (cert, key)

    @property
    def plain_off_loopback(self) -> bool:
        """Plain http on an address other than loopback: the agents' tokens travel in
        clear unless a proxy in front terminates TLS (design §3.2). Said by the gateway
        at start and reload and by ``config add agent``; ``read``/``send``/``done`` say
        nothing, the operator configured the address and a line in the agent's context
        would change nothing. ``coop agent run`` says it once at start for the address
        it was given, which a proxy in front can make a different one."""
        return self.tls is None and not is_loopback_host(self.address.rpartition(":")[0].strip("[]"))
    attachments: Limits = Limits()  # applied on reload, but the drain of a refused send's body is sized at start
    bio_max_age_days: int = 7  # `coop status` warns on a bio older than this, or never pushed; `GET /v1/agents/me` reports it stale (design §3.3)


@dataclass(frozen=True)
class ClassifierConfig:
    """``kind: cli`` (the default) runs one command per post with the prompt on stdin
    (:mod:`coop.room.classifier_cli`); ``kind: jev`` asks TypeSafe's Jev over HTTPS
    with the key in ``api_key_file`` (:mod:`coop.room.classifier_jev`), and the
    classifier state — the room's name, the post with its author, the thread's recent
    history, the bots' usernames, display names, nicknames and bios, and the room's
    people by username, display name and nickname, each with the bots it owns — leaves
    the machine for ``base_url``. Rooms with ``classifier_enabled: false`` never run either."""

    kind: str = "cli"
    command: tuple[str, ...] = DEFAULT_CLASSIFIER_COMMAND  # cli
    working_directory: Path | None = None  # cli
    api_key_file: Path | None = None  # jev: read at start and reload, like a token file
    model: str = DEFAULT_JEV_MODEL  # jev
    threshold: float = DEFAULT_JEV_THRESHOLD  # jev: a bot is added at this probability of having something to add
    base_url: str = DEFAULT_JEV_BASE_URL  # jev

    @property
    def plain_off_loopback(self) -> bool:
        """A ``base_url`` that sends the key in clear to another host (a plain-http
        proxy); said by the gateway at start and reload, as for its own listener."""
        url = httpx.URL(self.base_url)
        return self.kind == "jev" and url.scheme == "http" and not is_loopback_host(url.host)


@dataclass(frozen=True)
class Config:
    servers: dict[str, Server]
    agents: dict[str, Agent]
    rooms: tuple[RoomRule, ...]
    gateway: Listen
    classifier: ClassifierConfig = ClassifierConfig()

    def rule_for(self, handle: str) -> RoomRule | None:
        """The first ``rooms`` entry matching the room's handle
        (:func:`~coop.connectors.base.handle_for`), or none."""
        for rule in self.rooms:
            if rule.pattern.matches(handle):
                return rule
        return None

    def roster_for(self, server: str, rule: RoomRule) -> Roster:
        """The room's roster on ``server``, in the platform's namespace: the usernames
        of the rule's agents that have a bot there, in the rule's order, each with its
        own owners; the server's guests."""
        found = self.servers[server]
        present = [found.bots[a] for a in rule.agents if a in found.bots]
        return Roster(tuple(b.username for b in present), {b.username: b.owners for b in present}, found.guests)

    def missing_bots(self, server: str, rule: RoomRule) -> tuple[str, ...]:
        """The rule's agents with no bot on ``server``: listed for a room they cannot be in."""
        return tuple(a for a in rule.agents if a not in self.servers[server].bots)


# ── loading ─────────────────────────────────────────────────────────────────


class _Loader(yaml.SafeLoader):
    """``yaml.safe_load`` keeps the last of two equal keys in a mapping and says nothing:
    a second ``gateway:`` block at the end of the file silently dropped the ``listen``
    of the first. Here a key written twice is a YAML error naming it and its line."""

    def flatten_mapping(self, node):
        # the scan runs here, on the node as written: flattening prepends the pairs a ``<<``
        # merges in, and a node reached through an alias is flattened once for each
        # reader, so a scan after it would take an inherited key and its override for
        # two writings. A node is scanned once. The scan constructs nothing: a key is
        # the scalar as written (its resolved tag and its text), so no tag the mapping's
        # own construction handles specially (``<<``, ``=``) can fail here first; ``<<``
        # is not a key, a non-scalar key is left to that construction, and two spellings
        # of one value (``1`` and ``0x1``) pass as before.
        scanned = self.__dict__.setdefault("_scanned", set())
        if node not in scanned:
            scanned.add(node)
            seen: dict[tuple[str, str], int] = {}
            for key_node, _ in node.value:
                if not isinstance(key_node, yaml.ScalarNode) or key_node.tag == "tag:yaml.org,2002:merge":
                    continue
                tag = "tag:yaml.org,2002:str" if key_node.tag == "tag:yaml.org,2002:value" else key_node.tag
                key = (tag, key_node.value)
                if key in seen:
                    raise yaml.constructor.ConstructorError(
                        None, None, f"the key {key_node.value!r} is written twice (lines {seen[key]} and "
                        f"{key_node.start_mark.line + 1}); one of the two is silently lost", key_node.start_mark)
                seen[key] = key_node.start_mark.line + 1
        super().flatten_mapping(node)


def read_yaml(text: str) -> object:
    """The document, with a key written twice in any mapping refused (:class:`yaml.YAMLError`)."""
    return yaml.load(text, Loader=_Loader)


def load(path: Path, base: Path | None = None) -> Config:
    base = path.parent if base is None else base
    try:
        with open(path, encoding="utf-8") as f:
            raw = read_yaml(f.read())
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: not YAML: {exc}") from None
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: the document is not a mapping")
    return parse(raw, base)


def parse(raw: dict, base: Path = RUNTIME_DIR) -> Config:
    _only_keys(raw, ("servers", "agents", "rooms", "gateway", "classifier"), "the document")
    servers = {name: _server(name, entry, base) for name, entry in _mapping(raw, "servers").items()}
    agents = {name: _agent(name, entry, base) for name, entry in _mapping(raw, "agents").items()}
    rooms = tuple(_room(pattern, entry) for pattern, entry in _mapping(raw, "rooms").items())
    config = Config(servers, agents, rooms, _listen(_mapping(raw, "gateway"), base),
                    _classifier(_mapping(raw, "classifier"), base))
    _cross_check(config)
    return config


def _server(name: str, entry: Any, base: Path) -> Server:
    where = f"servers.{name}"
    entry = _is_mapping(entry, where)
    _only_keys(entry, ("type", "url", "team", "owners", "guests", "bots", "verify_tls"), where)
    kind = _string(entry, "type", where)
    if kind not in SERVER_TYPES:
        raise ConfigError(f"{where}.type: {kind!r} is not one of {SERVER_TYPES}")
    team = entry.get("team")
    if kind == "mattermost" and not isinstance(team, str):
        raise ConfigError(f"{where}.team: a mattermost server names its team")
    owners = _names(entry.get("owners", []), f"{where}.owners")
    bots = {agent: _bot(agent, raw, owners, base, f"{where}.bots.{agent}")
            for agent, raw in _mapping(entry, "bots", where).items()}
    seen: dict[str, str] = {}
    for bot in bots.values():
        if bot.username in seen:
            raise ConfigError(f"{where}.bots: {seen[bot.username]!r} and {bot.agent!r} share username {bot.username!r}")
        seen[bot.username] = bot.agent
    verify = entry.get("verify_tls", True)
    if not isinstance(verify, bool):
        raise ConfigError(f"{where}.verify_tls: {verify!r} is not a boolean")
    return Server(name, kind, _string(entry, "url", where), team, owners,
                  _names(entry.get("guests", []), f"{where}.guests"), bots, verify)


def _bot(agent: str, entry: Any, default_owners: frozenset[str], base: Path, where: str) -> Bot:
    entry = _is_mapping(entry, where)
    _only_keys(entry, ("username", "token_file", "password_file", "owners"), where)
    files: dict[str, Path | None] = {}
    for key in ("token_file", "password_file"):
        value = entry.get(key)
        if value is not None and not isinstance(value, str):
            raise ConfigError(f"{where}.{key}: not a string")
        files[key] = None if value is None else _path(value, base)
    if files["token_file"] is not None and files["password_file"] is not None:
        raise ConfigError(f"{where}: token_file or password_file, not both")
    owners = _names(entry["owners"], f"{where}.owners") if "owners" in entry else default_owners
    return Bot(agent, _string(entry, "username", where), files["token_file"], owners, files["password_file"])


def _agent(name: str, entry: Any, base: Path) -> Agent:
    where = f"agents.{name}"
    entry = _is_mapping(entry, where)
    rejected = [k for k in REJECTED_AGENT_FIELDS if k in entry]
    if rejected:
        raise ConfigError(f"{where}: {rejected} are not gateway settings any more; the agent runs on its own "
                          f"host under its own permissions ({DESIGN} §3.4)")
    _only_keys(entry, ("type", "token_file", "heartbeat", "bio_source"), where)
    kind = _string(entry, "type", where)
    if kind != "remote":
        raise ConfigError(f"{where}.type: {kind!r}; every agent is `remote` now, reached through the doorbell "
                          f"({DESIGN} §4)")
    heartbeat = entry.get("heartbeat", "gateway")
    if heartbeat != "gateway":
        raise ConfigError(f"{where}.heartbeat: {heartbeat!r}; only `gateway` is defined ({DESIGN} §5.7)")
    bio_source = entry.get("bio_source", "pushed")
    if bio_source != "pushed":
        raise ConfigError(f"{where}.bio_source: {bio_source!r}; only `pushed` is defined ({DESIGN} §4)")
    return Agent(name, _path(_string(entry, "token_file", where), base), heartbeat, bio_source)


def _room(pattern: str, entry: Any) -> RoomRule:
    where = f"rooms.{pattern!r}"
    try:
        compiled = RoomPattern(pattern)
    except InvalidRoomPattern as exc:
        raise ConfigError(f"{where}: {exc}") from None
    entry = _is_mapping(entry, where)
    unknown = sorted(set(entry) - _PARAM_FIELDS - {"agents"})
    if unknown:
        raise ConfigError(f"{where}: unknown settings {unknown}")
    agents = entry.get("agents")
    if not isinstance(agents, list) or not agents or not all(isinstance(a, str) for a in agents):
        raise ConfigError(f"{where}.agents: a non-empty list of agent names")
    if len(set(agents)) != len(agents):
        raise ConfigError(f"{where}.agents: names repeat")
    values = {k: v for k, v in entry.items() if k != "agents"}
    for key, value in values.items():
        expected = _PARAM_TYPES[key]
        ok = (isinstance(value, bool) if expected is bool
              else isinstance(value, str) if expected is str
              else isinstance(value, (int, float)) and not isinstance(value, bool)
              and (expected is float or isinstance(value, int)))
        if not ok:
            raise ConfigError(f"{where}.{key}: {value!r} is not {expected.__name__}")
    try:
        params = Params(**values)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{where}: {exc}") from None
    return RoomRule(compiled, tuple(agents), params)


def _listen(entry: Any, base: Path) -> Listen:
    where = "gateway"
    entry = _is_mapping(entry, where)
    _only_keys(entry, ("listen", "tls", "attachments", "bio_max_age_days"), where)
    limits = _attachments(entry.get("attachments"), f"{where}.attachments")
    max_age = entry.get("bio_max_age_days")
    if max_age is None:
        max_age = Listen.bio_max_age_days
    if isinstance(max_age, bool) or not isinstance(max_age, int) or max_age < 1:
        raise ConfigError(f"{where}.bio_max_age_days: a whole number of days, at least 1")
    address = entry.get("listen", Listen.address)
    if not isinstance(address, str) or ":" not in address:
        raise ConfigError(f"{where}.listen: a `host:port` address")
    port = address.rpartition(":")[2]
    if not port.isdigit() or int(port) > 65535:  # 0 is valid: the kernel picks (tests, a proxy in front)
        raise ConfigError(f"{where}.listen: {port!r} is not a port (0-65535)")
    tls = entry.get("tls")
    if tls is None:
        return Listen(address, None, limits, max_age)
    tls = _is_mapping(tls, f"{where}.tls")
    _only_keys(tls, ("cert", "key"), f"{where}.tls")
    return Listen(address, (_path(_string(tls, "cert", f"{where}.tls"), base),
                            _path(_string(tls, "key", f"{where}.tls"), base)), limits, max_age)


def _attachments(entry: Any, where: str) -> Limits:
    """``gateway.attachments`` (design §3.3): sizes and counts ``0`` leave the platform's
    own limits in force."""
    if entry is None:
        return Limits()
    entry = _is_mapping(entry, where)
    _only_keys(entry, ("max_size_mb", "max_per_post", "transfer_timeout_seconds"), where)
    values = {}
    for key, kind, least in (("max_size_mb", float, 0), ("max_per_post", int, 0), ("transfer_timeout_seconds", float, 1)):
        value = entry.get(key)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < least:
            raise ConfigError(f"{where}.{key}: a number of at least {least}")
        if kind is int and int(value) != value:
            raise ConfigError(f"{where}.{key}: a whole number")
        values[key] = kind(value)
    return Limits(**values)


def _classifier(entry: Any, base: Path) -> ClassifierConfig:
    where = "classifier"
    entry = _is_mapping(entry, where)
    kind = entry.get("kind", "cli")
    if kind not in CLASSIFIER_KINDS:
        raise ConfigError(f"{where}.kind: {kind!r} is not one of {CLASSIFIER_KINDS}")
    if kind == "jev":
        return _jev_classifier(entry, base, where)
    _only_keys(entry, ("kind", "command", "working_directory"), where)
    command = entry.get("command", list(DEFAULT_CLASSIFIER_COMMAND))
    if not isinstance(command, list) or not command or not all(isinstance(c, str) and c for c in command):
        raise ConfigError(f"{where}.command: a non-empty list of strings")
    cwd = entry.get("working_directory")
    if cwd is not None and not isinstance(cwd, str):
        raise ConfigError(f"{where}.working_directory: not a string")
    return ClassifierConfig("cli", tuple(command), None if cwd is None else _path(cwd, base))


def _jev_classifier(entry: dict, base: Path, where: str) -> ClassifierConfig:
    _only_keys(entry, ("kind", "api_key_file", "model", "threshold", "base_url"), where)
    api_key_file = _path(_string(entry, "api_key_file", where), base)
    model = entry.get("model", DEFAULT_JEV_MODEL)
    if not isinstance(model, str) or not model:
        raise ConfigError(f"{where}.model: a non-empty string")
    threshold = entry.get("threshold", DEFAULT_JEV_THRESHOLD)
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 < threshold < 1:
        raise ConfigError(f"{where}.threshold: a number between 0 and 1, exclusive")
    base_url = entry.get("base_url", DEFAULT_JEV_BASE_URL)
    if not isinstance(base_url, str) or not _is_http_url(base_url):
        raise ConfigError(f"{where}.base_url: an http(s):// URL with a host")
    return ClassifierConfig("jev", api_key_file=api_key_file, model=model, threshold=float(threshold),
                            base_url=base_url.rstrip("/"))


def _cross_check(config: Config) -> None:
    for server in config.servers.values():
        for bot in server.bots.values():
            if bot.hosted and bot.agent not in config.agents:
                raise ConfigError(f"servers.{server.name}.bots.{bot.agent}: has credentials but no agents.{bot.agent} "
                                  "entry; a bot the gateway posts as belongs to an agent it wakes")
            if not bot.hosted and bot.agent in config.agents:
                raise ConfigError(f"servers.{server.name}.bots.{bot.agent}: no token_file or password_file, yet "
                                  f"agents.{bot.agent} exists; the gateway cannot post as a bot it cannot log in as")
    known = set(config.agents) | {a for s in config.servers.values() for a in s.bots}
    for rule in config.rooms:
        unknown = [a for a in rule.agents if a not in known]
        if unknown:
            raise ConfigError(f"rooms.{rule.pattern.raw!r}.agents: {unknown} are neither agents nor bots on any server")


# ── helpers ─────────────────────────────────────────────────────────────────


def _is_http_url(url: str) -> bool:
    """A URL the HTTP client accepts, with an http(s) scheme and a host — nothing more.
    The client that will call it is the judge, not a parser of our own; what joins onto
    it and whether it answers is for the call to find out. (Owner's call, 2026-12-02,
    after three rounds of hand-written conditions each caught by the next review.)"""
    try:
        parsed = httpx.URL(url)
    except httpx.InvalidURL:
        return False
    return parsed.scheme in ("https", "http") and bool(parsed.host)


def _is_mapping(value: Any, where: str) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{where}: not a mapping")
    return value


def _mapping(parent: dict, key: str, where: str = "the document") -> dict:
    """The section, ``{}`` when absent or null; any other value must be a mapping, so a
    ``rooms: []`` is refused rather than read as no rooms."""
    value = parent.get(key)
    if value is None:
        value = {}
    return _is_mapping(value, f"{where}.{key}" if where != "the document" else key)


def _only_keys(entry: dict, allowed: tuple[str, ...], where: str) -> None:
    unknown = sorted(set(entry) - set(allowed))
    if unknown:
        raise ConfigError(f"{where}: unknown keys {unknown}")


def _string(entry: dict, key: str, where: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{where}.{key}: a non-empty string is required")
    return value


def _names(value: Any, where: str) -> frozenset[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{where}: a list of names")
    return frozenset(value)


def _path(text: str, base: Path) -> Path:
    path = Path(text).expanduser()
    return path if path.is_absolute() else base / path
