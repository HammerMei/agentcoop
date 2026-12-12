"""The configuration file (design §4): what it accepts, what it refuses and why, and
the roster a room rule gives each server."""

from pathlib import Path

import pytest
import yaml

from coop.config import ConfigError, load, parse, read_yaml
from coop.room.attachments import Limits

BASE = Path("/srv/coop")

FULL = """
servers:
  lab-mm:
    type: mattermost
    url: https://mm.example
    team: lab
    owners: [glin]
    guests: [pat]
    bots:
      laomei:  {username: laomei_bot, token_file: servers/lab-mm/laomei.token}
      wavebro: {username: wavebro_bot, token_file: /keys/wavebro.token, owners: [wave]}
      muse:    {username: muse_bot}
  lab-rc:
    type: rocketchat
    url: https://rc.example
    bots:
      laomei: {username: laomei, token_file: servers/lab-rc/laomei.token}
agents:
  laomei:  {type: remote, token_file: agents/laomei/token}
  wavebro: {type: remote, token_file: agents/wavebro/token, heartbeat: gateway, bio_source: pushed}
gateway:
  listen: 0.0.0.0:7474
  tls: {cert: gateway/cert.pem, key: gateway/key.pem}
rooms:
  "lab-mm:team":
    agents: [laomei, wavebro, muse]
    enforce: true
    rate_limit_posts: 3
  "lab-*:*":
    agents: [laomei]
"""


def parsed(text: str = FULL):
    return parse(yaml.safe_load(text), BASE)


def test_the_bio_age_limit_defaults_to_a_week_and_parses_under_gateway():
    assert parsed().gateway.bio_max_age_days == 7
    assert parsed("gateway: {bio_max_age_days: 30}").gateway.bio_max_age_days == 30
    assert parsed("gateway: {bio_max_age_days: null}").gateway.bio_max_age_days == 7  # null: the default, as tls and attachments


def test_the_attachment_limits_default_to_the_platforms_and_parse_under_gateway():
    assert parsed().gateway.attachments == Limits(max_size_mb=0, max_per_post=0, transfer_timeout_seconds=120)
    config = parsed("gateway: {attachments: {max_size_mb: 10.5, max_per_post: 3, transfer_timeout_seconds: 30}}")
    assert config.gateway.attachments == Limits(max_size_mb=10.5, max_per_post=3, transfer_timeout_seconds=30)
    assert config.gateway.attachments.max_bytes == int(10.5 * 1024 * 1024)


def test_the_full_document_parses_with_relative_paths_under_the_base():
    config = parsed()
    mm = config.servers["lab-mm"]
    assert mm.type == "mattermost" and mm.team == "lab" and mm.owners == {"glin"} and mm.guests == {"pat"}
    assert mm.bots["laomei"].token_file == BASE / "servers/lab-mm/laomei.token"
    assert mm.bots["wavebro"].token_file == Path("/keys/wavebro.token")
    assert mm.bots["wavebro"].owners == {"wave"} and mm.bots["laomei"].owners == {"glin"}  # server default
    assert not mm.bots["muse"].hosted and mm.bots["laomei"].hosted
    assert mm.bot_by_username("muse_bot").agent == "muse" and mm.bot_by_username("nobody") is None
    assert config.agents["laomei"].token_file == BASE / "agents/laomei/token"
    assert config.gateway.address == "0.0.0.0:7474"
    assert config.gateway.tls == (BASE / "gateway/cert.pem", BASE / "gateway/key.pem")
    assert config.rooms[0].params.enforce and config.rooms[0].params.rate_limit_posts == 3
    assert config.rooms[1].params.enforce is False  # the defaults otherwise


def test_the_first_matching_rule_wins_and_the_roster_is_per_server():
    config = parsed()
    assert config.rule_for("lab-mm:team").agents == ("laomei", "wavebro", "muse")
    assert config.rule_for("lab-mm:other").agents == ("laomei",)
    assert config.rule_for("lab-rc:general").agents == ("laomei",)
    assert config.rule_for("prod:team") is None
    roster = config.roster_for("lab-mm", config.rule_for("lab-mm:team"))
    assert roster.bots == ("laomei_bot", "wavebro_bot", "muse_bot")  # the platform's names, not the agents'
    assert roster.owners == {"laomei_bot": {"glin"}, "wavebro_bot": {"wave"}, "muse_bot": {"glin"}}
    assert roster.guests == {"pat"}
    assert roster.is_moderator("wave") and roster.label("laomei_bot", "wave") == "guest"
    assert roster.kind_of("muse_bot") == "bot" and roster.kind_of("laomei") == "human"  # a person named laomei
    rc_rule = config.rule_for("lab-rc:general")
    assert config.roster_for("lab-rc", rc_rule).bots == ("laomei",)
    assert config.missing_bots("lab-rc", config.rooms[0]) == ("wavebro", "muse")


def test_load_reads_yaml_and_an_empty_file_is_an_empty_config(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(FULL)
    assert load(path, BASE) == parsed()
    path.write_text("")
    empty = load(path, BASE)
    assert empty.servers == {} and empty.rooms == () and empty.gateway.address == "127.0.0.1:7474"
    path.write_text("- a list")
    with pytest.raises(ConfigError, match="not a mapping"):
        load(path, BASE)
    # a key written twice: yaml.safe_load keeps the last and says nothing — a second
    # `gateway:` block at the end of a file dropped the first one's `listen`
    path.write_text("gateway:\n  listen: 0.0.0.0:7474\nservers: {}\ngateway:\n  tls: {cert: c.pem, key: k.pem}\n")
    with pytest.raises(ConfigError, match="the key 'gateway' is written twice \\(lines 1 and 4\\)"):
        load(path, BASE)
    path.write_text("servers:\n  x:\n    type: rocketchat\n    url: u\n    url: v\n")
    with pytest.raises(ConfigError, match="the key 'url' is written twice \\(lines 4 and 5\\)"):
        load(path, BASE)  # in any mapping, not only the document's


@pytest.mark.parametrize("text", [
    # a merge key is not a key written twice, and a key written over a merged one is an override
    "base: &b {listen: '0.0.0.0:1'}\ngateway: {<<: *b, listen: '0.0.0.0:2'}\n",
    # an anchored mapping that merges and overrides, read through a merge and then through an
    # alias: flattening it for the first reader prepends the inherited `url` to the node
    ("servers: {first: {<<: &b {<<: {type: rocketchat, url: 'https://old.example'}, "
     "url: 'https://new.example'}}, second: *b}"),
    "servers: {=: {type: rocketchat, url: u}}",  # the `=` key, tagged value until flattening
    "a: {!!str 1: x, 1: y}",  # a string and an int are two keys
    "a: {'1': x, 1: y}",
    "a: {~: x, null: y, b: z}",  # two spellings of one key are the mapping's own concern, as before
    "a: {1: x, 0x1: y}",
    "a: {[x, y]: 1}",  # a non-scalar key is YAML's own error (unhashable), not a traceback
])
def test_the_duplicate_key_scan_reads_every_key_form_as_safe_load_does(text):
    """The scan refuses only a key written twice; every other key form loads exactly as
    ``yaml.safe_load`` loads it, or fails with YAML's own error. Three review rounds each
    found one special key form the scan constructed before the mapping's own construction
    normalised it (``<<``, a flattened alias, ``=``); this table is the surface."""
    try:
        expected = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        with pytest.raises(type(exc)):
            read_yaml(text)
    else:
        assert read_yaml(text) == expected


@pytest.mark.parametrize("text, message", [
    ("gateway:\n  listen: 0.0.0.0:7474\nservers: {}\ngateway:\n  tls: {cert: c.pem, key: k.pem}\n",
     "the key 'gateway' is written twice \\(lines 1 and 4\\)"),
    ("servers:\n  x:\n    type: rocketchat\n    url: u\n    url: v\n",
     "the key 'url' is written twice \\(lines 4 and 5\\)"),  # in any mapping, not only the document's
    ("a: &b {url: u, url: v}\nc: *b\n", "the key 'url' is written twice"),  # under an alias too
    # the same scalar twice through an alias: both marks are the anchored scalar's
    ("&k a: 1\n*k : 2\n", "the key 'a' is written twice \\(lines 1 and 1\\)"),
])
def test_a_key_written_twice_is_refused_naming_it_and_both_lines(text, message):
    with pytest.raises(yaml.YAMLError, match=message):
        read_yaml(text)


@pytest.mark.parametrize("text, message", [
    ("watchers: {}", "unknown keys \\['watchers'\\]"),
    ("servers: {x: {type: slack, url: u}}", "'slack' is not one of"),
    ("servers: {x: {type: mattermost, url: u}}", "names its team"),
    ("servers: {x: {type: mattermost, url: u, team: t, bots: {a: {username: n, extra: 1}}}}", "unknown keys \\['extra'\\]"),
    ("servers: {x: {type: rocketchat, url: u, bots: {a: {username: n}, b: {username: n}}}}", "share username 'n'"),
    ("agents: {a: {type: claude, token_file: t}}", "every agent is `remote` now"),
    ("agents: {a: {type: remote, token_file: t, permissions: {}}}", "not gateway settings any more"),
    ("agents: {a: {type: remote, token_file: t, heartbeat: agent}}", "only `gateway` is defined"),
    ("agents: {a: {type: remote}}", "token_file: a non-empty string"),
    ("servers: {x: {type: rocketchat, url: u, bots: {a: {username: n, token_file: t, password_file: p}}}}",
     "token_file or password_file, not both"),
    ("servers: {x: {type: rocketchat, url: u, bots: {a: {username: n, password_file: 1}}}}", "password_file: not a string"),
    ("servers: {x: {type: rocketchat, url: u, verify_tls: 1}}", "verify_tls: 1 is not a boolean"),
    ("servers: {x: {type: rocketchat, url: u, bots: {a: {username: n, token_file: t}}}}", "no agents.a entry"),
    ("servers: {x: {type: rocketchat, url: u, bots: {a: {username: n}}}}\nagents: {a: {type: remote, token_file: t}}",
     "cannot post as a bot it cannot log in as"),
    ("rooms: {'x:*': {agents: [ghost]}}", "neither agents nor bots"),
    ("rooms: {'x:*': {agents: []}}", "non-empty list"),
    ("rooms: {'x:*': {agents: [a, a]}}", "names repeat"),
    ("rooms: {'x:*': {agents: [a], typing: true}}", "unknown settings \\['typing'\\]"),
    ("rooms: {'x:*': {agents: [a], classifier_fallback: never}}", "classifier_fallback"),
    ("rooms: {'x:[': {agents: [a]}}", "rooms.'x:\\['"),
    ("gateway: {listen: 7474}", "host:port"),
    ("gateway: {tls: {cert: c}}", "gateway.tls.key"),
    ("gateway: {attachments: {max_size_mb: -1}}", "gateway.attachments.max_size_mb: a number of at least 0"),
    ("gateway: {bio_max_age_days: 0}", "gateway.bio_max_age_days: a whole number of days, at least 1"),
    ("gateway: {bio_max_age_days: true}", "gateway.bio_max_age_days: a whole number of days, at least 1"),
    ("gateway: {bio_max_age_days: 1.5}", "gateway.bio_max_age_days: a whole number of days, at least 1"),
    ("gateway: {attachments: {max_per_post: 1.5}}", "gateway.attachments.max_per_post: a whole number"),
    ("gateway: {attachments: {max_per_post: true}}", "gateway.attachments.max_per_post: a number"),
    ("gateway: {attachments: {transfer_timeout_seconds: 0}}", "transfer_timeout_seconds: a number of at least 1"),
    ("gateway: {attachments: {cache_dir: x}}", "gateway.attachments: unknown keys \\['cache_dir'\\]"),
    ("gateway: {attachments: {max_size_mb: .nan}}", "gateway.attachments.max_size_mb: a number of at least 0"),
    ("gateway: {attachments: {max_per_post: .inf}}", "gateway.attachments.max_per_post: a number of at least 0"),
])
def test_what_the_loader_refuses_and_where_it_points(text, message):
    doc = yaml.safe_load(text)
    if "rooms" in doc and "agents" not in doc and "ghost" not in text:
        doc["agents"] = {"a": {"type": "remote", "token_file": "t"}}
    with pytest.raises(ConfigError, match=message):
        parse(doc, BASE)


@pytest.mark.parametrize("text, message", [
    ("rooms: {'x:*': {agents: [a], enforce: 'false'}}", "enforce: 'false' is not bool"),
    ("rooms: {'x:*': {agents: [a], rate_limit_posts: '6'}}", "rate_limit_posts: '6' is not int"),
    ("rooms: {'x:*': {agents: [a], rate_limit_posts: 2.5}}", "rate_limit_posts: 2.5 is not int"),
    ("rooms: {'x:*': {agents: [a], cooldown_seconds: true}}", "cooldown_seconds: True is not float"),
    ("rooms: {'x:*': {agents: [a], classifier_fallback: 3}}", "classifier_fallback: 3 is not str"),
])
def test_room_parameters_are_type_checked(text, message):
    doc = yaml.safe_load(text)
    doc["agents"] = {"a": {"type": "remote", "token_file": "t"}}
    with pytest.raises(ConfigError, match=message):
        parse(doc, BASE)


def test_an_int_serves_a_float_parameter_and_a_bad_yaml_file_is_a_config_error(tmp_path):
    doc = yaml.safe_load("rooms: {'x:*': {agents: [a], cooldown_seconds: 5}}")
    doc["agents"] = {"a": {"type": "remote", "token_file": "t"}}
    assert parse(doc, BASE).rooms[0].params.cooldown_seconds == 5
    path = tmp_path / "config.yaml"
    path.write_text("servers: [unclosed")
    with pytest.raises(ConfigError, match="not YAML"):
        load(path)


@pytest.mark.parametrize("text, message", [
    ("gateway: {listen: 'localhost:not-a-port'}", "not a port"),
    ("gateway: {listen: 'localhost:70000'}", "not a port"),
    ("rooms: []", "rooms: not a mapping"),
    ("agents: false", "agents: not a mapping"),
    ("servers: {x: {type: rocketchat, url: u, bots: []}}", "servers.x.bots: not a mapping"),
    ("gateway: []", "gateway: not a mapping"),
])
def test_bad_ports_and_falsy_sections_are_refused(text, message):
    with pytest.raises(ConfigError, match=message):
        parse(yaml.safe_load(text), BASE)


def test_port_zero_and_null_sections_are_fine():
    config = parse(yaml.safe_load("gateway: {listen: '127.0.0.1:0'}\nrooms:\nagents: null"), BASE)
    assert config.gateway.address == "127.0.0.1:0" and config.rooms == () and config.agents == {}


def test_a_password_file_hosts_the_bot_and_verify_tls_is_the_servers():
    doc = yaml.safe_load("""
servers:
  lab: {type: mattermost, url: https://mm, team: t, verify_tls: false,
        bots: {a: {username: a_bot, password_file: a.pw}, c: {username: c_bot}}}
agents:
  a: {type: remote, token_file: a.agent}
""")
    config = parse(doc, BASE)
    lab = config.servers["lab"]
    assert lab.verify_tls is False
    assert lab.bots["a"].hosted and lab.bots["a"].password_file == BASE / "a.pw" and lab.bots["a"].token_file is None
    assert not lab.bots["c"].hosted and lab.bots["c"].password_file is None
    doc["servers"]["lab"].pop("verify_tls")
    assert parse(doc, BASE).servers["lab"].verify_tls is True


def test_the_classifier_defaults_to_the_cli_kind_and_the_old_form_still_loads():
    config = parse(yaml.safe_load(FULL + "classifier:\n  command: [my-classifier]\n"), BASE)
    assert config.classifier.kind == "cli" and config.classifier.command == ("my-classifier",)
    assert parse(yaml.safe_load(FULL), BASE).classifier.kind == "cli"


def test_the_jev_classifier_takes_a_key_file_and_its_own_keys_only():
    config = parse(yaml.safe_load(FULL + "classifier:\n  kind: jev\n  api_key_file: classifier/jev.key\n"), BASE)
    c = config.classifier
    assert (c.kind, c.api_key_file, c.model, c.threshold, c.base_url) == (
        "jev", BASE / "classifier/jev.key", "jev-latest", 0.5, "https://api.typesafe.ai")
    c = parse(yaml.safe_load(FULL + "classifier:\n  kind: jev\n  api_key_file: /k\n  model: jev-1.14.0\n"
                             "  threshold: 0.7\n  base_url: https://proxy.example/\n"), BASE).classifier
    assert (c.model, c.threshold, c.base_url) == ("jev-1.14.0", 0.7, "https://proxy.example")
    for text, where in (
        ("classifier:\n  kind: jev\n", "classifier.api_key_file: a non-empty string"),
        ("classifier:\n  kind: jev\n  api_key_file: /k\n  command: [x]\n", "unknown keys ['command']"),
        ("classifier:\n  kind: cli\n  api_key_file: /k\n", "unknown keys ['api_key_file']"),
        ("classifier:\n  kind: jev\n  api_key_file: /k\n  threshold: 1\n", "classifier.threshold: a number between"),
        ("classifier:\n  kind: jev\n  api_key_file: /k\n  threshold: true\n", "classifier.threshold"),
        ("classifier:\n  kind: jev\n  api_key_file: /k\n  model: ''\n", "classifier.model"),
        ("classifier:\n  kind: jev\n  api_key_file: /k\n  base_url: api.typesafe.ai\n", "classifier.base_url"),
        ("classifier:\n  kind: jev\n  api_key_file: /k\n  base_url: 'https://'\n", "classifier.base_url"),
        ("classifier:\n  kind: jev\n  api_key_file: /k\n  base_url: https://proxy.example:notaport\n", "classifier.base_url"),
        ("classifier:\n  kind: jev\n  api_key_file: /k\n  base_url: http://[bad]\n", "classifier.base_url"),
        ("classifier:\n  kind: jev\n  api_key_file: /k\n  base_url: https://☃.com\n", "classifier.base_url"),
        ("classifier:\n  kind: openai\n", "classifier.kind: 'openai' is not one of"),
    ):
        with pytest.raises(ConfigError, match=where.replace("[", "\\[").replace("]", "\\]")):
            parse(yaml.safe_load(FULL + text), BASE)


def test_a_plain_http_jev_base_url_off_loopback_is_the_gateways_to_say():
    def classifier(base_url):
        return parse(yaml.safe_load(FULL + f"classifier:\n  kind: jev\n  api_key_file: /k\n  base_url: {base_url}\n"),
                     BASE).classifier
    assert classifier("http://10.0.0.5:8080").plain_off_loopback and classifier("http://proxy.example").plain_off_loopback
    for quiet in ("http://127.0.0.1:8080/jev", "http://localhost:8080", "http://[::1]:8080", "https://10.0.0.5"):
        assert not classifier(quiet).plain_off_loopback, quiet
    assert not parse(yaml.safe_load(FULL), BASE).classifier.plain_off_loopback  # cli: nothing travels


@pytest.mark.parametrize("base_url", [
    "https://api.typesafe.ai", "https://proxy.example:8443/jev/", "https://proxy.example/jev?tenant=x",
    "http://127.0.0.1:8080", "http://[::1]:8080/jev", "https://[2001:db8::1]:8443", "https://bücher.example",
])
def test_a_jev_base_url_is_whatever_the_http_client_accepts(base_url):
    # the client is the judge: a scheme, a host, and nothing of our own — a query string a proxy might
    # want, a path, an IDNA host all pass; whether the endpoint answers there is for the call to find out
    c = parse(yaml.safe_load(FULL + f"classifier:\n  kind: jev\n  api_key_file: /k\n  base_url: '{base_url}'\n"),
              BASE).classifier
    assert c.base_url == base_url.rstrip("/")
