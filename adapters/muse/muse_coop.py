#!/usr/bin/env python3
"""AgentCoop adapter for Muse agents (path one: own process on the HTTP API).

Muse has no CLI a utility can run as a child process, so this adapter is
the long-running process itself. It has two halves that share one state
directory and one connection configuration:

- ``muse-coop poller``: a daemon (run it under systemd) that long-polls the
  gateway for wakes. On a wake it fetches the rules document when the
  version moved, reads the wake's posts (that read is recorded on the
  lease), and writes the whole turn to ``<state>/pending/<wake_id>.json``.
  It never sends, and calls ``done`` only to fail a turn it could not
  hand off: the turn belongs to the worker.
- ``muse-coop send|done|read|bio|status|once-post|attachment``: the CLI the
  Muse worker runs inside a turn. ``done`` removes the pending file, which
  is how the poller learns the turn finished and may poll again.

Between them sits a Muse hook (see ``templates/``): it notices a pending
file and wakes a worker agent with a prompt that points at the inbox file
and at this CLI. The hook script carries no secrets; the token lives in a
0600 file (or an environment variable) that only this process reads.

Standard library only, so it runs on a stock Muse VM with no install step.
See README.md in this directory for setup and the turn rules.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import mimetypes
import os
import re
import secrets
import socket
import ssl
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_STATE_DIR = "~/.muse-coop"
DEFAULT_WAIT = 30.0
TIMEOUT_SLACK = 10.0
REQUEST_TIMEOUT = 30.0
TRANSFER_TIMEOUT = 120.0
# A bot's own mode in one thread (the room rules' thread subscription).
SUBSCRIPTIONS = ("subscribed", "unsubscribed", "default")
# Exit status for a failure retrying cannot fix (a refused token, a
# certificate that is not the pin). The systemd unit lists it in
# RestartPreventExitStatus, so a bad token or pin stops the poller
# instead of restart-looping every few seconds.
EXIT_FATAL = 78


# --------------------------------------------------------------------------
# Errors


class CoopError(Exception):
    """A gateway answer that is not success. ``status`` is the HTTP status,
    ``payload`` the decoded JSON body when there was one."""

    def __init__(self, status: int, message: str, payload: dict | None = None) -> None:
        super().__init__(f"gateway answered {status}: {message}")
        self.status = status
        self.message = message
        self.payload = payload or {}


class CertificateMismatch(Exception):
    """The gateway presented a certificate whose fingerprint is not the pin."""


class LostResponse(Exception):
    """A send whose outcome is unknown (504 or a timeout). The reply may
    have been posted; a send is never retried blindly. Read the room and
    post again only if the reply is not there."""


class ConfigError(Exception):
    """The connection configuration is missing or unusable."""


class LocalRefusal(Exception):
    """The CLI refused a send before anything reached the gateway. Kept
    distinct from CoopError so the message never reads as a gateway
    refusal (a fabricated 422 would send the worker debugging the room
    rules for a mistake made on this host)."""


class ProtocolError(Exception):
    """A 200 answer whose body is not the JSON document the API promises
    (a proxy error page, say). Raised rather than read as an empty
    document, which the poller would spin on in a tight loop."""


# --------------------------------------------------------------------------
# Configuration


def _read_token_file(path: Path) -> str:
    # A missing or unreadable token file is a broken config (exit 2,
    # which the systemd unit does not restart on), not a traceback
    # exit 1 that restart-loops.
    try:
        mode = path.stat().st_mode & 0o777
        if mode & 0o077:
            raise ConfigError(
                f"token file {path} is mode {mode:03o}; chmod 600 it before use"
            )
        token = path.read_text().strip()
    except OSError as exc:
        raise ConfigError(f"token file {path}: {exc.strerror or exc}") from None
    if not token:
        raise ConfigError(f"token file {path} is empty")
    return token


def _inline_token(config_path: Path, value) -> str:
    """A token written into the config file itself. Accepted so a
    hand-written config still works, but the token then sits in a file
    people copy around; token_file is the documented route. Either way
    the file holding it gets the token file's rule: refuse a mode
    anyone else can read, whether or not this token is the one used."""
    try:
        mode = config_path.stat().st_mode & 0o777
    except OSError as exc:
        raise ConfigError(
            f"config file {config_path}: {exc.strerror or exc}"
        ) from None
    if mode & 0o077:
        raise ConfigError(
            f"config file {config_path} holds an inline token and is "
            f"mode {mode:03o}; chmod 600 it, or move the token to "
            "a 0600 token_file"
        )
    return str(value)


def _load_config_file(expanded: Path, *, required: bool) -> dict:
    """The TOML config's [connection] and [adapter] tables merged.
    Malformed TOML is a broken config like any other: ConfigError,
    exit 2, no restart loop under systemd."""
    if not expanded.is_file():
        if required:
            raise ConfigError(f"config file {expanded} does not exist")
        return {}
    try:
        with expanded.open("rb") as fh:
            doc = tomllib.load(fh)
    except (tomllib.TOMLDecodeError, OSError) as exc:
        raise ConfigError(f"config file {expanded}: {exc}") from None
    return {**doc.get("connection", {}), **doc.get("adapter", {})}


class Config:
    """Connection values plus the state directory.

    Precedence: explicit arguments, then environment (``COOP_GATEWAY``,
    ``COOP_TOKEN``, ``COOP_FINGERPRINT``, ``MUSE_COOP_STATE_DIR``), then a
    TOML config file (``--config``, ``MUSE_COOP_CONFIG``, or
    ``~/.config/muse-coop/config.toml``)::

        [connection]
        gateway = "https://gateway-host:7474"
        token_file = "~/.config/muse-coop/token"   # 0600, outside any repo
        fingerprint = "<sha256 hex>"               # omit for a CA-signed cert

        [adapter]
        state_dir = "~/.muse-coop"
    """

    def __init__(
        self,
        gateway: str | None = None,
        token: str | None = None,
        fingerprint: str | None = None,
        state_dir: str | None = None,
        config_file: str | None = None,
        env: dict | None = None,
    ) -> None:
        env = os.environ if env is None else env
        file_values: dict = {}
        path = (
            config_file
            or env.get("MUSE_COOP_CONFIG")
            or "~/.config/muse-coop/config.toml"
        )
        expanded = Path(path).expanduser()
        file_values = _load_config_file(
            expanded, required=bool(config_file or env.get("MUSE_COOP_CONFIG")))

        self.gateway = (
            gateway or env.get("COOP_GATEWAY") or file_values.get("gateway") or ""
        ).rstrip("/")
        self.fingerprint = (
            fingerprint or env.get("COOP_FINGERPRINT") or file_values.get("fingerprint")
        ) or None
        self.state_dir = Path(
            state_dir
            or env.get("MUSE_COOP_STATE_DIR")
            or file_values.get("state_dir")
            or DEFAULT_STATE_DIR
        ).expanduser()

        self.token = token or env.get("COOP_TOKEN") or ""
        if not self.token and file_values.get("token_file"):
            if not isinstance(file_values["token_file"], str):
                raise ConfigError("[connection] token_file must be a path string")
            self.token = _read_token_file(Path(file_values["token_file"]).expanduser())
        if file_values.get("token"):
            inline = _inline_token(expanded, file_values["token"])
            if not self.token:
                self.token = inline
        if not self.gateway:
            raise ConfigError(
                "no gateway address: set COOP_GATEWAY or [connection] gateway"
            )
        if not self.token:
            raise ConfigError(
                "no token: set COOP_TOKEN or [connection] token_file (a 0600 file)"
            )
        parts = urllib.parse.urlsplit(self.gateway)
        if parts.scheme == "http" and parts.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ConfigError(
                "a plain http:// gateway address is for loopback or an SSH "
                "tunnel to loopback only"
            )
        if parts.scheme not in ("http", "https"):
            raise ConfigError(f"gateway address {self.gateway!r} is not http(s)")


# --------------------------------------------------------------------------
# Certificate pinning


def cert_fingerprint(pem: str) -> str:
    """SHA-256 fingerprint of the first certificate in ``pem``, as
    ``openssl x509 -fingerprint -sha256`` prints it."""
    begin, end = "-----BEGIN CERTIFICATE-----", "-----END CERTIFICATE-----"
    start = pem.find(begin)
    stop = pem.find(end, start)
    if start < 0 or stop < 0:
        raise CertificateMismatch("the gateway presented no certificate block")
    der = ssl.PEM_cert_to_DER_cert(pem[start : stop + len(end)])
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i : i + 2] for i in range(0, len(digest), 2))


def _plain_fingerprint(text: str) -> str:
    return "".join(text.split()).replace(":", "").upper()


def _fetch_cert_pem(host: str, port: int, timeout: float) -> str:
    """The PEM certificate ``host:port`` presents. Honors the standard
    ``HTTPS_PROXY``/``https_proxy`` environment (CONNECT tunnel), the same
    proxy ``urllib`` uses for the API calls themselves, so a gateway
    reachable only through a proxy (for example a tailnet address behind
    a tunnel proxy) can still be pinned. ``NO_PROXY`` hosts go direct.
    The proxy choice is ``urllib``'s own (``getproxies`` /
    ``proxy_bypass``), not a reimplementation, so the certificate fetch
    and the API calls can never disagree about the route: lowercase
    variables win, an empty lowercase value means no proxy, and
    ``NO_PROXY`` matching is exactly what the API calls get."""
    proxy = urllib.request.getproxies().get("https") or ""
    if not proxy or urllib.request.proxy_bypass(host):
        return ssl.get_server_certificate((host, port), timeout=timeout)
    parts = urllib.parse.urlsplit(proxy)
    try:
        proxy_port = parts.port
    except ValueError:
        # urlsplit defers port validation to this access; a non-numeric
        # or out-of-range port is the same broken config as a missing
        # one, not a traceback.
        raise ConfigError(
            "HTTPS_PROXY is set but its proxy URL has an invalid port; "
            "use the form http://host:port"
        ) from None
    if not parts.hostname or proxy_port is None:
        # Silently going direct would hide a broken proxy setting behind
        # a confusing direct-connection failure (or worse, succeed around
        # a proxy the operator meant to require). Name the fix instead;
        # the value itself is not echoed, it may carry credentials. A
        # missing port is not guessed either: the conventional 8080
        # may not be what urllib uses for the API calls, and guessing
        # wrong would fetch the certificate by a different route.
        raise ConfigError(
            "HTTPS_PROXY is set but is not a proxy URL with a scheme, "
            "host and port; use the form http://host:port"
        )
    sock = socket.create_connection((parts.hostname, proxy_port), timeout=timeout)
    try:
        authority = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
        lines = [f"CONNECT {authority} HTTP/1.1", f"Host: {authority}"]
        if parts.username:
            credentials = f"{urllib.parse.unquote(parts.username)}:{urllib.parse.unquote(parts.password or '')}"
            lines.append(
                "Proxy-Authorization: Basic "
                + base64.b64encode(credentials.encode()).decode()
            )
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = sock.recv(4096)
            if not chunk:
                # A proxy that closes or refuses the tunnel is a
                # transient network failure, not a certificate problem:
                # ConnectionError (an OSError) so the poller backs off
                # and retries instead of dying with EXIT_FATAL. Only a
                # fingerprint mismatch is fatal.
                raise ConnectionError("the proxy closed the CONNECT tunnel")
            response += chunk
            if len(response) > 65536:
                raise ConnectionError("the proxy CONNECT response is too large")
        status = response.split(b"\r\n", 1)[0].decode(errors="replace")
        if " 200 " not in f" {status} ":
            raise ConnectionError(f"the proxy refused the CONNECT tunnel: {status}")
        context = ssl._create_unverified_context()
        # Unverified is not anonymous: send SNI for the gateway host, as
        # ssl.get_server_certificate and urllib do on their routes, so a
        # frontend that picks a certificate by SNI presents the pinned
        # one instead of its default. An IP-literal host sends no SNI.
        with context.wrap_socket(sock, server_hostname=host) as tls:
            der = tls.getpeercert(binary_form=True)
        if not der:
            raise ConnectionError("the gateway presented no certificate")
        return ssl.DER_cert_to_PEM_cert(der)
    finally:
        sock.close()


def pinned_context(address: str, expected: str, timeout: float = REQUEST_TIMEOUT) -> ssl.SSLContext:
    """A context trusting only the certificate ``address`` presents, after
    checking its fingerprint against ``expected``. Refuses on mismatch."""
    parts = urllib.parse.urlsplit(address)
    pem = _fetch_cert_pem(parts.hostname or "", parts.port or 443, timeout)
    presented = cert_fingerprint(pem)
    if _plain_fingerprint(presented) != _plain_fingerprint(expected):
        raise CertificateMismatch(
            f"the gateway's certificate fingerprint {presented} is not the "
            f"pinned {expected}; refusing to connect"
        )
    context = ssl.create_default_context(cadata=pem)
    context.check_hostname = False  # the pin is the identity, not the cert name
    return context


# --------------------------------------------------------------------------
# HTTP client


class Client:
    """The gateway HTTP API, one method per endpoint. No retries anywhere:
    the poller decides what a transient failure means, and a send is never
    retried (see :class:`LostResponse`)."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self._context: ssl.SSLContext | None = None
        self._context_ready = False

    def _ssl_context(self) -> ssl.SSLContext | None:
        if not self._context_ready:
            parts = urllib.parse.urlsplit(self.config.gateway)
            if parts.scheme == "https" and self.config.fingerprint:
                self._context = pinned_context(self.config.gateway, self.config.fingerprint)
            self._context_ready = True
        return self._context

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        body: dict | None = None,
        raw_body: bytes | None = None,
        content_type: str | None = None,
        timeout: float = REQUEST_TIMEOUT,
        send: bool = False,
    ) -> tuple[int, bytes, dict]:
        url = self.config.gateway + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = raw_body
        headers = {"Authorization": f"Bearer {self.config.token}"}
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        elif content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(
                request, timeout=timeout, context=self._ssl_context()
            ) as response:
                return response.status, response.read(), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, self._error_body(exc, send), dict(exc.headers or {})
        except http.client.HTTPException as exc:
            # IncompleteRead, BadStatusLine, RemoteDisconnected: the
            # connection broke mid-response. These are not OSErrors, so
            # without this clause they escaped as tracebacks. For a
            # send the outcome is unknown exactly as with a 504.
            if send:
                raise LostResponse(
                    f"the send's response was cut off ({exc}) and the "
                    "reply may have been posted; read the room before "
                    "posting again"
                ) from None
            raise
        except (TimeoutError, ConnectionResetError, urllib.error.URLError) as exc:
            # A connection that never opened (refused, DNS) did not reach the
            # gateway; a timeout or reset mid-send may have. Only the latter
            # is a lost response, and only for a send.
            reason = getattr(exc, "reason", exc)
            if send and isinstance(
                reason, (TimeoutError, ConnectionResetError, http.client.HTTPException)
            ):
                raise LostResponse(
                    "the send's outcome is unknown (the connection was "
                    "lost or timed out) and the reply may have been "
                    "posted; read the room before posting again"
                ) from None
            raise

    @staticmethod
    def _error_body(exc: urllib.error.HTTPError, send: bool) -> bytes:
        # The error body is read off the same connection, so it can be
        # cut off too (IncompleteRead, a timeout, a reset). On a send,
        # a truncated 504 body must not bypass LostResponse: the
        # gateway already said the platform did not answer and the
        # reply may have been posted.
        try:
            return exc.read()
        except (http.client.HTTPException, OSError) as read_exc:
            if send:
                raise LostResponse(
                    f"the gateway answered {exc.code} but the response "
                    f"was cut off ({read_exc}) and the reply may have "
                    "been posted; read the room before posting again"
                ) from None
            raise

    def _json(self, method: str, path: str, **kwargs) -> dict:
        status, raw, _ = self._request(method, path, **kwargs)
        try:
            doc = json.loads(raw) if raw else {}
        except ValueError:
            doc = None
        if status == 200:
            if not isinstance(doc, dict):
                raise ProtocolError(
                    f"the gateway answered 200 with a body that is not a "
                    f"JSON object ({len(raw)} bytes); not treating it as "
                    "an empty answer"
                )
            return doc
        if not isinstance(doc, dict):
            doc = {}
        if kwargs.get("send") and status == 504:
            raise LostResponse(
                "the gateway got no answer from the platform and the reply "
                "may have been posted; read the room before posting again"
            )
        raise CoopError(status, str(doc.get("error") or raw.decode(errors="replace")), doc)

    # -- endpoints --------------------------------------------------------

    def poll(self, wait: float = DEFAULT_WAIT) -> dict | None:
        doc = self._json(
            "GET", "/v1/agents/me/wake",
            params={"wait": wait}, timeout=wait + TIMEOUT_SLACK,
        )
        return doc.get("wake")

    def rules(self) -> tuple[int, str]:
        doc = self._json("GET", "/v1/rules")
        return int(doc["version"]), str(doc["text"])

    def read_wake(self, wake_id: str) -> tuple[dict, list[dict]]:
        doc = self._json("GET", "/v1/agents/me/posts", params={"wake": wake_id})
        return doc["wake"], doc.get("posts", [])

    def read_room(
        self, room: str, after: str | None = None, last: int | None = None
    ) -> list[dict]:
        params: dict = {"room": room}
        if after is not None:
            params["after"] = after
        if last is not None:
            params["last"] = last
        return self._json("GET", "/v1/agents/me/posts", params=params).get("posts", [])

    def send(
        self,
        text: str | None,
        to: list[str],
        *,
        wake_id: str | None = None,
        thread: str | None = None,
        room: str | None = None,
        files: list[Path] | None = None,
        open_question: str | None = None,
        subscription: str | None = None,
    ) -> dict:
        if not to and open_question is None and not (files and not (text or "").strip()):
            # The recipients rule is about text: a files-only send with
            # no text is legal server-side and may omit `to`, and so
            # may an open question, which gives a reason for naming
            # nobody. Anything else with text needs recipients, and
            # refusing here saves a round trip, but the refusal is this
            # CLI's, not the gateway's, and says so.
            raise LocalRefusal(
                "refused locally, nothing was sent to the gateway: a "
                "reply with text needs `to` (the usernames it is for); "
                "only a files-only send with no text, or a question "
                "sent with --open-question WHY, may omit it"
            )
        body: dict = {
            "wake_id": wake_id, "thread": thread, "to": to,
            "text": text if (text or "").strip() else None,
        }
        if open_question is not None:
            # What makes a reason valid (not blank, with text, without
            # `to`) is the gateway's to judge; its 422 says which.
            body["open_question"] = open_question
        if subscription is not None:
            # The bot's own mode in the thread this send lands in. A
            # send the gateway refuses sets nothing.
            body["subscription"] = subscription
        if room is not None:
            body["room"] = room
        if not files:
            return self._json("POST", "/v1/agents/me/posts", body=body, send=True)
        entries = []
        blobs = []
        for path in files:
            blob = path.read_bytes()
            entries.append({
                "name": path.name,
                "content_type": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                "size": len(blob),
            })
            blobs.append((path.name, entries[-1]["content_type"], blob))
        body["files"] = entries
        boundary = secrets.token_hex(16)
        raw = _multipart(boundary, body, blobs)
        return self._json(
            "POST", "/v1/agents/me/posts",
            raw_body=raw,
            content_type=f"multipart/form-data; boundary={boundary}",
            timeout=TRANSFER_TIMEOUT,
            send=True,
        )

    def done(
        self, wake_id: str, answered: list[str] | None = None, failed: str | None = None,
        misrouted: str | None = None, subscriptions: dict[str, str] | None = None,
    ) -> bool:
        body = {"wake_id": wake_id, "answered": answered or [], "failed": failed,
                "misrouted": misrouted}
        if subscriptions:
            body["subscriptions"] = subscriptions
        doc = self._json("POST", "/v1/agents/me/done", body=body)
        return bool(doc.get("done"))

    def bio(self, text: str) -> int:
        return int(self._json("POST", "/v1/agents/me/bio", body={"text": text})["version"])

    def me(self) -> dict:
        return self._json("GET", "/v1/agents/me")

    def attachment(self, handle: str) -> tuple[str, bytes]:
        status, raw, headers = self._request(
            "GET",
            "/v1/agents/me/attachments/" + urllib.parse.quote(handle, safe=""),
            timeout=TRANSFER_TIMEOUT,
        )
        if status != 200:
            try:
                doc = json.loads(raw)
            except ValueError:
                doc = {}
            raise CoopError(status, str(doc.get("error") or "attachment fetch failed"), doc)
        disposition = headers.get("Content-Disposition", "")
        name = handle
        if 'filename="' in disposition:
            name = disposition.split('filename="', 1)[1].split('"', 1)[0] or handle
        return name, raw


def _multipart(boundary: str, body: dict, blobs: list[tuple[str, str, bytes]]) -> bytes:
    parts = [
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="reply"\r\n'
        "Content-Type: application/json\r\n\r\n".encode()
        + json.dumps(body).encode()
        + b"\r\n"
    ]
    for name, content_type, blob in blobs:
        safe = name.replace('"', "").replace("\\", "")
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{safe}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n".encode()
            + blob
            + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts)


# --------------------------------------------------------------------------
# State directory: the inbox the poller writes and the worker drains
#
#   <state>/pending/<wake_id>.json   one outstanding turn, hook-visible
#   <state>/claimed/<wake_id>.<boot_id>
#                                    hook claim marker, scoped to the boot
#                                    that claimed it (one worker per turn;
#                                    a claim from before a VM restart does
#                                    not block re-waking the turn). The
#                                    unscoped claimed/<wake_id> is the
#                                    pre-upgrade form of the same marker.
#                                    The marker carries claim_id,
#                                    claimed_at, boot_id and hook_pid
#                                    lines: the claim id is handed to
#                                    the worker, which passes it back
#                                    to ``done --claim`` so a late
#                                    cleanup can be told from the
#                                    current claim. A claim older than
#                                    the worker timeout limit plus a
#                                    margin (11 minutes) is reclaimable
#                                    by the hook: the worker is presumed
#                                    killed by its timeout. The hook
#                                    only wakes a worker, it does not
#                                    spawn one, so it cannot confirm the
#                                    old worker exited; claim age past
#                                    the timeout limit is the proxy.
#   <state>/claimed/<wake_id>.lock   per-wake lock directory shared by
#                                    the hook's claim/reclaim handoff
#                                    and this CLI's cleanup, so the
#                                    claim id is re-read and verified
#                                    inside the lock on both sides.
#   <state>/failed/<wake_id>.json    a turn whose lease expired unfinished
#   <state>/rules.md                 the rules document, as last fetched
#   <state>/rules-version            its version
#
# One turn at a time, across rooms: the poller does not poll while a turn
# is pending, so a wake in another room waits in the gateway with its lease
# not yet running. That is the pacing the integration document describes
# for an agent that serves one turn at a time, and it matches a Muse
# worker that handles one wake per invocation.


# The shape of /proc/sys/kernel/random/boot_id, the suffix the hook
# scopes its claim markers with.
_BOOT_ID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}")
    tmp.write_text(text)
    tmp.replace(path)


class State:
    def __init__(self, root: Path) -> None:
        self.root = root

    @property
    def pending_dir(self) -> Path:
        return self.root / "pending"

    @property
    def claimed_dir(self) -> Path:
        return self.root / "claimed"

    @property
    def failed_dir(self) -> Path:
        return self.root / "failed"

    def pending(self) -> list[Path]:
        if not self.pending_dir.is_dir():
            return []
        return sorted(self.pending_dir.glob("*.json"))

    def write_turn(self, turn: dict) -> Path:
        path = self.pending_dir / f"{turn['wake']['wake_id']}.json"
        _atomic_write(path, json.dumps(turn, indent=2, ensure_ascii=False))
        return path

    def _claim_files(self, wake_id: str) -> list[Path]:
        """Every claim marker for a turn: the boot-scoped form the
        hook writes now (one per boot that claimed it, so a turn
        re-woken after a restart carries the dead boot's marker too)
        and the unscoped pre-upgrade form. The suffix must look like
        a boot id, so one turn's markers never include another
        turn's claim whose wake id merely starts with this one, nor
        the per-wake lock directory."""
        try:
            entries = list(self.claimed_dir.iterdir())
        except OSError:
            return []
        return [
            entry for entry in entries
            if entry.is_file() and (
                entry.name == wake_id or (
                    entry.name.startswith(wake_id + ".")
                    and _BOOT_ID.fullmatch(entry.name[len(wake_id) + 1:])
                )
            )
        ]

    @staticmethod
    def _claim_fields(path: Path) -> dict[str, str]:
        fields: dict[str, str] = {}
        try:
            for line in path.read_text().splitlines():
                key, sep, value = line.partition("=")
                if sep:
                    fields[key.strip()] = value.strip()
        except OSError:
            pass
        return fields

    def _current_claim(self, wake_id: str) -> tuple[Path, dict[str, str]] | None:
        """The newest claim marker for a turn, by its claimed_at
        line, falling back to the file mtime for a pre-upgrade empty
        marker. The newest marker is the live claim: an older one
        is a dead boot's or a reclaimed worker's leftover."""
        best: tuple[float, Path, dict[str, str]] | None = None
        for entry in self._claim_files(wake_id):
            fields = self._claim_fields(entry)
            try:
                stamp = float(fields["claimed_at"])
            except (KeyError, ValueError):
                try:
                    stamp = entry.stat().st_mtime
                except OSError:
                    continue
            if best is None or stamp >= best[0]:
                best = (stamp, entry, fields)
        return (best[1], best[2]) if best else None

    def _wake_lock(self, wake_id: str):
        """The per-wake lock the hook's claim/reclaim handoff and
        this CLI's cleanup share: a lock directory, created with
        mkdir so shell and Python take the same lock. Held only for
        the re-read/verify/delete critical section, never across a
        gateway call. A lock older than 30 seconds is stale (its
        holder died inside a section that takes milliseconds) and
        is stolen."""
        import contextlib

        @contextlib.contextmanager
        def held():
            self.claimed_dir.mkdir(parents=True, exist_ok=True)
            lock = self.claimed_dir / f"{wake_id}.lock"
            deadline = time.time() + 5.0
            while True:
                try:
                    lock.mkdir()
                    break
                except FileExistsError:
                    try:
                        stale = time.time() - lock.stat().st_mtime > 30.0
                    except OSError:
                        stale = False
                    if stale:
                        try:
                            lock.rmdir()
                        except FileNotFoundError:
                            pass  # another holder stole it first
                        continue
                    if time.time() >= deadline:
                        raise TimeoutError(
                            f"claim lock for {wake_id} is held")
                    time.sleep(0.05)
            try:
                yield
            finally:
                try:
                    lock.rmdir()
                except FileNotFoundError:
                    pass  # stolen as stale while we held it

        return held()

    def claim_is_current(self, wake_id: str, claim_id: str) -> bool:
        """Inside the per-wake lock, re-read the current claim and
        say whether ``claim_id`` is still the live one. No claim
        marker at all counts as current (nothing newer owns the
        turn); a newer marker with a different id, or a legacy
        marker with no id, does not."""
        with self._wake_lock(wake_id):
            current = self._current_claim(wake_id)
            if current is None:
                return True
            return current[1].get("claim_id") == claim_id

    def _clear_claims(self, wake_id: str) -> None:
        for entry in self._claim_files(wake_id):
            entry.unlink(missing_ok=True)

    def clear_turn(self, wake_id: str, claim_id: str | None = None) -> bool:
        """Remove the pending file and claim markers, under the
        per-wake lock. With a claim id, re-read and verify it
        inside the lock first: if a newer claim owns the turn (the
        hook reclaimed it after this worker timed out), delete
        nothing and return False, so a late cleanup cannot delete
        the newer claim or the pending file under it. Without a
        claim id (a pre-upgrade worker prompt) the clear is
        unverified, as before."""
        with self._wake_lock(wake_id):
            if claim_id is not None:
                current = self._current_claim(wake_id)
                if current is not None and \
                        current[1].get("claim_id") != claim_id:
                    return False
            (self.pending_dir / f"{wake_id}.json").unlink(missing_ok=True)
            self._clear_claims(wake_id)
            return True

    def expire_turn(self, path: Path) -> Path:
        with self._wake_lock(path.stem):
            self.failed_dir.mkdir(parents=True, exist_ok=True)
            target = self.failed_dir / path.name
            path.replace(target)
            self._clear_claims(path.stem)
            return target

    def rules_version(self) -> int | None:
        try:
            return int((self.root / "rules-version").read_text().strip())
        except (OSError, ValueError):
            return None

    def write_rules(self, version: int, text: str) -> None:
        _atomic_write(self.root / "rules.md", text)
        _atomic_write(self.root / "rules-version", f"{version}\n")


# --------------------------------------------------------------------------
# Poller


def log(message: str) -> None:
    print(f"muse-coop: {message}", file=sys.stderr, flush=True)


class Poller:
    """Long-polls for wakes and hands each turn to the worker via the
    inbox. Never sends; calls done only to fail a turn it could not
    hand off. If the worker does not finish before the lease expires,
    the turn is logged and filed under
    ``failed/`` and polling resumes. That expiry is not quiet: the
    gateway posts a SYSTEM ERROR notice in the thread (once per
    failure streak, not per expiry), holds the bot out of the room
    (by default 30 s, doubling per consecutive failure to 600 s; both
    are room parameters), and redelivers the posts after the hold.
    The exception is an expiry after a refused ``done`` in an
    enforcing room, which is an invalid turn instead: the notice
    reads "invalid reply", there is no backoff hold, and repeated
    invalid turns can leave the bot degraded."""

    def __init__(
        self,
        client: Client,
        state: State,
        *,
        wait: float = DEFAULT_WAIT,
        tick: float = 1.0,
        now=time.time,
        sleep=time.sleep,
    ) -> None:
        self.client = client
        self.state = state
        self.wait = wait
        self.tick = tick
        self.now = now
        self.sleep = sleep

    def run_forever(self) -> int:
        backoff = 1.0
        while True:
            try:
                self.step()
                backoff = 1.0
            except CoopError as exc:
                if exc.status == 401:
                    log(f"the gateway refused the token (401): {exc.message}; "
                        "stopping (retrying cannot fix a refused token; "
                        "check the token, then restart the poller)")
                    return EXIT_FATAL
                log(f"gateway error {exc.status}: {exc.message}; retrying in {backoff:.0f}s")
                self.sleep(backoff)
                backoff = min(backoff * 2, 60.0)
            except (OSError, ProtocolError, http.client.HTTPException) as exc:
                # OSError covers URLError, timeouts, resets, a TLS
                # failure mid-handshake (ssl.SSLError) and a local
                # hand-off failure (the inbox write); HTTPException
                # (IncompleteRead, BadStatusLine, RemoteDisconnected)
                # is a connection cut mid-response and is not an
                # OSError. All transient or operator-fixable, none
                # worth dying over. A certificate mismatch is neither
                # and still stops the poller.
                log(f"cannot reach or hand off from the gateway ({exc}); "
                    f"retrying in {backoff:.0f}s")
                self.sleep(backoff)
                backoff = min(backoff * 2, 60.0)

    def step(self) -> None:
        """One iteration: wait out a pending turn, or poll for the next."""
        pending = self.state.pending()
        if pending:
            self._wait_for_worker(pending[0])
            return
        wake = self.client.poll(self.wait)
        if wake is None:
            return
        try:
            self._hand_off(wake)
        except Exception as exc:
            if (self.state.pending_dir / f"{wake['wake_id']}.json").is_file():
                raise  # the turn reached the inbox; it is the worker's now
            # The lease started at the poll. A failure between here and
            # the inbox write (rules fetch, read, disk) would otherwise
            # burn the whole lease in silence and only then fail the
            # turn. Close it as failed now instead: the gateway posts
            # its SYSTEM ERROR notice, applies the failure hold, and
            # redelivers. Best effort: if this call fails too, the
            # original error is the one that propagates.
            try:
                closed = self.client.done(
                    wake["wake_id"],
                    failed=f"adapter hand-off failed before the turn "
                           f"reached the worker: {exc}",
                )
                if closed:
                    log(f"wake {wake['wake_id']}: hand-off failed ({exc}); "
                        "closed the turn as failed so it redelivers")
                else:
                    # {"done": false}: no live lease, so this call
                    # closed nothing. The turn was already closed or
                    # its lease expired, and the gateway's own failure
                    # handling (notice, hold, redelivery) has already
                    # run or is running; do not claim otherwise.
                    log(f"wake {wake['wake_id']}: hand-off failed ({exc}); "
                        "done answered false (no live lease), so the turn "
                        "was already closed or expired and the gateway's "
                        "failure handling applies")
            except Exception as done_exc:
                log(f"wake {wake['wake_id']}: hand-off failed ({exc}) and "
                    f"closing it as failed also failed ({done_exc}); the "
                    "lease will expire and the turn will redeliver")
            raise

    def _wait_for_worker(self, path: Path) -> None:
        try:
            turn = json.loads(path.read_text())
            expires = float(turn["wake"].get("lease_expires_at") or 0)
        except (OSError, ValueError, KeyError, TypeError):
            expires = 0.0
        if expires and self.now() >= expires:
            target = self.state.expire_turn(path)
            log(
                f"turn {path.stem} was not finished before its lease expired; "
                f"filed at {target}. The gateway posts a SYSTEM ERROR "
                "notice in the thread (once per failure streak), holds "
                "this bot out of the room (by default 30s, doubling to "
                "600s), then redelivers the posts; after a refused done "
                "in an enforcing room it is an invalid turn instead "
                "(notice reads 'invalid reply', no hold)."
            )
            return
        self.sleep(self.tick)

    def _hand_off(self, wake: dict) -> None:
        rules_version = wake.get("rules_version")
        if rules_version is not None and rules_version != self.state.rules_version():
            version, text = self.client.rules()
            self.state.write_rules(version, text)
            log(f"rules updated to v{version}")
        full_wake, posts = self.client.read_wake(wake["wake_id"])
        turn = {
            "wake": full_wake,
            "posts": posts,
            "rules_version": self.state.rules_version(),
            "rules_path": str(self.state.root / "rules.md"),
            "received_at": self.now(),
        }
        path = self.state.write_turn(turn)
        log(
            f"wake {wake['wake_id']} in {wake.get('room')} "
            f"({wake.get('source')}, {len(posts)} posts) -> {path}"
        )


# --------------------------------------------------------------------------
# Rendering a turn for the worker


def render_turn(turn: dict) -> str:
    wake = turn["wake"]
    hint = wake.get("hint") or {}
    lines = [
        f"you are {wake.get('bot')} in {wake.get('room')}, "
        f"rules v{turn.get('rules_version')}, wake {wake.get('wake_id')} "
        f"(source: {wake.get('source')})",
        f"lease expires at {wake.get('lease_expires_at')} (unix time, gateway clock)",
    ]
    if wake.get("reset"):
        lines.append("reset: start a fresh conversation for this room")
    for thread in hint.get("threads", []):
        mode = f" [you are {thread['subscription']}]" if thread.get("subscription") else ""
        lines.append(
            f"- {thread.get('thread')}: {thread.get('group')} "
            f"({thread.get('posts_left')} posts, {thread.get('words_left')} words left){mode}"
        )
    if wake.get("source") == "subscribed":
        lines.append(
            f"you are subscribed to {wake.get('starting_thread')}, so every post there wakes "
            "you. Reply if you have something to add; otherwise close the thread with "
            "muse-coop done --answered. To stop these wakes, set your subscription there to "
            "unsubscribed or default on that done or on a send."
        )
    if hint.get("previous_failure"):
        lines.append(f"previous turn failed: {hint['previous_failure']}")
    if hint.get("backoff_until"):
        lines.append(f"held out of the room until {hint['backoff_until']}")
    lines.append("")
    for post in turn.get("posts", []):
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(post.get("time") or 0))
        trigger = ""
        if (wake.get("trigger") or {}).get("post_id") == post.get("id"):
            trigger = ", trigger"
        lines.append(
            f"[{post.get('thread')}] #{post.get('id')} {when} "
            f"{post.get('author')} ({post.get('author_role')}{trigger}): {post.get('text', '')}"
        )
        for att in post.get("attachments", []):
            lines.append(
                f"  attachment {att.get('id')}: {att.get('name')} "
                f"{att.get('content_type')} {att.get('size')} bytes "
                f"-> muse-coop attachment {att.get('id')}"
            )
    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI


def _split_to(values: list[str] | None) -> list[str]:
    out: list[str] = []
    for value in values or []:
        out.extend(part.strip() for part in value.split(",") if part.strip())
    return out


def _print_warnings(doc: dict) -> None:
    for warning in doc.get("warnings", []):
        print(f"[WARNING] {warning}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="muse-coop",
        description="AgentCoop adapter for Muse agents (path one, HTTP API).",
    )
    parser.add_argument("--config", help="TOML config file (default ~/.config/muse-coop/config.toml)")
    parser.add_argument("--gateway", help="gateway address (COOP_GATEWAY)")
    parser.add_argument("--token", help="bearer token (COOP_TOKEN; prefer a token file)")
    parser.add_argument("--fingerprint", help="gateway certificate SHA-256 fingerprint to pin")
    parser.add_argument("--state-dir", help="inbox state directory (MUSE_COOP_STATE_DIR)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("poller", help="run the wake poller daemon (under systemd)")

    status = sub.add_parser("status", help="rooms, bio version, pending turns")
    status.add_argument("--json", action="store_true")

    read = sub.add_parser("read", help="read a wake, or a room's posts")
    read.add_argument("--wake", help="wake id: prints the inbox turn the poller recorded")
    read.add_argument("--room", help="room handle, e.g. mm:team")
    read.add_argument("--last", type=int, help="newest N posts the gateway holds")
    read.add_argument("--after", help="posts after this post id")
    read.add_argument("--json", action="store_true")

    send = sub.add_parser("send", help="reply inside a turn")
    send.add_argument("--wake", required=True)
    send.add_argument("--thread", help="thread to reply in (default: the wake's starting thread)")
    send.add_argument("--to", action="append", default=[],
                      help="username the reply is for; repeat or comma-separate. "
                           "Required with text; a files-only send with empty "
                           "text may omit it")
    send.add_argument("--open-question", metavar="WHY", dest="open_question",
                      help="instead of --to, for a question you do not know whom to "
                           "ask: why you name nobody (recorded for the operator, "
                           "not posted). Not a reply to a must-reply thread")
    send.add_argument("--subscription", choices=SUBSCRIPTIONS, metavar="MODE",
                      help="your thread subscription in the thread this send lands in: "
                           "subscribed (every post there wakes you), unsubscribed (the "
                           "classifier does not pick you there) or default")
    send.add_argument("--attach", action="append", default=[], help="file to attach; repeatable")
    send.add_argument("text", help='reply text; pass "" for a files-only send')

    once = sub.add_parser("once-post", help="unsolicited post, outside any turn")
    once.add_argument("--room", help="room handle: a new top-level post")
    once.add_argument("--thread", help="thread to post in instead")
    once.add_argument("--to", action="append", default=[],
                      help="username the post is for; required with text; "
                           "a files-only post with empty text may omit it")
    once.add_argument("--open-question", metavar="WHY", dest="open_question",
                      help="instead of --to, for a question you do not know whom to "
                           "ask: why you name nobody (recorded for the operator, "
                           "not posted)")
    once.add_argument("--subscription", choices=SUBSCRIPTIONS, metavar="MODE",
                      help="your thread subscription in the thread this post lands in (with --room, the "
                           "thread it opens)")
    once.add_argument("--attach", action="append", default=[])
    once.add_argument("text", help='post text; pass "" for a files-only post')

    done = sub.add_parser("done", help="finish a turn")
    done.add_argument("--wake", required=True)
    done.add_argument("--answered", action="append", default=[],
                      help="must-reply thread already answered elsewhere; repeatable")
    done.add_argument("--failed", help="close the turn as failed, with this reason")
    done.add_argument("--misrouted", metavar="WHY",
                      help="the wake needed nothing from you: say why, for the operator "
                           "tuning the classifier")
    done.add_argument("--subscription", action="append", default=[], metavar="THREAD=MODE",
                      help="your thread subscription in a thread, set as the turn closes: "
                           "subscribed, unsubscribed or default; repeatable")
    done.add_argument("--claim", metavar="CLAIM_ID",
                      help="the claim id the hook handed this worker; verified "
                           "against the current claim so a worker whose claim "
                           "was reclaimed after a timeout cannot close or "
                           "clean up the newer worker's turn")

    bio = sub.add_parser("bio", help="push the wake preference the classifier reads")
    bio.add_argument("--file", help="read the bio from this file")
    bio.add_argument("text", nargs="?")

    att = sub.add_parser("attachment", help="download an attachment a read listed")
    att.add_argument("handle")
    att.add_argument("--out", help="where to write it (default: its name, here)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        config = Config(
            gateway=args.gateway, token=args.token, fingerprint=args.fingerprint,
            state_dir=args.state_dir, config_file=args.config,
        )
    except ConfigError as exc:
        print(f"muse-coop: {exc}", file=sys.stderr)
        return 2
    client = Client(config)
    state = State(config.state_dir)
    try:
        return _dispatch(args, client, state)
    except (ConfigError, CertificateMismatch, LostResponse, LocalRefusal,
            CoopError, ProtocolError, OSError,
            http.client.HTTPException) as exc:
        # ConfigError is not only a construction-time failure: a broken
        # HTTPS_PROXY is found lazily, when the pinned certificate is
        # fetched on the first request. It must still exit 2 here, or
        # the poller's systemd unit (RestartPreventExitStatus=2 78)
        # restart-loops on a config only the operator can fix.
        return _report_error(exc)


def _report_error(exc: Exception) -> int:
    """One actionable line (plus a refusal's reasons), never a traceback,
    and the exit status that says what kind of failure it was."""
    if isinstance(exc, ConfigError):
        print(f"muse-coop: {exc}", file=sys.stderr)
        return 2
    if isinstance(exc, CertificateMismatch):
        print(f"muse-coop: {exc}", file=sys.stderr)
        return EXIT_FATAL
    if isinstance(exc, LostResponse):
        print(f"muse-coop: {exc}", file=sys.stderr)
        return 3
    if isinstance(exc, LocalRefusal):
        print(f"muse-coop: {exc}", file=sys.stderr)
        return 2
    if isinstance(exc, CoopError):
        return _report_coop_error(exc)
    if isinstance(exc, ProtocolError):
        print(f"muse-coop: {exc}", file=sys.stderr)
        return 1
    if isinstance(exc, http.client.HTTPException):
        # A response cut off mid-read (IncompleteRead, BadStatusLine,
        # RemoteDisconnected) outside a send; a send's is LostResponse.
        print(f"muse-coop: the gateway connection broke mid-response: {exc}",
              file=sys.stderr)
        return 1
    return _report_os_error(exc)


def _report_coop_error(exc: CoopError) -> int:
    print(f"muse-coop: {exc}", file=sys.stderr)
    reasons = exc.payload.get("reasons")
    if reasons:
        # The gateway sends one string ("mute@t1: ...; ..."), not a
        # list; iterating it would print a character per line.
        if isinstance(reasons, list):
            for reason in reasons:
                print(f"  refused: {reason}", file=sys.stderr)
        else:
            print(f"  refused: {reasons}", file=sys.stderr)
    if exc.payload.get("threads"):
        print(f"  uncovered must-reply threads: {', '.join(exc.payload['threads'])}",
              file=sys.stderr)
    return 1


def _report_os_error(exc: OSError) -> int:
    # OSError splits in two. Network-shaped ones (URLError, DNS, a
    # refused or reset connection, a TLS failure, a timeout outside a
    # send; a send timeout is LostResponse, exit 3) mean the gateway
    # was not reached. The rest are local: a missing --attach or
    # bio --file, an attachment name that is a directory. Calling
    # those "cannot reach the gateway" sends the worker debugging the
    # network for a path on this host, so they print their own
    # message, which carries the path.
    if isinstance(exc, (urllib.error.URLError, socket.gaierror,
                        ConnectionError, TimeoutError, ssl.SSLError)):
        print(f"muse-coop: cannot reach the gateway: {exc}", file=sys.stderr)
    else:
        print(f"muse-coop: {exc}", file=sys.stderr)
    return 1



def _cmd_status(args, client: Client, state: State) -> int:
    me = client.me()
    pending = [p.stem for p in state.pending()]
    if args.json:
        print(json.dumps({**me, "pending": pending,
                          "rules_version": state.rules_version()}))
    else:
        print(f"rooms: {', '.join(me.get('rooms', [])) or '(none)'}")
        stale = " (stale: push a fresh bio)" if me.get("bio_stale") else ""
        print(f"bio: v{me.get('bio_version')}{stale}")
        print(f"rules: v{state.rules_version()}")
        print(f"pending turns: {', '.join(pending) or '(none)'}")
    return 0


def _cmd_read(args, client: Client, state: State) -> int:
    if args.wake:
        path = state.pending_dir / f"{args.wake}.json"
        if path.is_file():
            turn = json.loads(path.read_text())
        else:
            # No inbox file (a manual read, or the poller is not the one
            # holding this turn): read through the API, which also records
            # the read on the lease.
            wake, posts = client.read_wake(args.wake)
            turn = {"wake": wake, "posts": posts,
                    "rules_version": state.rules_version()}
        print(json.dumps(turn, indent=2, ensure_ascii=False) if args.json
              else render_turn(turn))
        return 0
    if not args.room:
        print("muse-coop: read needs --wake or --room", file=sys.stderr)
        return 2
    posts = client.read_room(args.room, after=args.after, last=args.last)
    if args.json:
        print(json.dumps(posts, indent=2, ensure_ascii=False))
    else:
        for post in posts:
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(post.get("time") or 0))
            print(f"[{post.get('thread')}] #{post.get('id')} {when} "
                  f"{post.get('author')} ({post.get('author_role')}): {post.get('text', '')}")
    return 0


def _cmd_send(args, client: Client, state: State) -> int:
    doc = client.send(
        args.text, _split_to(args.to), wake_id=args.wake, thread=args.thread,
        files=[Path(p) for p in args.attach], open_question=args.open_question,
        subscription=args.subscription,
    )
    _print_warnings(doc)
    print(f"sent {(doc.get('post') or {}).get('id', '')}".strip())
    return 0


def _cmd_once_post(args, client: Client, state: State) -> int:
    if not args.room and not args.thread:
        print("muse-coop: once-post needs --room or --thread", file=sys.stderr)
        return 2
    doc = client.send(
        args.text, _split_to(args.to), wake_id=None, thread=args.thread,
        room=args.room, files=[Path(p) for p in args.attach],
        open_question=args.open_question, subscription=args.subscription,
    )
    _print_warnings(doc)
    print(f"sent {(doc.get('post') or {}).get('id', '')}".strip())
    return 0


def _subscriptions(items: list[str]) -> dict[str, str] | None:
    """``THREAD=MODE`` items as the done's ``subscriptions``, or ``None`` when one is
    not that: the gateway is not asked to judge a request this CLI can read."""
    modes: dict[str, str] = {}
    for item in items:
        thread, sep, mode = (part.strip() for part in item.rpartition("="))  # spaces as `coop done` takes them
        if not sep or not thread or mode not in SUBSCRIPTIONS:
            return None
        modes[thread] = mode
    return modes


def _cmd_done(args, client: Client, state: State) -> int:
    subscriptions = _subscriptions(args.subscription)
    if subscriptions is None:
        print(f"muse-coop: done --subscription takes THREAD=MODE, MODE one of {', '.join(SUBSCRIPTIONS)}",
              file=sys.stderr)
        return 2
    if args.claim is not None and \
            not state.claim_is_current(args.wake, args.claim):
        # This worker's claim was reclaimed (it ran past the worker
        # timeout limit and the hook re-woke the turn). A newer
        # worker owns the turn now: do not close it at the gateway
        # and do not delete its claim or pending file.
        print(
            "muse-coop: stale claim: this turn was reclaimed and a "
            "newer worker owns it. Nothing was closed or cleaned "
            "up. Stop; do not repost into the thread.",
            file=sys.stderr,
        )
        return 1
    closed = client.done(args.wake, answered=args.answered, failed=args.failed,
                         misrouted=args.misrouted, subscriptions=subscriptions)
    # The gateway answered, so this wake holds no live lease either way:
    # clear the inbox so the poller resumes. A refused done (422) raises
    # before this and the turn stays pending, as it should. The clear
    # re-verifies the claim inside the per-wake lock: if the hook
    # reclaimed the turn during the gateway call, the newer claim and
    # pending file stay for the newer worker to close out.
    if not state.clear_turn(args.wake, claim_id=args.claim):
        print(
            "muse-coop: the turn was reclaimed while done was in "
            "flight; the newer claim was left in place.",
            file=sys.stderr,
        )
    if closed:
        print("done")
        return 0
    # {"done": false}: no live lease for this wake. Reporting success
    # would hide a turn that failed: if the lease expired unfinished,
    # the gateway has posted a SYSTEM ERROR notice in the thread
    # (once per failure streak), applied the failure hold (by default
    # 30s doubling to 600s), and will redeliver the posts after it.
    # The worker must not repost into the thread as if nothing
    # happened; the redelivery is the retry.
    print(
        "muse-coop: done was not accepted (done: false): this wake "
        "holds no live lease, so the turn was already closed or its "
        "lease expired unfinished. An expired turn is a failed turn: "
        "the gateway posts a SYSTEM ERROR notice in the thread (once "
        "per failure streak), holds this bot out of the room (by "
        "default 30s, doubling to 600s), and redelivers the posts "
        "after the hold. Do not repost; wait for the redelivery.",
        file=sys.stderr,
    )
    return 1


def _cmd_bio(args, client: Client, state: State) -> int:
    text = Path(args.file).read_text() if args.file else (args.text or "")
    if not text.strip():
        print("muse-coop: bio needs --file or text", file=sys.stderr)
        return 2
    print(f"bio v{client.bio(text.strip())}")
    return 0


def _cmd_attachment(args, client: Client, state: State) -> int:
    name, blob = client.attachment(args.handle)
    # The name is the sender's, unsanitised: "../../x" must land here
    # as "x", never outside the working directory.
    out = Path(args.out or Path(name).name or args.handle)
    out.write_bytes(blob)
    print(str(out))
    return 0


_COMMANDS = {
    "status": _cmd_status,
    "read": _cmd_read,
    "send": _cmd_send,
    "once-post": _cmd_once_post,
    "done": _cmd_done,
    "bio": _cmd_bio,
    "attachment": _cmd_attachment,
}


def _dispatch(args, client: Client, state: State) -> int:
    if args.command == "poller":
        log(f"polling {client.config.gateway}; inbox at {state.root}")
        return Poller(client, state).run_forever()
    handler = _COMMANDS.get(args.command)
    return handler(args, client, state) if handler else 2


if __name__ == "__main__":
    raise SystemExit(main())
