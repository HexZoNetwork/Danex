#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = ROOT / "panel_overrides/resources/scripts/components/server/files"
SCRIPTS = ROOT / "panel_overrides/resources/scripts"


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def main() -> int:
    preview = read(FILES / "preview.ts")
    for kind in ("image", "audio", "video", "pdf"):
        assert f"'{kind}'" in preview, f"preview kind missing: {kind}"

    manager = read(FILES / "FileManagerContainer.tsx")
    for token in ("Search this directory", "Filter this folder", "value={'modified'}", "visibleCount", "FilePreviewModal", "isPreviewable"):
        assert token in manager, f"file manager missing {token}"

    upload = read(FILES / "UploadButton.tsx")
    for token in ("webkitGetAsEntry", "webkitdirectory", "create-folder", "MAX_FOLDER_FILES", "UPLOAD_CONCURRENCY"):
        assert token in upload, f"folder upload missing {token}"

    editor = read(FILES / "FileEditContainer.tsx")
    for token in ("DRAFT_PREFIX", "beforeunload", "history.block", "DiffReviewModal", "editorApiRef", "dirtyRef"):
        assert token in editor, f"editor upgrade missing {token}"

    edits_api = read(SCRIPTS / "api/server/edits.ts")
    for token in ("fetchFileEditDiff", "/files/edits/${revision}"):
        assert token in edits_api, f"file edits API missing {token}"

    edits_ui = read(SCRIPTS / "components/server/activity/FileEditsContainer.tsx")
    for token in ("openDiff", "DiffReviewModal", "fetchFileEditDiff", "previous vs current"):
        assert token in edits_ui, f"file edits UI missing {token}"

    routes = read(ROOT / "panel_overrides/routes/api-client.php")
    assert "Client\\Servers\\FileController::class, 'editDiff'" in routes, "file edit diff route missing"

    styles = read(SCRIPTS / "assets/css/GlobalStylesheet.ts")
    assert "width: calc(100% - 2rem) !important" in styles, "activity page full-width rule missing"

    codemirror = read(SCRIPTS / "components/elements/CodemirrorEditor.tsx")
    for token in ("getSelection", "replaceRange", "cursorActivity", "onCursorChanged"):
        assert token in codemirror, f"editor API missing {token}"

    bridge = read(SCRIPTS / "components/ai/bridge.ts")
    for token in ("editor_selection", "editor_preview_edit", "editor_replace_selection", "editor.isDirty"):
        assert token in bridge, f"AI editor bridge missing {token}"

    tools = read(ROOT / "ai_gateway/app/tools.py")
    policy = read(ROOT / "ai_gateway/app/policy.py")
    for token in ("editor_selection", "editor_preview_edit", "editor_replace_selection"):
        assert f'"{token}"' in tools, f"AI tool missing {token}"
        assert f'"{token}"' in policy, f"AI policy missing {token}"

    print("file manager and code editor upgrades ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
