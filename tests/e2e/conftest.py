"""pytest fixtures for the E2E tests: real Mattermost and Rocket.Chat servers.

Session-scoped, to stay under Rocket.Chat's login rate limit and to avoid
re-bootstrapping per test:
    rc_setup        — runs setup.py; verifies RC is reachable
    mm_setup        — runs mm_setup.py; verifies Mattermost is reachable
    test_client     — RCClient logged in as test_user
    admin_client    — RCClient logged in as admin
    mm_test_client  — MMClient logged in as the human test user
    mm_admin_client — MMClient logged in as the system admin
    mm_bot_client   — MMClient logged in as the bot (see its docstring for why)

The tests run the daemon in the test process (``coop.service.Service``) against these
servers, so there is no container of ours to wait for.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest

# Allow importing rc_client and setup from the same e2e directory
sys.path.insert(0, str(Path(__file__).parent))
import mm_setup as _mm
from mm_client import MMClient
from rc_client import RCClient
from setup import RC_URL
from setup import setup as _run_setup


@pytest.fixture(scope="session")
def rc_setup() -> dict[str, Any]:
    """Run E2E setup and return config dict.

    Expects RC to already be running (started by Makefile / CI).
    If RC is not reachable, the fixture fails with a clear message.
    """
    rc_url = os.environ.get("E2E_RC_URL", RC_URL)
    try:
        return _run_setup(rc_url)
    except RuntimeError as exc:
        pytest.fail(
            f"E2E setup failed — is RC running?\n"
            f"  Start with: make e2e-up\n"
            f"  Error: {exc}"
        )



@pytest.fixture(scope="session")
def mm_setup() -> dict[str, Any]:
    """Bootstrap Mattermost and return the config dict.

    Expects the container to already be running (started by Makefile / CI).
    Re-running is harmless: `mm_setup.setup()` is idempotent.
    """
    mm_url = os.environ.get("E2E_MM_URL", _mm.MM_URL)
    try:
        return _mm.setup(mm_url)
    except Exception as exc:
        pytest.fail(
            f"Mattermost E2E setup failed — is Mattermost running?\n"
            f"  Start with: make e2e-up\n"
            f"  Error: {type(exc).__name__}: {exc}"
        )



@pytest.fixture(scope="session")
def mm_test_client(mm_setup: dict[str, Any]) -> MMClient:
    """MM client logged in as the human test user."""
    c = MMClient(mm_setup["mm_url"])
    try:
        c.login(mm_setup["test_user_username"], mm_setup["test_user_password"])
    except Exception:
        # login() issues a POST, so the connection pool is live by the
        # time any of its failure points can fire — and a generator that
        # raises before `yield` never runs its teardown. Reachable on a
        # warm platform volume where the account exists with a different
        # password, which is exactly when a leaked socket is least
        # welcome.
        c.close()
        raise
    try:
        yield c
    finally:
        c.close()



@pytest.fixture(scope="session")
def mm_admin_client(mm_setup: dict[str, Any]) -> MMClient:
    """MM client logged in as the system admin.

    Membership questions need this one: a non-member cannot read even its own
    membership row (403), so establishing that the bot is NOT in a channel
    requires admin eyes — see MMClient.is_channel_member.
    """
    c = MMClient(mm_setup["mm_url"])
    try:
        c.login(mm_setup["admin_username"], mm_setup["admin_password"])
    except Exception:
        # login() issues a POST, so the connection pool is live by the
        # time any of its failure points can fire — and a generator that
        # raises before `yield` never runs its teardown. Reachable on a
        # warm platform volume where the account exists with a different
        # password, which is exactly when a leaked socket is least
        # welcome.
        c.close()
        raise
    try:
        yield c
    finally:
        c.close()



@pytest.fixture(scope="session")
def mm_bot_client(mm_setup: dict[str, Any]) -> MMClient:
    """MM client logged in AS THE BOT — a second session for the same account
    the connector uses.

    A test logging in as the bot is unusual enough to justify: design §6.2
    insists that readability be established with the *probe's own* token,
    because an admin-token read proves nothing about what the bot can see, and
    "no event" would then be indistinguishable from "no access". This is the
    only way to ask that question.

    Safe to do concurrently with the connector, and verified against the live
    server rather than assumed: Mattermost keeps concurrent sessions per
    account (§6.3 observed a DM delivered to two sockets of one account), and
    this client opens no websocket, so it consumes no events the connector
    needs.
    """
    c = MMClient(mm_setup["mm_url"])
    try:
        c.login(mm_setup["bot_username"], mm_setup["bot_password"])
    except Exception:
        # login() issues a POST, so the connection pool is live by the
        # time any of its failure points can fire — and a generator that
        # raises before `yield` never runs its teardown. Reachable on a
        # warm platform volume where the account exists with a different
        # password, which is exactly when a leaked socket is least
        # welcome.
        c.close()
        raise
    try:
        yield c
    finally:
        c.close()



@pytest.fixture(scope="session")
def test_client(rc_setup: dict[str, Any]) -> RCClient:
    """RC client logged in as test_user.

    Session-scoped to avoid RC's login rate limit (429) when running many tests.
    The httpx.Client maintains a persistent connection pool for the session.
    """
    c = RCClient(rc_setup["rc_url"])
    c.login(rc_setup["test_user_username"], rc_setup["test_user_password"])
    yield c
    c.close()



@pytest.fixture(scope="session")
def admin_client(rc_setup: dict[str, Any]) -> RCClient:
    """RC client logged in as admin.

    Session-scoped to avoid RC's login rate limit (429).
    """
    c = RCClient(rc_setup["rc_url"])
    c.login(rc_setup["admin_username"], rc_setup["admin_password"])
    yield c
    c.close()
