"""The coop daemon against the docker Rocket.Chat (8.5.1): a human mentions the bot,
a fake agent reached over the doorbell reads the wake, replies in the trigger's
thread, and the reply lands in Rocket.Chat; a send with a file; a DM opened and
typed into at once. The daemon runs in this process, listening on a loopback port;
the Rocket.Chat side is the e2e compose stack (``make e2e-up``). The three cases are
``test_coop_mm``'s, on the other platform; the file case connects with a personal
access token, the others with the password.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(__file__))

from rc_client import RCClient  # noqa: E402

from coop.agent.client import HttpDoorbell  # noqa: E402
from coop.config import load  # noqa: E402
from coop.daemon import make_connector  # noqa: E402
from coop.room.model import Reply, Upload  # noqa: E402
from coop.service import Service  # noqa: E402

pytestmark = pytest.mark.e2e


def _config(tmp_path: Path, rc: dict, secret: str, credential: str = "password_file") -> Path:
    (tmp_path / "bot.secret").write_text(secret + "\n")
    (tmp_path / "agent.token").write_text("e2e-agent-token\n")
    text = f"""
servers:
  lab:
    type: rocketchat
    url: {rc["rc_url"]}
    owners: [{rc["test_user_username"]}]
    bots:
      bot: {{username: {rc["bot_username"]}, {credential}: bot.secret}}
agents:
  bot: {{type: remote, token_file: agent.token}}
gateway:
  listen: 127.0.0.1:0
rooms:
  "lab:{rc["claude_channel"]}":
    agents: [bot]
    classifier_enabled: false
    sweep_interval_seconds: 0
    catch_up_idle_seconds: 0
    lease_seconds: 120
"""
    path = tmp_path / "config.yaml"
    path.write_text(text)
    return path


@pytest.fixture
def rc_bot_client(rc_setup: dict) -> RCClient:
    """A session as the bot: the account the connector uses, for the personal access
    token the file case connects with."""
    c = RCClient(rc_setup["rc_url"]).login(rc_setup["bot_username"], rc_setup["bot_password"])
    yield c
    c.close()


def _channel_id(client: RCClient, name: str) -> str:
    channel = client.get_channel(name)
    assert channel is not None, name
    return channel["_id"]


async def test_a_mention_wakes_the_agent_over_the_doorbell_and_its_reply_threads_under_the_trigger(
    rc_setup, test_client: RCClient, tmp_path
):
    config = load(_config(tmp_path, rc_setup, rc_setup["bot_password"]))
    service = Service(config, tmp_path / "state", make_connector)
    await service.start()
    try:
        assert f"lab:{rc_setup['claude_channel']}" in service.rooms, service.notes
        room_id = _channel_id(test_client, rc_setup["claude_channel"])
        marker = f"coop e2e {int(time.time())}"
        async with HttpDoorbell(f"http://{service.listening[0]}:{service.listening[1]}", "e2e-agent-token") as agent:
            poll = asyncio.create_task(agent.poll(wait=20))
            await asyncio.sleep(0.5)
            trigger = test_client.post_message(room_id, f"@{rc_setup['bot_username']} {marker}")
            wake = await asyncio.wait_for(poll, 30)
            assert wake is not None and wake.trigger.post_id == trigger["_id"]
            assert wake.trigger.author == rc_setup["test_user_username"] and wake.trigger.author_role == "owner"
            assert wake.starting_thread == trigger["_id"]  # a top-level message is its own thread
            _, posts = await agent.read(wake.wake_id)
            assert [p.id for p in posts][-1] == trigger["_id"]
            assert posts[-1].text == f"@{rc_setup['bot_username']} {marker}"  # delivered as written
            reply = await agent.send(Reply(thread=None, to=[rc_setup["test_user_username"]],
                                           text=f"got it {marker}", wake_id=wake.wake_id))
            assert reply is not None
            assert await agent.done(wake.wake_id)
        found = test_client.poll_for_message(room_id, 0, lambda m: f"got it {marker}" in m.get("msg", ""), timeout=20,
                                             threads=True)  # the reply is in the thread, which the endpoint hides by default
        assert found["u"]["username"] == rc_setup["bot_username"]
        assert found["tmid"] == trigger["_id"], "the wake's reply goes to the trigger's thread"
        await asyncio.sleep(1.0)
        assert service.gateway.poll("bot") is None  # the echo of the bot's own post wakes nobody
        assert (tmp_path / "state" / "lab" / f"{room_id}.json").exists()
    finally:
        await service.stop()


async def test_a_send_with_a_file_uploads_it_to_rocketchat_and_a_read_fetches_it_back(
    rc_setup, test_client: RCClient, rc_bot_client: RCClient, tmp_path
):
    """``rooms.media`` + ``rooms.mediaConfirm`` against the real server (one message per
    file, the text on the first), then the streamed ``/file-upload/<id>/<name>``
    through the handle a read printed (design §3.3). The bot connects with a personal
    access token made for the test and removed after it."""
    second_factor = {"x-2fa-code": hashlib.sha256(rc_setup["bot_password"].encode()).hexdigest(), "x-2fa-method": "password"}
    made = rc_bot_client._client.post("/api/v1/users.generatePersonalAccessToken",
                                      json={"tokenName": "coop-e2e", "bypassTwoFactor": True}, headers=second_factor)
    made.raise_for_status()
    pat = made.json()["token"]
    config = load(_config(tmp_path, rc_setup, pat, credential="token_file"))
    service = Service(config, tmp_path / "state", make_connector)
    await service.start()
    try:
        room = f"lab:{rc_setup['claude_channel']}"
        assert room in service.rooms, service.notes
        room_id = _channel_id(test_client, rc_setup["claude_channel"])
        marker = f"coop e2e file {int(time.time())}"
        payload = (marker.encode() + b"\n") * 20_000  # a few hundred KB, streamed in chunks both ways
        async with HttpDoorbell(f"http://{service.listening[0]}:{service.listening[1]}", "e2e-agent-token") as agent:
            sent = await agent.send(Reply(thread=None, to=[rc_setup["test_user_username"]], text=marker,
                                          files=(Upload.of("notes.txt", payload, "text/plain"),
                                                 Upload.of("second.txt", b"second file", "text/plain"))), room=room)
            [found] = sent.post.attachments  # the first file's message is the post; the second is its own message
            assert (found.name, found.size) == ("notes.txt", len(payload)) and found.content_type.startswith("text/plain")
            assert found.id.startswith("a") and "-" in found.id  # the handle, never the platform's file id
            name, data = await agent.attachment(found.id)
            assert name == "notes.txt" and data == payload
            alone = await agent.send(Reply(thread=sent.post.thread, files=(Upload.of("alone.txt", b"no caption"),)),
                                     room=room)  # a file alone: an empty message with a file, which the server takes
            assert alone.post.text == "" and [a.name for a in alone.post.attachments] == ["alone.txt"]
            assert alone.post.thread == sent.post.thread
        posted = test_client.poll_for_message(room_id, 0, lambda m: marker in m.get("msg", ""), timeout=20)
        assert posted["u"]["username"] == rc_setup["bot_username"]
        assert [f["name"] for f in posted["files"]] == ["notes.txt"]
        second = test_client.poll_for_message(room_id, 0, lambda m: any(f.get("name") == "second.txt" for f in m.get("files", [])),
                                              timeout=20)
        assert second["msg"] == "" and second["_id"] != posted["_id"]
    finally:
        await service.stop()
        rc_bot_client._client.post("/api/v1/users.removePersonalAccessToken", json={"tokenName": "coop-e2e"},
                                   headers=second_factor)


async def test_a_person_who_opens_a_dm_with_the_bot_and_types_at_once_is_answered(
    rc_setup, admin_client: RCClient, tmp_path
):
    """Runtime DM discovery: the join arrives as the bot's own ``subscriptions-changed``
    ``inserted`` (a direct room is created around the bot), the first message lands
    while the room opens, and a guest's DM post wakes the agent."""
    stamp = int(time.time())
    person_name = f"e2e_dm_{stamp}"
    admin_client.create_user(person_name, "e2e_dm_2024", f"{person_name}@e2e.local", "E2E DM Person")
    person_client = RCClient(rc_setup["rc_url"]).login(person_name, "e2e_dm_2024")
    text = _config(tmp_path, rc_setup, rc_setup["bot_password"]).read_text()
    (tmp_path / "config.yaml").write_text(text.replace(f'"lab:{rc_setup["claude_channel"]}":',
                                                       f'"lab:dm:{rc_setup["bot_username"]}:*":'))
    config = load(tmp_path / "config.yaml")
    service = Service(config, tmp_path / "state", make_connector)
    await service.start()
    try:
        handle = f"lab:dm:{rc_setup['bot_username']}:{person_name}"
        assert handle not in service.rooms
        async with HttpDoorbell(f"http://{service.listening[0]}:{service.listening[1]}", "e2e-agent-token") as agent:
            poll = asyncio.create_task(agent.poll(wait=20))
            await asyncio.sleep(0.5)
            dm = person_client.get_dm_room_id(rc_setup["bot_username"])
            first = person_client.post_message(dm, f"hi bot, new dm {stamp}")  # no pause: the open is still running
            wake = await asyncio.wait_for(poll, 30)
            assert wake is not None and wake.room == handle and wake.trigger.post_id == first["_id"]
            assert wake.trigger.author == person_name and wake.trigger.author_role == "guest"
            assert await agent.done(wake.wake_id)
        assert service.rooms[handle].core.hosted == [rc_setup["bot_username"]]
    finally:
        await service.stop()
        person_client.close()
