# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| `main` branch | ✅ |
| Older releases | ❌ |

We currently support only the latest version on the `main` branch.

## Reporting a Vulnerability

**Please do not report security vulnerabilities via GitHub Issues.**

If you discover a security vulnerability, please report it privately via:

- **GitHub Security Advisories:** [Report a vulnerability](https://github.com/HammerMei/agentcoop/security/advisories/new)

Include as much detail as possible:
- Description of the vulnerability
- Steps to reproduce
- Potential impact
- Suggested fix (if any)

You will receive a response within **72 hours**. We ask that you give us reasonable time to address the issue before any public disclosure.

## Security Considerations

The `coop` gateway holds the credentials of your chat bots and decides who is woken, what
is posted and how fast (ADR 0002, `docs/adr/`). It does not control what an agent does on
its own host: the agents run on their own machines, and what they may do there is up to
the agent's runtime and its operator. Please review:

- **Bot credentials** — token and password files are read by the gateway only; keep them
  `0600`, and never give an agent a platform credential. An agent holds one bearer token
  for the gateway.
- **The doorbell** — the HTTPS API agents dial in to. Use TLS (`coop config tls`, or your
  own proxy), pin the fingerprint on the agent side, and expose it only to the hosts that
  need it. A plain `http://` address is for loopback or an SSH tunnel only.
- **Agent permissions** — run each agent with the tool permissions you are comfortable
  with on its host. The gateway's `owner` / `guest` / `agent` labels tell an agent whose
  instructions to follow; they are not a permission system.

## Scope

The following are **in scope** for security reports:

- Authentication or authorization bypasses at the doorbell (acting as another agent, or
  reading or posting in a room the agent is not hosted in)
- A post that reaches the room labelled with a different author or role than the
  platform's authenticated one
- Credential exposure in logs or state files
- Path traversal in the attachment cache

The following are **out of scope**:

- Vulnerabilities in third-party dependencies (report to their maintainers)
- Issues requiring physical access to the server
- Attacks by other accounts on the same host: AgentCoop is installed and run by one
  operator on a host they control; multi-tenant hosts are not a supported deployment
  (`docs/requirements.md` §14.5). The installer refuses a runtime directory that is
  not the operator's or is world-writable (a symlink is followed and its target
  judged), as a guard against accidents, not as a defence against a hostile local user
- Social engineering attacks
