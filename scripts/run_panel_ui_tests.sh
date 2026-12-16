#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PANEL_DIR="${1:-}"
if [[ -z "${PANEL_DIR}" ]]; then
    if [[ -d "${HOME}/devdanex/panel/node_modules" ]]; then
        PANEL_DIR="${HOME}/devdanex/panel"
    else
        PANEL_DIR="${ROOT_DIR}/panel_overrides"
    fi
fi

log() { printf '[panel-ui] %s\n' "$*"; }

for test_file in "${ROOT_DIR}"/tests/*.cjs; do
    [[ -f "${test_file}" ]] || continue
    log "node $(basename "${test_file}")"
    node "${test_file}"
done

for test_file in "${ROOT_DIR}"/tests/file_revisions.php "${ROOT_DIR}"/tests/chunk_upload.php; do
    [[ -f "${test_file}" ]] || continue
    log "php $(basename "${test_file}")"
    php -d zend.assertions=1 -d assert.exception=1 "${test_file}"
done

if [[ ! -d "${PANEL_DIR}/node_modules" ]]; then
    echo "[panel-ui] node_modules missing in ${PANEL_DIR}; run corepack yarn install --frozen-lockfile" >&2
    exit 1
fi

log "jest ${PANEL_DIR}"
cd "${PANEL_DIR}"
node node_modules/jest/bin/jest.js --ci --runInBand
