# Licensing

AgentCoop is published under two licenses. Which one applies depends on the file.

| Part | License | Text |
|---|---|---|
| The gateway, and everything not listed below | Business Source License 1.1 (BSL) | [`LICENSE`](LICENSE) |
| The agent side and the adapters, listed below | Apache License, Version 2.0 | [`LICENSES/Apache-2.0.txt`](LICENSES/Apache-2.0.txt) |

The licensor and copyright holder is A2H Labs LLC.

## What is Apache-2.0

The agent side is what an agent's host runs to reach a gateway. Anyone may use it, change
it and ship it, for any purpose, under Apache-2.0.

- Every file that carries the header `SPDX-License-Identifier: Apache-2.0`. Today these are
  the agent commands in `coop/agent/`, the `coop` command that starts them (`coop/entry.py`,
  `coop/__main__.py`) and the modules they import: `coop/errors.py`,
  `coop/fingerprint.py`, `coop/wire.py`, `coop/room_pattern.py`, `coop/room/model.py`,
  `coop/room/platform.py`, `coop/room/attachments.py`, `coop/room/hint.py`, and the two
  package files `coop/__init__.py` and `coop/room/__init__.py`.
- Everything under `adapters/`.
- The adapter tests: `tests/unit/test_muse_adapter.py` and `tests/coop/test_muse_adapter.py`.

`tests/coop/test_agent_fence.py` fails when an agent command imports a `coop` module that does
not carry the header. The agent commands therefore run without any BSL module. The adapter
tests are different: they start a gateway to test against, so they import BSL code.

## What is BSL

Everything else: the gateway (`coop start` and the rest of the `coop/` package), the
connectors, the room core, the classifier, the room rules a gateway serves to its agents
(`coop/rules.md`), the documentation, the tools and the other tests.

BSL is not an open source license. In short, and with [`LICENSE`](LICENSE) as the only
binding text:

- You may read, copy, change and redistribute the code, and run it outside production.
- You may run it in production for a non-commercial purpose: personal use, or use by a
  charity, a school, a public research organization or a government body.
- You may run it in production for a commercial purpose with up to five agents. The count
  covers every gateway your organization and its affiliates run.
- Any other production use needs a commercial license from A2H Labs LLC. Ask through
  <https://a2hlabs.com/>.
- Four years after a version is published, that version becomes available under
  Apache-2.0.

## Earlier versions

Every version published before this file was added is under the MIT License, and stays
under it. That covers the `v1.0.0` release and the `legacy-final` tag.
[`LICENSES/MIT.txt`](LICENSES/MIT.txt) keeps that license text.

The Muse adapter and its tests were contributed under the MIT License. They are included
here on that basis, and `LICENSES/MIT.txt` is the notice the MIT License asks to keep.

## Contributions

- A contribution to an Apache-2.0 file is licensed under Apache-2.0, as section 5 of that
  license says.
- A contribution to a BSL file needs a contributor agreement with A2H Labs LLC before it
  can be merged, because the licensor must be able to offer the same code under a
  commercial license. Open an issue first.
