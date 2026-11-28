#!/usr/bin/env bash
# Safe restore helper for Danex Undo. Runs as root; all paths are validated again here.
set -euo pipefail

fail() {
    printf 'restore_failed: %s\n' "$1" >&2
    exit 1
}

SOURCE=""
TARGET=""
VOLUME_ROOT=""
QUARANTINE_ROOT=""
EXPECTED_SIZE=""
EXPECTED_SHA=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --source) SOURCE="${2:-}"; shift 2 ;;
        --target) TARGET="${2:-}"; shift 2 ;;
        --volume-root) VOLUME_ROOT="${2:-}"; shift 2 ;;
        --quarantine-root) QUARANTINE_ROOT="${2:-}"; shift 2 ;;
        --expected-size) EXPECTED_SIZE="${2:-}"; shift 2 ;;
        --expected-sha256) EXPECTED_SHA="${2:-}"; shift 2 ;;
        *) fail "unknown argument: $1" ;;
    esac
done

[[ -n "$SOURCE" && -n "$TARGET" && -n "$VOLUME_ROOT" && -n "$QUARANTINE_ROOT" ]] || fail "missing required paths"
[[ "$EXPECTED_SIZE" =~ ^[0-9]+$ ]] || fail "invalid expected size"
[[ "$EXPECTED_SHA" =~ ^[a-f0-9]{64}$ || -z "$EXPECTED_SHA" ]] || fail "invalid expected sha256"

VOLUME_ROOT="${VOLUME_ROOT%/}"
QUARANTINE_ROOT="${QUARANTINE_ROOT%/}"

confined() {
    local path="$1" root="$2"
    [[ "$path" == "$root/"* ]] || return 1
    [[ "$path" != *"/../"* && "$path" != *"/.." && "$path" != *"/./"* ]] || return 1
    return 0
}

confined "$SOURCE" "$QUARANTINE_ROOT" || fail "source is outside quarantine root"
confined "$TARGET" "$VOLUME_ROOT" || fail "target is outside volume root"
[[ "$SOURCE" != *$'\n'* && "$TARGET" != *$'\n'* ]] || fail "path contains newline"

[[ -f "$SOURCE" && ! -L "$SOURCE" ]] || fail "source is not a regular file"
[[ ! -e "$TARGET" && ! -L "$TARGET" ]] || fail "target already exists"

SOURCE_REAL="$(realpath -e -- "$SOURCE")" || fail "source realpath failed"
TARGET_PARENT="$(dirname -- "$TARGET")"
TARGET_REAL_PARENT="$(realpath -m -- "$TARGET_PARENT")" || fail "target parent realpath failed"
VOLUME_REAL="$(realpath -m -- "$VOLUME_ROOT")" || fail "volume root realpath failed"
[[ "$TARGET_REAL_PARENT" == "$VOLUME_REAL/"* ]] || fail "target parent escapes volume root"
TARGET_REAL="$TARGET_REAL_PARENT/$(basename -- "$TARGET")"
[[ "$SOURCE_REAL" == "$(realpath -m -- "$QUARANTINE_ROOT")/"* ]] || fail "source realpath escapes quarantine root"

chattr -i -- "$SOURCE_REAL" >/dev/null 2>&1 || true
chmod 0600 -- "$SOURCE_REAL" >/dev/null 2>&1 || true

SOURCE_SIZE="$(stat -c '%s' -- "$SOURCE_REAL")"
[[ "$SOURCE_SIZE" == "$EXPECTED_SIZE" ]] || fail "source size does not match ledger"
if [[ -n "$EXPECTED_SHA" ]]; then
    SOURCE_SHA="$(sha256sum -- "$SOURCE_REAL" | awk '{print $1}')"
    [[ "$SOURCE_SHA" == "$EXPECTED_SHA" ]] || fail "source hash does not match ledger"
fi

SOURCE_DEV="$(stat -c '%d' -- "$SOURCE_REAL")"
if ! mkdir -p -- "$TARGET_REAL_PARENT" 2>/dev/null; then
    fail "cannot create target directory"
fi
[[ -d "$TARGET_REAL_PARENT" && ! -L "$TARGET_REAL_PARENT" ]] || fail "target parent is not a real directory"
PARENT_DEV="$(stat -c '%d' -- "$TARGET_REAL_PARENT")"
[[ "$SOURCE_DEV" == "$PARENT_DEV" ]] || fail "source and target are on different filesystems"

TMP="$(mktemp "${TARGET_REAL_PARENT}/.danex-restore.XXXXXX")" || fail "cannot create staging file"
cleanup() { rm -f -- "$TMP" 2>/dev/null || true; }
trap cleanup EXIT

cp --reflink=auto --preserve=mode,timestamps -- "$SOURCE_REAL" "$TMP" || fail "staging copy failed"
chmod 0644 -- "$TMP" || fail "staging chmod failed"
if [[ -n "$EXPECTED_SHA" ]]; then
    TMP_SHA="$(sha256sum -- "$TMP" | awk '{print $1}')"
    [[ "$TMP_SHA" == "$EXPECTED_SHA" ]] || fail "staged hash mismatch"
fi
[[ "$(stat -c '%s' -- "$TMP")" == "$EXPECTED_SIZE" ]] || fail "staged size mismatch"

ln -- "$TMP" "$TARGET_REAL" || fail "final link failed"
rm -f -- "$TMP" || true
[[ -f "$TARGET_REAL" && ! -L "$TARGET_REAL" ]] || fail "restored target is not a regular file"
[[ "$(stat -c '%s' -- "$TARGET_REAL")" == "$EXPECTED_SIZE" ]] || fail "restored size mismatch"

rm -f -- "$SOURCE_REAL" || fail "could not remove quarantine source"

printf 'restored: %s\n' "$TARGET_REAL"
