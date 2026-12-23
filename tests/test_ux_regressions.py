#!/usr/bin/env python3
import pathlib
import re
import subprocess
import sys
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


snippet = read("host_overrides/nginx/snippets/pteroprotect_server.conf")
assert "location ^~ /frags/assets/ {" in snippet
assert snippet.index("location ^~ /frags/assets/") < snippet.index(
    "location ~* \\.(?:css|js|mjs|map|jpg|jpeg|gif|png|webp|avif|ico|svg|woff|woff2|ttf|eot)$"
)
assert "try_files $uri $uri/ /index.php?$query_string;" in snippet

site = read("host_overrides/nginx/sites-available/pterodactyl.conf")
assert re.search(
    r"^\s*add_header\s+(?:X-Frame-Options|X-Content-Type-Options|X-XSS-Protection|"
    r"Referrer-Policy|Content-Security-Policy|Strict-Transport-Security)\b",
    site,
    re.IGNORECASE | re.MULTILINE,
) is None

setup = read("setup.sh")
assert '"${panel_dir}/frags"' in setup
assert setup.index("ensure_panel_runtime_dirs \"${PANEL_DIR}\"") < setup.index(
    "if [[ -n \"${PANEL_VERSION_BEFORE}\""
)
match = re.search(r"python3 - \"\$\{PANEL_NGINX_CONF\}\" <<'PY'\n(.*?)\nPY\n", setup, re.DOTALL)
assert match is not None
normalizer = match.group(1)
compile(normalizer, "setup-normalize-security-headers", "exec")
with tempfile.TemporaryDirectory() as tmp:
    vhost = pathlib.Path(tmp) / "pterodactyl.conf"
    vhost.write_text(
        "server {\n    add_header X-Frame-Options \"DENY\";\n"
        "    add_header Strict-Transport-Security \"max-age=1\" always;\n}\n",
        encoding="utf-8",
    )
    subprocess.run([sys.executable, "-c", normalizer, str(vhost)], check=True)
    result = vhost.read_text(encoding="utf-8")
    assert result.count("# managed by SetSecurityHeaders:") == 2
    assert not re.search(r"^\s*add_header", result, re.MULTILINE)

frag = read("panel_overrides/frags/security-headers/frag.json")
assert '"X-Frame-Options": "DENY"' in frag
assert '"SAMEORIGIN"' not in frag

assert "403" in read("panel_overrides/resources/views/errors/403.blade.php")
assert "Back to dashboard" in read("panel_overrides/resources/views/errors/403.blade.php")

page = read("panel_overrides/resources/scripts/components/dashboard/CreatePanelPage.tsx")
for text in ("Memuat opsi", "sudah dipakai", "Nama Server", "Bebas, contoh"):
    assert text not in page
assert page.index("if (!allowed) {\n            setLoading(false);") < page.index(
    "const response = await getCreatePanelOptions()"
)
assert "if (submittingRef.current) return;" in page
assert "2x selected RAM" in page
assert "one-time slot" in page
assert "to={createdIdentifier ? `/server/${createdIdentifier}` : '/servers'}" in page

controller = read("panel_overrides/app/Http/Controllers/Api/Client/CreatePanelController.php")
for text in ("Tidak ada", "tidak diizinkan", "sedang diproses", "Gagal membuat", "User tidak ditemukan"):
    assert text not in controller

frag_controller = read("panel_overrides/app/Frags/FragController.php")
assert "instanceof \\stdClass" in frag_controller
assert "->withInput()" in frag_controller
assert "old('settings', $settings)" in read(
    "panel_overrides/resources/views/admin/frags/settings.blade.php"
)

print("ux regression static checks passed")
