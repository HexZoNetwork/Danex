#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re
import subprocess
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ddos_host_logger.sh"


def function_body(text: str, name: str) -> str:
    match = re.search(rf"^{re.escape(name)}\(\) \{{\n.*?^\}}", text, re.MULTILINE | re.DOTALL)
    if not match:
        raise AssertionError(f"function not found: {name}")
    return match.group(0)


def exercise_detector() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        access = root / "access.log"
        lines = []
        for i in range(1, 13):
            ip = f"198.51.100.{i}"
            for second in range(7):
                lines.append(
                    f'{ip} - - [03/Dec/2026:10:00:{second:02d} +0000] '
                    f'"POST /auth/login HTTP/2.0" 401 123 "-" "Mozilla/5.0"'
                )
        for second in range(5):
            lines.append(
                f'198.51.100.99 - - [03/Dec/2026:10:00:{second:02d} +0000] '
                f'"POST /auth/login HTTP/2.0" 403 123 "-" "Mozilla/5.0"'
            )
        for second in range(50):
            lines.append(
                f'198.51.100.98 - - [03/Dec/2026:10:00:{second:02d} +0000] '
                f'"GET /auth/login HTTP/2.0" 503 123 "-" "Mozilla/5.0"'
            )
        for i in range(1, 11):
            for second in range(6):
                lines.append(
                    f'198.51.100.{100 + i} - - [03/Dec/2026:10:00:{second:02d} +0000] '
                    f'"GET /dashboard HTTP/2.0" 401 123 "-" "Mozilla/5.0"'
                )
        access.write_text("\n".join(lines) + "\n", encoding="utf-8")

        harness = f"""
set -euo pipefail
PANEL_ACCESS_LOG={str(access)!r}
LOG_FILE={str(root / "ddos.log")!r}
LATEST_FILE={str(root / "latest.log")!r}
safe_cmd() {{ bash -c "$1"; }}
{function_body(text, "extract_path_error_swarm_stats")}
{function_body(text, "detect_error_swarm_patterns")}
SWARM_ERROR_REQ_THRESHOLD=80
SWARM_ERROR_UNIQUE_IP_THRESHOLD=10
SWARM_ERROR_PER_IP_REQ_THRESHOLD=6
SWARM_ERROR_BLOCK_TTL_SEC=900
DYNAMIC_BLOCK_ENABLED=1
add_ipset_block() {{ printf 'BAN %s %s %s\\n' "$1" "$2" "$3"; }}
stats="$(extract_path_error_swarm_stats 800 '^/assets/' '^(401|403|429)$' '^(/auth/login|/admin|/api/application)')"
printf '%s\\n' "$stats" | grep '^PATH' | sort
detect_error_swarm_patterns "$stats" | grep '^BAN' | sort
"""
        result = subprocess.run(["bash", "-c", harness], text=True, capture_output=True)
        assert result.returncode == 0, result.stderr
        output = result.stdout
        assert "PATH\t/auth/login\t89\t13" in output, output
        assert "/dashboard" not in output, output
        bans = [line for line in output.splitlines() if line.startswith("BAN ")]
        assert len(bans) == 12, output
        assert "198.51.100.99" not in output, "per-IP threshold must not ban low-count clients"
        assert "198.51.100.98" not in output, "503 upstream outages must not feed error-swarm bans"
        assert all("error-swarm:" in line and line.endswith(" 900") for line in bans), output


def main() -> int:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "extract_path_error_swarm_stats()" in text
    assert "detect_error_swarm_patterns()" in text
    assert 'error_swarm_stats="$(extract_path_error_swarm_stats' in text
    assert 'error_swarm_hits="$(detect_error_swarm_patterns' in text
    assert 'swarm_hits=$(( swarm_hits + error_swarm_hits ))' in text
    assert 'swarm_error_status_regex \'^(401|403|429)$\'' in text
    assert 'swarm_error_path_regex \'^(/auth/login|/admin|/api/application)\'' in text
    assert 'error-swarm:*' in function_body(text, "is_high_confidence_block_reason")
    exercise_detector()
    print("ddos error swarm tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
