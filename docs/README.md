# Danex Documentation

Operator and maintainer documentation for the Danex v2 stack.

| Document | Use it for |
| --- | --- |
| [Threat model](THREAT_MODEL.md) | Assets, trust boundaries, attacker model, and security assumptions. |
| [Review checklist](REVIEW_CHECKLIST.md) | Required evidence for security-sensitive changes. |
| [Secret policy](SECRET_POLICY.md) | Startup validation and minimum secret requirements. |
| [Secret rotation](SECRET_ROTATION.md) | Rotating exposed values and cleaning old clones. |
| [Features](FEATURES.md) | Operator guide for Undo, Rule Test, Action Guard, Node Check, and Panel Bridge. |
| [Feature Pack](FEATURE-PACK.md) | 64 plan-first commands, the shared manifest, and per-category design notes. |
| [Feature backlog](FEATURE-BACKLOG.md) | 64 candidate features grouped by operator job, with first steps. |
| [Ideas](IDEAS.md) | Five v2 features with full security, management, and test notes. |
| [Roadmap](ROADMAP.md) | Five v2 features with what is built, commands, and next steps. |
| [WAF architecture](waf-architecture.md) | nginx, ModSecurity, challenge, rate-limit, and logging wiring. |
| [Incident response](incident-response.md) | Active attack, outage, and recovery runbook. |
| [Resilience operations](resilience-operations.md) | Load stages, shedding, internal endpoints, and rollback. |
| [Security review](../SECURITY_REVIEW.md) | Remediation log for SEC-001 through SEC-037. |

## Reading order

1. Start with the [project README](../README.md) for installation and layout.
2. Read the [threat model](THREAT_MODEL.md) before changing a trust boundary.
3. Use the [review checklist](REVIEW_CHECKLIST.md) for every security-sensitive
   pull request.
4. Use the operational runbooks during an incident, not as a substitute for
   testing.

## Conventions

- Commands assume the repository root unless a document says otherwise.
- Paths such as `/pteroprotect` are runtime defaults and can be overridden with
  `PREFIX` or `HEXGR_HOME`.
- Never place live tokens, database passwords, panel API keys, or customer data
  in this directory. Test fixtures must be fake and local.
