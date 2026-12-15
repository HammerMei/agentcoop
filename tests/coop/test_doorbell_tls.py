"""The doorbell over TLS with a pinned certificate (design §3.2): the client trusts the
fingerprint it was given and nothing else."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from coop.agent.cli import run
from coop.agent.client import HttpDoorbell
from coop.config import Listen
from coop.doorbell.tls import server_context
from coop.errors import CertificateMismatch
from coop.fingerprint import fingerprint, fingerprint_of_file, same_fingerprint
from coop.room.clock import AsyncioClock

from .helpers import FAST, Doorbell, Sandbox

TOKENS = {"tok-a": "a"}
pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl generates the test certificate")


@pytest.fixture
async def tls_doorbell(cert):
    sb = Sandbox(clock=AsyncioClock(), attach_agent=False, params=FAST)
    async with Doorbell(sb.gateway, TOKENS, tls=server_context(*cert)) as doorbell:
        doorbell.sb, doorbell.cert = sb, cert[0]
        yield doorbell


def test_the_fingerprint_matches_openssls_and_compares_loosely(cert):
    found = fingerprint_of_file(cert[0])
    shown = subprocess.run(["openssl", "x509", "-in", str(cert[0]), "-noout", "-fingerprint", "-sha256"],
                           check=True, capture_output=True, text=True).stdout
    assert found == shown.strip().split("=", 1)[1]
    assert same_fingerprint(found, found.lower().replace(":", " ").strip())
    # flip the first byte to one it is not: a fingerprint that starts with 00 is
    # one certificate in 256, and "00" + the rest would then be the same string
    other = ("01" if found.startswith("00") else "00") + found[2:]
    assert not same_fingerprint(found, other)
    # the shapes ``load_cert_chain`` serves: text before the block (``openssl x509
    # -text``), the key behind it, a chain behind the leaf — the leaf's fingerprint, each
    leaf, key = cert[0].read_text(), cert[1].read_text()
    for text in ("Certificate:\n    Data:\n" + leaf, leaf + key, leaf + leaf.replace("MII", "MIJ", 1)):
        assert fingerprint(text) == found
    with pytest.raises(ValueError, match="no -----BEGIN CERTIFICATE"):
        fingerprint(key)


async def test_the_certificate_preflight_is_bounded_by_the_timeout(monkeypatch):
    import ssl

    seen = {}

    def fake_get(addr, timeout=None):
        seen["timeout"] = timeout
        raise OSError("stalled")

    monkeypatch.setattr(ssl, "get_server_certificate", fake_get)
    async with HttpDoorbell("https://10.0.0.5:7474", "t", fingerprint="00", timeout=7) as client:
        with pytest.raises(OSError):
            await client.bio("x")
    assert seen["timeout"] == 7


async def test_a_pinned_client_talks_to_the_gateway_over_tls(tls_doorbell):
    assert tls_doorbell.url.startswith("https://")
    async with HttpDoorbell(tls_doorbell.url, "tok-a", fingerprint=fingerprint_of_file(tls_doorbell.cert)) as client:
        assert await client.bio("over tls") == 1


async def test_a_client_without_the_pin_refuses_the_self_signed_certificate(tls_doorbell):
    async with HttpDoorbell(tls_doorbell.url, "tok-a") as client:
        with pytest.raises(Exception, match="CERTIFICATE_VERIFY_FAILED|certificate verify failed"):
            await client.bio("x")


async def test_a_wrong_fingerprint_is_refused_before_any_request(tls_doorbell):
    wrong = "00:" * 31 + "00"
    async with HttpDoorbell(tls_doorbell.url, "tok-a", fingerprint=wrong) as client:
        with pytest.raises(CertificateMismatch, match="not the pinned"):
            await client.bio("x")
    assert tls_doorbell.sb.gateway.agents["a"].bio_version == 0
    assert await run(["--gateway", tls_doorbell.url, "--token", "tok-a", "--fingerprint", wrong,
                      "read", "--room", "team"]) == 1


def test_a_plain_listener_off_loopback_is_the_gateways_to_say():
    assert Listen("0.0.0.0:7474").plain_off_loopback and Listen("10.0.0.5:7474").plain_off_loopback
    assert Listen("lab.example:7474").plain_off_loopback and Listen("[::]:7474").plain_off_loopback
    for loopback in ("127.0.0.1:7474", "127.0.0.2:7474", "localhost:7474", "LOCALHOST:7474", "[::1]:7474",
                     "[::ffff:127.0.0.1]:7474"):
        assert not Listen(loopback).plain_off_loopback, loopback
    assert not Listen("0.0.0.0:7474", (Path("c"), Path("k"))).plain_off_loopback


async def test_a_gateway_that_is_down_is_an_error_line_not_a_traceback(capsys):
    assert await run(["--gateway", "http://127.0.0.1:1", "--token", "t", "read", "--room", "team"]) == 1
    assert capsys.readouterr().err.splitlines()[-1].startswith("[ERROR]")
