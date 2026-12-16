#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
FRAGS = ROOT / "panel_overrides/app/Frags"
SDK = ROOT.parent / "SDK-Danex"


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def write_frag(root: pathlib.Path, name: str, manifest: dict, files: dict[str, str] | None = None) -> pathlib.Path:
    directory = root / name
    directory.mkdir()
    (directory / "frag.json").write_text(json.dumps(manifest), encoding="utf-8")
    for relative, contents in (files or {}).items():
        target = directory / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents, encoding="utf-8")
    return directory


def base_manifest(name: str, **overrides: object) -> dict:
    manifest = {
        "id": name,
        "name": name.replace("-", " ").title(),
        "version": "1.0.0",
        "schemaVersion": 2,
        "type": "plugin",
        "capabilities": ["assets"],
        "assets": {"css": ["style.css"]},
    }
    manifest.update(overrides)
    return manifest


def php_validate(paths: list[pathlib.Path]) -> list[dict]:
    php = shutil.which("php")
    if php is None:
        raise RuntimeError("php is required for the Frag validator test")
    validator = FRAGS / "FragValidator.php"
    code = r'''
require $argv[1];
$validator = new Pterodactyl\Frags\FragValidator(false);
$out = [];
foreach (array_slice($argv, 2) as $directory) {
    $result = $validator->validate($directory);
    $out[] = ['ok' => $result['ok'], 'errors' => $result['errors'], 'warnings' => $result['warnings']];
}
echo json_encode($out);
'''
    result = subprocess.run(
        [php, "-d", "display_errors=1", "-r", code, str(validator), *[str(path) for path in paths]],
        check=True,
        text=True,
        capture_output=True,
    )
    return json.loads(result.stdout)


def main() -> int:
    validator = read(FRAGS / "FragValidator.php")
    manager = read(FRAGS / "FragManager.php")
    controller = read(FRAGS / "FragController.php")
    frag = read(FRAGS / "Frag.php")

    for token in (
        "SCHEMA_VERSION = 2",
        "SUPPORTED_SCHEMAS = [1, 2]",
        "'routes.client'",
        "'routes.public'",
        "'lifecycle'",
        "'migrations'",
        "'commands'",
        "REQUIREMENT_PATTERN = '/^(?:>=|<=|>|<|=|\\^|~)?",
        "schemaVersion 2 manifest must declare the",
    ):
        assert token in validator, f"panel validator missing {token}"

    for token in ("enabledDependents", "Cannot remove", "rollbackInstall", "runLifecycle", "runMigrations"):
        assert token in manager, f"panel manager missing {token}"
    assert "BinaryFileResponse" in controller, "panel export must return a binary response"
    assert "routesFile" in frag and "capabilities()" in frag, "panel Frag must expose scoped routes and capabilities"

    if SDK.is_dir():
        sdk_manifest = read(SDK / "lib/manifest.js")
        for token in (
            "export const SCHEMA_VERSION = 2",
            "export const SUPPORTED_SCHEMAS = [1, 2]",
            "'routes.admin'",
            "'routes.client'",
            "'routes.public'",
            "'lifecycle'",
            "'migrations'",
            "'commands'",
            "export const CAPABILITIES",
            "const REQUIREMENT_PATTERN = /^(?:>=|<=|>|<|=|\\^|~)?",
        ):
            assert token in sdk_manifest, f"SDK manifest missing {token}"
        for token in ("export const COMPATIBILITY_MATRIX", "export function inferCapabilities", "export function migrateManifest"):
            assert token in sdk_manifest, f"SDK manifest missing {token}"
        sdk_install = read(SDK / "lib/install.js")
        assert "export function planInstall" in sdk_install, "SDK install missing planInstall"
        sdk_pack = read(SDK / "lib/pack.js")
        assert "export function inventoryFrag" in sdk_pack, "SDK pack missing inventoryFrag"

    with tempfile.TemporaryDirectory(prefix="danex-frags-test-") as temporary:
        root = pathlib.Path(temporary)
        ok = write_frag(root, "v2-ok", base_manifest("v2-ok"), {"style.css": "body{}"})
        missing = write_frag(root, "v2-missing", base_manifest("v2-missing", capabilities=[]), {"style.css": "body{}"})
        ranged = write_frag(
            root,
            "v2-range",
            base_manifest("v2-range", requires={"danex": ">=1.0.0 <2.0.0"}),
            {"style.css": "body{}"},
        )
        scoped = write_frag(
            root,
            "v2-scoped",
            base_manifest(
                "v2-scoped",
                capabilities=["assets", "routes.admin", "routes.public"],
                routes={"admin": "routes/admin.php", "public": "routes/public.php"},
            ),
            {"style.css": "body{}", "routes/admin.php": "<?php\n", "routes/public.php": "<?php\n"},
        )
        unknown = write_frag(
            root,
            "v2-unknown",
            base_manifest("v2-unknown", capabilities=["assets", "telepathy"]),
            {"style.css": "body{}"},
        )
        lifecycle = write_frag(
            root,
            "v2-lifecycle",
            base_manifest(
                "v2-lifecycle",
                capabilities=["assets", "settings", "lifecycle", "migrations", "commands"],
                settingsSchema={"token": {"type": "string", "secret": True, "required": True}},
                lifecycle={"install": "lifecycle/install.php", "health": "lifecycle/health.php"},
                migrations=["migrations/001_init.php"],
                commands=["commands/cleanup.php"],
            ),
            {
                "style.css": "body{}",
                "lifecycle/install.php": "<?php\n",
                "lifecycle/health.php": "<?php\nreturn true;\n",
                "migrations/001_init.php": "<?php\n",
                "commands/cleanup.php": "<?php\n",
            },
        )
        undeclared = write_frag(
            root,
            "v2-undeclared",
            base_manifest(
                "v2-undeclared",
                capabilities=["assets"],
                lifecycle={"install": "lifecycle/install.php"},
            ),
            {"style.css": "body{}", "lifecycle/install.php": "<?php\n"},
        )
        escape = write_frag(
            root,
            "v2-escape",
            base_manifest(
                "v2-escape",
                capabilities=["assets", "inject"],
                inject={"head": ["../outside.html"]},
            ),
            {"style.css": "body{}"},
        )

        results = php_validate([ok, missing, ranged, scoped, unknown, lifecycle, undeclared, escape])
        assert results[0]["ok"] is True, results[0]
        assert results[1]["ok"] is False and any("assets" in error for error in results[1]["errors"]), results[1]
        assert results[2]["ok"] is True, results[2]
        assert results[3]["ok"] is True, results[3]
        assert results[4]["ok"] is False and any("telepathy" in error for error in results[4]["errors"]), results[4]
        assert results[5]["ok"] is True, results[5]
        assert results[6]["ok"] is False and any("lifecycle" in error for error in results[6]["errors"]), results[6]
        assert results[7]["ok"] is False and any("unsafe" in error for error in results[7]["errors"]), results[7]

        fixture_path = SDK / "test/fixtures/parity.json"
        if fixture_path.is_file():
            cases = json.loads(read(fixture_path))["cases"]
            assert len(cases) >= 8, "expected at least 8 shared parity fixtures"
            parity_root = root / "parity"
            parity_root.mkdir()
            directories = [
                write_frag(parity_root, case["manifest"]["id"], case["manifest"], case.get("files", {}))
                for case in cases
            ]
            parity = php_validate(directories)
            for case, outcome in zip(cases, parity):
                assert outcome["ok"] is case["ok"], (
                    f"parity fixture {case['name']} disagreed: panel ok={outcome['ok']} "
                    f"errors={outcome['errors']}"
                )
                if not case["ok"]:
                    needle = case["error"]
                    assert any(needle in error for error in outcome["errors"]), (
                        f"parity fixture {case['name']} expected {needle!r}, got {outcome['errors']}"
                    )

    print("frags schema v2, capabilities, routes, lifecycle, and SDK parity ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
