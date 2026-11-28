"""Supply-chain feature pack commands.

Brainstorm per command:

sbom
    Problem: nobody can answer "which dependency is in this release?" Design:
    scan lockfiles and emit a CycloneDX 1.5 document with components and file
    hashes. Failure: an unreadable lockfile is reported, not skipped. Test:
    composer.lock, package-lock.json, and requirements.txt in one tree.

signed-release
    Problem: a release artifact can be swapped after it is built. Design: sign
    a file with an RSA key and verify the detached signature with openssl.
    Failure: a changed file or wrong key fails verification. Test: sign, verify,
    then tamper.

dependency-watch
    Problem: a known-vulnerable dependency can sit in a lockfile for months.
    Design: match package names and versions against a local advisory list.
    Failure: an advisory for another package is not reported. Test: one match,
    one non-match, and one safe version.

secret-scan-ci
    Problem: a token in a fixture becomes a production incident. Design: scan
    text for known token formats and high-entropy strings, mask the value, and
    fail the check when anything is found. Failure: a clean file passes; a
    private key header fails. Test: clean and dirty fixtures.

config-diff
    Problem: a config change is invisible in a large JSON file. Design: walk two
    JSON documents and report added, removed, and changed paths. Failure: a
    type change is reported, not treated as equal. Test: one of each.

policy-lint
    Problem: unsafe defaults slip through review. Design: apply built-in and
    custom regex rules to config files and report file, line, and rule. Failure:
    a clean file has no findings. Test: nginx and systemd fixtures.

docker-cleanup
    Problem: old images and volumes consume the disk silently. Design: show the
    exact prune command as a plan and require the literal value "confirm" to
    run it. Failure: a missing confirmation never invokes docker. Test: plan and
    refused confirmation.

image-guard
    Problem: a mutable tag or an unexpected registry can change what runs.
    Design: inspect image records and flag missing digests, the latest tag, and
    repositories outside an allowlist. Failure: a digest-pinned allowed image
    passes. Test: clean and risky images.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .common import (
    Context,
    FeatureError,
    format_bytes,
    json_from_input,
    now_iso,
    read_json,
    run_process,
    sha256_file,
    write_json,
)

AWS_RE = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
GITHUB_RE = re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")
PRIVATE_RE = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")
GENERIC_RE = re.compile(r"(?i)\b(?:api[_-]?key|secret|token|password)\b\s*[:=]\s*['\"]?([A-Za-z0-9_./+=-]{16,})")
ENTROPY_RE = re.compile(r"[A-Za-z0-9+/=_-]{24,}")


def _mask(value: str) -> str:
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "*" * (len(value) - 8) + value[-4:]


def _shannon(value: str) -> float:
    if not value:
        return 0.0
    counts = {}
    for char in value:
        counts[char] = counts.get(char, 0) + 1
    entropy = 0.0
    for count in counts.values():
        probability = count / len(value)
        entropy -= probability * math.log2(probability)
    return entropy


def _components_from_lockfile(path: Path) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    if path.name == "composer.lock":
        document = read_json(path)
        for key in ("packages", "packages-dev"):
            for package in document.get(key, []) or []:
                if isinstance(package, dict) and package.get("name"):
                    components.append({"type": "library", "name": package["name"], "version": str(package.get("version", "unknown")), "scope": "dev" if key == "packages-dev" else "runtime"})
    elif path.name in ("package-lock.json", "npm-shrinkwrap.json"):
        document = read_json(path)
        packages = document.get("packages", {})
        if isinstance(packages, dict):
            for name, package in packages.items():
                if not name or not isinstance(package, dict):
                    continue
                clean = name.rsplit("node_modules/", 1)[-1]
                if clean:
                    components.append({"type": "library", "name": clean, "version": str(package.get("version", "unknown")), "scope": "dev" if package.get("dev") else "runtime"})
        elif isinstance(document.get("dependencies"), dict):
            for name, package in document["dependencies"].items():
                if isinstance(package, dict):
                    components.append({"type": "library", "name": name, "version": str(package.get("version", "unknown")), "scope": "runtime"})
    elif path.name in ("requirements.txt", "requirements-dev.txt"):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            match = re.match(r"([A-Za-z0-9_.-]+)\s*==\s*([^\s;]+)", line)
            if match:
                components.append({"type": "library", "name": match.group(1), "version": match.group(2), "scope": "runtime"})
    return components


def cmd_sbom(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input directory is required")
    root = Path(ctx.input)
    if not root.exists():
        raise FeatureError(f"path does not exist: {root}")
    files = [root] if root.is_file() else sorted(item for item in root.rglob("*") if item.is_file())
    components: list[dict[str, Any]] = []
    hashes = []
    for path in files:
        if path.name in ("composer.lock", "package-lock.json", "npm-shrinkwrap.json", "requirements.txt", "requirements-dev.txt"):
            try:
                components.extend(_components_from_lockfile(path))
                hashes.append({"file": str(path.relative_to(root)) if root.is_dir() else path.name, "sha256": sha256_file(path)})
            except (OSError, json.JSONDecodeError) as exc:
                raise FeatureError(f"cannot read lockfile {path}: {exc}") from exc
    document = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {"timestamp": now_iso(), "tools": [{"vendor": "Danex", "name": "feature-pack"}]},
        "components": components,
        "properties": [{"name": "danex:files", "value": json.dumps(hashes)}],
    }
    if ctx.output:
        plan = ctx.guard_apply(f"write SBOM to {ctx.output}")
        if plan:
            return plan
        write_json(ctx.output, document)
    return ctx.result("SBOM generated", components=len(components), lockfiles=len(hashes), output=ctx.output, document=document)


def cmd_signed_release(ctx: Context) -> dict[str, Any]:
    action = (ctx.action or "sign").lower()
    if not ctx.input:
        raise FeatureError("--input file is required")
    if not ctx.value:
        raise FeatureError("--value key path is required")
    signature = ctx.target or str(ctx.input) + ".sig"
    if action == "sign":
        plan = ctx.guard_apply(f"sign release {ctx.input}")
        if plan:
            return plan
        result = run_process(["openssl", "dgst", "-sha256", "-sign", ctx.value, "-out", signature, ctx.input])
        if result["returncode"] != 0:
            raise FeatureError(f"signing failed: {result['stderr'].strip()}")
        return ctx.result("release signed", input=ctx.input, signature=signature, sha256=sha256_file(Path(ctx.input)))
    if action == "verify":
        result = run_process(["openssl", "dgst", "-sha256", "-verify", ctx.value, "-signature", signature, ctx.input])
        if result["returncode"] != 0:
            return ctx.fail("signature verification failed", input=ctx.input, signature=signature, detail=result["stderr"].strip())
        return ctx.result("signature verified", input=ctx.input, signature=signature)
    raise FeatureError("--action must be sign or verify")


def _version_tuple(value: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", str(value))
    return tuple(int(part) for part in parts[:4]) or (0,)


def _version_matches(version: str, constraint: str) -> bool:
    current = _version_tuple(version)
    text = str(constraint).strip()
    for operator in ("<=", ">=", "<", ">", "=", "^", "~"):
        if text.startswith(operator):
            target = _version_tuple(text[len(operator):])
            if operator == "<=":
                return current <= target
            if operator == ">=":
                return current >= target
            if operator == "<":
                return current < target
            if operator == ">":
                return current > target
            if operator == "=":
                return current == target
            if operator == "^":
                return current >= target and current[0] == target[0]
            if operator == "~":
                return current >= target and current[:2] == target[:2]
    return current == _version_tuple(text)


def cmd_dependency_watch(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input lockfile is required")
    document = read_json(ctx.input)
    advisories: list[dict[str, Any]] = []
    if ctx.value:
        value_path = Path(ctx.value)
        if value_path.exists():
            loaded = read_json(value_path)
            advisories = loaded.get("advisories", loaded) if isinstance(loaded, dict) else loaded
        else:
            try:
                loaded = json.loads(ctx.value)
                advisories = loaded.get("advisories", loaded) if isinstance(loaded, dict) else loaded
            except json.JSONDecodeError as exc:
                raise FeatureError("--value must be a path or JSON") from exc
    packages: list[dict[str, Any]] = []
    if "packages" in document and isinstance(document["packages"], list):
        packages = document["packages"]
    elif "packages" in document and isinstance(document["packages"], dict):
        for name, package in document["packages"].items():
            if isinstance(package, dict):
                packages.append({"name": name.rsplit("node_modules/", 1)[-1], "version": package.get("version")})
    findings = []
    for advisory in advisories:
        if not isinstance(advisory, dict):
            continue
        package_name = str(advisory.get("package", advisory.get("name", "")))
        constraint = str(advisory.get("affected", advisory.get("range", "")))
        for package in packages:
            if str(package.get("name")) != package_name:
                continue
            if _version_matches(str(package.get("version", "0")), constraint):
                findings.append({
                    "package": package_name,
                    "version": package.get("version"),
                    "id": advisory.get("id", ""),
                    "severity": advisory.get("severity", "unknown"),
                    "title": advisory.get("title", ""),
                })
    return ctx.result("dependency watch complete", findings=findings, count=len(findings), packages=len(packages))


def _secret_findings(path: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [{"file": str(path), "line": 0, "kind": "unreadable", "preview": str(exc)}]
    for number, line in enumerate(text.splitlines(), 1):
        for kind, pattern in (("aws-key", AWS_RE), ("github-token", GITHUB_RE), ("private-key", PRIVATE_RE)):
            match = pattern.search(line)
            if match:
                findings.append({"file": str(path), "line": number, "kind": kind, "preview": _mask(match.group(0))})
        generic = GENERIC_RE.search(line)
        if generic:
            findings.append({"file": str(path), "line": number, "kind": "generic-secret", "preview": _mask(generic.group(1))})
        for match in ENTROPY_RE.finditer(line):
            token = match.group(0)
            if _shannon(token) >= 4.2 and not token.startswith(("http", "sha256", "sha512")):
                findings.append({"file": str(path), "line": number, "kind": "high-entropy", "preview": _mask(token)})
                break
    return findings


def cmd_secret_scan_ci(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input path is required")
    root = Path(ctx.input)
    if not root.exists():
        raise FeatureError(f"path does not exist: {root}")
    files = [root] if root.is_file() else sorted(item for item in root.rglob("*") if item.is_file())
    findings: list[dict[str, Any]] = []
    for path in files:
        findings.extend(_secret_findings(path))
    if findings:
        return ctx.fail("secret scan found potential secrets", findings=findings, count=len(findings), files=len(files))
    return ctx.result("secret scan clean", findings=[], files=len(files))


def _deep_diff(left: Any, right: Any, path: str = "$") -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    if type(left) is not type(right):
        return [{"path": path, "change": "type", "from": type(left).__name__, "to": type(right).__name__}]
    if isinstance(left, dict):
        for key in sorted(set(left) | set(right)):
            child = f"{path}.{key}"
            if key not in left:
                changes.append({"path": child, "change": "added", "to": right[key]})
            elif key not in right:
                changes.append({"path": child, "change": "removed", "from": left[key]})
            else:
                changes.extend(_deep_diff(left[key], right[key], child))
    elif isinstance(left, list):
        if len(left) != len(right):
            changes.append({"path": path, "change": "length", "from": len(left), "to": len(right)})
        for index, (old, new) in enumerate(zip(left, right)):
            changes.extend(_deep_diff(old, new, f"{path}[{index}]"))
    elif left != right:
        changes.append({"path": path, "change": "changed", "from": left, "to": right})
    return changes


def cmd_config_diff(ctx: Context) -> dict[str, Any]:
    if not ctx.input or "," not in ctx.input:
        raise FeatureError("--input must be left.json,right.json")
    left_path, right_path = (part.strip() for part in ctx.input.split(",", 1))
    left = read_json(left_path)
    right = read_json(right_path)
    changes = _deep_diff(left, right)
    return ctx.result("config diff complete", changes=changes, count=len(changes), clean=not changes)


BUILTIN_RULES = [
    {"id": "tls10", "pattern": r"ssl_protocols[^;]*TLSv1(?:\s|;|$)", "message": "TLS 1.0 is enabled", "severity": "high"},
    {"id": "server-tokens", "pattern": r"server_tokens\s+on", "message": "server_tokens exposes the nginx version", "severity": "low"},
    {"id": "autoindex", "pattern": r"autoindex\s+on", "message": "directory listing is enabled", "severity": "medium"},
    {"id": "cors-star", "pattern": r"Access-Control-Allow-Origin\s+[\"']?\*", "message": "wildcard CORS origin", "severity": "medium"},
    {"id": "world-writable", "pattern": r"chmod\s+777", "message": "world-writable permissions", "severity": "high"},
    {"id": "systemd-root", "pattern": r"^\s*User\s*=\s*root\s*$", "message": "service runs as root", "severity": "medium"},
]


def cmd_policy_lint(ctx: Context) -> dict[str, Any]:
    if not ctx.input:
        raise FeatureError("--input path is required")
    root = Path(ctx.input)
    if not root.exists():
        raise FeatureError(f"path does not exist: {root}")
    rules = list(BUILTIN_RULES)
    if ctx.value:
        try:
            custom = json.loads(ctx.value)
            rules.extend(custom if isinstance(custom, list) else custom.get("rules", []))
        except json.JSONDecodeError as exc:
            raise FeatureError("--value must be a JSON rule list") from exc
    compiled = []
    for rule in rules:
        try:
            compiled.append((rule, re.compile(str(rule.get("pattern", "")), re.MULTILINE)))
        except re.error as exc:
            raise FeatureError(f"invalid rule pattern: {rule.get('pattern')!r}: {exc}") from exc
    files = [root] if root.is_file() else sorted(item for item in root.rglob("*") if item.is_file())
    findings = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for rule, pattern in compiled:
                if pattern.search(line):
                    findings.append({"file": str(path), "line": number, "rule": rule.get("id", "custom"), "message": rule.get("message", ""), "severity": rule.get("severity", "medium")})
    return ctx.result("policy lint complete", findings=findings, count=len(findings), clean=not findings)


def cmd_docker_cleanup(ctx: Context) -> dict[str, Any]:
    command = ["docker", "system", "prune", "-af", "--volumes"]
    plan = ctx.guard_apply("docker prune")
    if plan is not None:
        return {**plan, "command": " ".join(command)}
    if str(ctx.value or "").strip().lower() != "confirm":
        return ctx.fail("refusing to prune without --value confirm", command=" ".join(command))
    result = run_process(command, timeout=300)
    if result["returncode"] != 0:
        return ctx.fail("docker prune failed", detail=result["stderr"].strip())
    return ctx.result("docker prune complete", output=result["stdout"].strip())


def cmd_image_guard(ctx: Context) -> dict[str, Any]:
    document = _doc(ctx)
    images = document.get("images", document) if isinstance(document, dict) else document
    if not isinstance(images, list):
        raise FeatureError("input must be a docker inspect image list")
    allowlist: list[str] = []
    if ctx.value:
        try:
            config = json.loads(ctx.value)
            allowlist = [str(item) for item in config.get("allowlist", [])]
        except json.JSONDecodeError as exc:
            raise FeatureError("--value must be a JSON object") from exc
    findings = []
    for image in images:
        if not isinstance(image, dict):
            continue
        tags = image.get("RepoTags") or []
        digests = image.get("RepoDigests") or []
        name = tags[0] if tags else str(image.get("Id", "unknown"))
        reasons = []
        if not any("@sha256:" in str(digest) for digest in digests):
            reasons.append("no repo digest")
        if name.endswith(":latest") or (":" not in name and tags):
            reasons.append("mutable latest tag")
        if allowlist and not any(name.startswith(prefix) for prefix in allowlist):
            reasons.append("repository not in allowlist")
        if reasons:
            findings.append({"image": name, "reasons": reasons})
    return ctx.result("image guard complete", findings=findings, count=len(findings), scanned=len(images))


def _doc(ctx: Context) -> Any:
    if ctx.input:
        return read_json(ctx.input)
    raise FeatureError("--input is required")


COMMANDS = {
    "sbom": cmd_sbom,
    "signed-release": cmd_signed_release,
    "dependency-watch": cmd_dependency_watch,
    "secret-scan-ci": cmd_secret_scan_ci,
    "config-diff": cmd_config_diff,
    "policy-lint": cmd_policy_lint,
    "docker-cleanup": cmd_docker_cleanup,
    "image-guard": cmd_image_guard,
}
