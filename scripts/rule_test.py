#!/usr/bin/env python3
"""Replay recorded requests against two Danex WAF rule sets.

Rule Test never touches a live node. It reads JSONL request samples, applies the
baseline and candidate rules, and reports which requests would change outcome.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

ACTIONS = {"allow": 0, "challenge": 1, "block": 2}
ACTION_NAMES = {value: name for name, value in ACTIONS.items()}


class RuleError(ValueError):
    pass


def load_json(path: str) -> Any:
    if path == "-":
        return json.load(sys.stdin)
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def compile_rules(document: Any) -> list[dict[str, Any]]:
    if isinstance(document, list):
        rules = document
    elif isinstance(document, dict):
        rules = document.get("rules", [])
    else:
        raise RuleError("rule document must be a list or an object with a rules list")

    compiled: list[dict[str, Any]] = []
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise RuleError(f"rule {index} is not an object")
        rule_id = str(rule.get("id", f"rule-{index}"))
        field = str(rule.get("field", "uri"))
        pattern = rule.get("pattern")
        action = str(rule.get("action", "block")).lower()
        if action not in ACTIONS:
            raise RuleError(f"{rule_id}: unknown action {action!r}")
        if not isinstance(pattern, str) or pattern == "":
            raise RuleError(f"{rule_id}: pattern must be a non-empty string")
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise RuleError(f"{rule_id}: invalid regex: {exc}") from exc
        compiled.append({"id": rule_id, "field": field, "regex": regex, "action": action})
    return compiled


def sample_value(sample: dict[str, Any], field: str) -> str:
    if field.startswith("header:"):
        name = field.split(":", 1)[1].strip().lower()
        headers = sample.get("headers") or {}
        if not isinstance(headers, dict):
            return ""
        for key, value in headers.items():
            if str(key).lower() == name:
                return str(value)
        return ""
    if field == "uri":
        path = str(sample.get("path", "/"))
        query = str(sample.get("query", ""))
        return path + (("?" + query) if query else "")
    if field == "user_agent":
        headers = sample.get("headers") or {}
        if isinstance(headers, dict):
            for key, value in headers.items():
                if str(key).lower() == "user-agent":
                    return str(value)
        return str(sample.get("user_agent", ""))
    if field == "headers":
        headers = sample.get("headers") or {}
        return json.dumps(headers, sort_keys=True) if isinstance(headers, dict) else str(headers)
    return str(sample.get(field, ""))


def evaluate(sample: dict[str, Any], rules: list[dict[str, Any]]) -> tuple[str, list[str]]:
    winner = "allow"
    matched: list[str] = []
    for rule in rules:
        if rule["regex"].search(sample_value(sample, rule["field"])):
            matched.append(rule["id"])
            if ACTIONS[rule["action"]] > ACTIONS[winner]:
                winner = rule["action"]
    return winner, matched


def iter_samples(path: str) -> Iterable[dict[str, Any]]:
    handle = sys.stdin if path == "-" else open(path, "r", encoding="utf-8")
    try:
        for line_number, line in enumerate(handle, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                sample = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuleError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            if not isinstance(sample, dict):
                raise RuleError(f"{path}:{line_number}: sample must be an object")
            yield sample
    finally:
        if handle is not sys.stdin:
            handle.close()


def replay(samples: list[dict[str, Any]], rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results = []
    for sample in samples:
        action, matched = evaluate(sample, rules)
        results.append({"sample": sample, "action": action, "matched": matched})
    return results


def summarize(
    baseline: list[dict[str, Any]],
    candidate: list[dict[str, Any]],
    limit: int = 20,
) -> dict[str, Any]:
    if len(baseline) != len(candidate):
        raise RuleError("baseline and candidate sample counts differ")

    counts = {
        "samples": len(baseline),
        "baseline": Counter(row["action"] for row in baseline),
        "candidate": Counter(row["action"] for row in candidate),
        "new_blocks": [],
        "new_challenges": [],
        "removed_blocks": [],
        "removed_challenges": [],
    }
    totals = Counter()
    for index, (before, after) in enumerate(zip(baseline, candidate), 1):
        old = before["action"]
        new = after["action"]
        label = {
            "sample": index,
            "path": str(before["sample"].get("path", "/")),
            "ip": str(before["sample"].get("ip", "")),
            "before": old,
            "after": new,
            "baseline_rules": before["matched"],
            "candidate_rules": after["matched"],
        }
        if ACTIONS[new] > ACTIONS[old]:
            key = "new_blocks" if new == "block" else "new_challenges"
        elif ACTIONS[new] < ACTIONS[old]:
            key = "removed_blocks" if old == "block" else "removed_challenges"
        else:
            continue
        totals[key] += 1
        counts[key].append(label)

    counts["totals"] = dict(totals)
    counts["new_blocks"] = counts["new_blocks"][:limit]
    counts["new_challenges"] = counts["new_challenges"][:limit]
    counts["removed_blocks"] = counts["removed_blocks"][:limit]
    counts["removed_challenges"] = counts["removed_challenges"][:limit]
    counts["changed"] = sum(totals.values())
    return counts


def render(report: dict[str, Any]) -> str:
    lines = [
        "Rule Test",
        f"  samples: {report['samples']}",
        "  baseline: " + ", ".join(f"{name}={report['baseline'].get(name, 0)}" for name in ACTIONS),
        "  candidate: " + ", ".join(f"{name}={report['candidate'].get(name, 0)}" for name in ACTIONS),
        f"  new blocks: {report['totals'].get('new_blocks', 0)}",
        f"  new challenges: {report['totals'].get('new_challenges', 0)}",
        f"  removed blocks: {report['totals'].get('removed_blocks', 0)}",
        f"  removed challenges: {report['totals'].get('removed_challenges', 0)}",
    ]
    for row in report["new_blocks"]:
        lines.append(f"    + block #{row['sample']} {row['path']} ip={row['ip']} rules={','.join(row['candidate_rules'])}")
    for row in report["new_challenges"]:
        lines.append(f"    + challenge #{row['sample']} {row['path']} ip={row['ip']} rules={','.join(row['candidate_rules'])}")
    for row in report["removed_blocks"]:
        lines.append(f"    - block #{row['sample']} {row['path']} ip={row['ip']} rules={','.join(row['baseline_rules'])}")
    for row in report["removed_challenges"]:
        lines.append(f"    - challenge #{row['sample']} {row['path']} ip={row['ip']} rules={','.join(row['baseline_rules'])}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Replay recorded requests against two WAF rule sets.")
    parser.add_argument("--samples", required=True, help="JSONL request samples, or - for stdin")
    parser.add_argument("--baseline", required=True, help="baseline rules JSON")
    parser.add_argument("--candidate", required=True, help="candidate rules JSON")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    parser.add_argument("--fail-on-new-blocks", type=int, default=-1, help="exit 1 when new blocks exceed this count")
    parser.add_argument("--fail-on-new-challenges", type=int, default=-1, help="exit 1 when new challenges exceed this count")
    parser.add_argument("--limit", type=int, default=20, help="examples to show per category")
    args = parser.parse_args(argv)

    try:
        baseline_rules = compile_rules(load_json(args.baseline))
        candidate_rules = compile_rules(load_json(args.candidate))
        samples = list(iter_samples(args.samples))
        baseline = replay(samples, baseline_rules)
        candidate = replay(samples, candidate_rules)
        report = summarize(baseline, candidate, max(1, args.limit))
    except (OSError, RuleError, json.JSONDecodeError) as exc:
        print(f"rule_test: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2, default=dict))
    else:
        print(render(report))

    if args.fail_on_new_blocks >= 0 and report["totals"].get("new_blocks", 0) > args.fail_on_new_blocks:
        return 1
    if args.fail_on_new_challenges >= 0 and report["totals"].get("new_challenges", 0) > args.fail_on_new_challenges:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
