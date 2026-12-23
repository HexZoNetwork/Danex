# Configuration

`config.json` is read from `/pteroprotect/config.json` by default. Set
`HEXGR_HOME` or `PTEROPROTECT_CONFIG_PATH` to use another location.

| Section | Purpose |
| :-- | :-- |
| `database` | Panel database connection used for UUID lookup, logging, and suspension. |
| `telegram` | Startup and incident notifications. Empty token disables delivery. |
| `paths.volumes` | Pterodactyl server volume root. |
| `runtime` | State and quarantine directories. |
| `limits` | Disk, file, CPU, and RAM thresholds. |
| `network` | Challenge, WAF, rate limit, provider gate, admin control plane, and theme settings. |

## Challenge theme keys

```json
"waf_challenge_theme_custom_enabled": false,
"waf_challenge_theme_gradient_start": "#08080a",
"waf_challenge_theme_gradient_end": "#111113",
"waf_challenge_theme_accent": "#f2f0ea"
```

> [!TIP]
> Leave custom theming disabled to use the built-in monochrome page. If enabled,
> the values are sanitized before they are inserted into the page CSS.

## Control-plane and real-IP settings

- `network.unblock_portal_bind` and `network.emergency_control_bind` default to
  `0.0.0.0`; ports `18443` and `18447` are included in `public_tcp_ports` by
  default so token-gated portals remain reachable.
- `network.essential_allowlist` networks are excluded from the L7 site
  blacklist; allowing or unblocking an IP removes it from that store.
- `network.cloudflare_proxy` accepts `auto`, `yes`, or `no`. Cloudflare is
  optional; see [installation.md](installation.md#cloudflare-proxy-optional).
- `network.real_ip_enabled`, `real_ip_header`, `real_ip_recursive`, and
  `trusted_proxy_ipv4_cidrs` / `trusted_proxy_ipv6_cidrs` control trusted
  forwarded-IP handling.
