## Summary

One paragraph: what changes, and which trust boundary it sits on.

Fixes #

## Type of change

- [ ] Security fix
- [ ] Bug fix
- [ ] New capability
- [ ] Hardening / policy change
- [ ] Refactor (no behaviour change)
- [ ] Documentation / tooling

## Evidence

| Item | Content |
| --- | --- |
| Validation run | e.g. `bash scripts/validate_all.sh --build`, `python3 tests/test_rate_protect.py` |
| Result | pass / fail detail |
| Security impact | what is newly allowed or newly blocked |
| False-positive impact | which legitimate clients could now be challenged, rate-limited, or suspended |
| Rollback path | revert commit / restore previous unit / re-run installer from tag |
| Residual risk | what remains uncovered |

## Checklist

- [ ] No secrets, live `config.json` values, panel sessions, or customer data in this diff or PR body.
- [ ] IPv4 and IPv6 behaviour is identical for any firewall, fail2ban, or rate-limit change.
- [ ] No destructive action became reachable from a single noisy signal.
- [ ] Any bypass added is narrow, route-inventoried, and documented in the PR body.
- [ ] Challenge and control-plane endpoints remain localhost-only unless a design change says otherwise.
- [ ] Frontend assets were rebuilt from `panel_overrides/resources/`; no hand-edited `public/assets/` files.
- [ ] Regression test added or updated under `tests/` (plain `python3`, no pytest fixtures).
- [ ] Documentation updated when a config key, unit, or script changed.
