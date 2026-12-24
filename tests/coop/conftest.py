from __future__ import annotations

import shutil
import subprocess
from dataclasses import replace

import pytest

from coop.agent.client import HttpDoorbell
from coop.room.clock import AsyncioClock

from .helpers import FAST, Doorbell, Sandbox


@pytest.fixture(scope="session")
def cert(tmp_path_factory):
    """A self-signed certificate made by openssl, so a fingerprint test compares
    against openssl's own output rather than a value this code produced, and a TLS
    test talks to a listener that is what a lab's self-signed server is."""
    if shutil.which("openssl") is None:
        pytest.skip("openssl generates the test certificate")
    where = tmp_path_factory.mktemp("tls")
    cert, key = where / "cert.pem", where / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=coop-test",
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
    return cert, key


@pytest.fixture(params=[30])
async def served(request):
    """A doorbell on a real port; the lease is the test's. 30 s unless the test is the
    lease ending a command: the runner stops a command a second before its lease, and a
    fake is one to four interpreters, which a loaded runner does not start in a second.
    A long lease costs a passing test nothing: it is only waited out when it ends a command."""
    sb = Sandbox(clock=AsyncioClock(), attach_agent=False, params=replace(FAST, lease_seconds=request.param))
    async with Doorbell(sb.gateway, {"tok-a": "a"}, cancel_handlers=False) as server:
        url = f"http://{server.server.host}:{server.server.port}"
        async with HttpDoorbell(url, "tok-a") as doorbell:
            yield sb, doorbell, url
