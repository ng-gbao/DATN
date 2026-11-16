#!/usr/bin/env bash
# Unprivileged VM setup. Uses authenticated distro package metadata; no package install.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPYCACHEPREFIX="$PWD/.local/cache/python"
export UV_CACHE_DIR="$PWD/.local/cache/uv"
umask 077
mkdir -p .tools .local/downloads .local/reports .local/cache
if ! [ -x .tools/uv ]; then
python3 - <<'PY'
import hashlib,io,json,pathlib,platform,urllib.request,zipfile
arch={"x86_64":"x86_64","aarch64":"aarch64"}[platform.machine()]
meta=json.load(urllib.request.urlopen("https://pypi.org/pypi/uv/json"))
item=next(x for x in meta["urls"] if f"manylinux_2_17_{arch}" in x["filename"])
data=urllib.request.urlopen(item["url"]).read()
assert hashlib.sha256(data).hexdigest()==item["digests"]["sha256"]
archive=zipfile.ZipFile(io.BytesIO(data))
member=next(n for n in archive.namelist() if n.endswith("/uv"))
path=pathlib.Path(".tools/uv");path.write_bytes(archive.read(member));path.chmod(0o755)
PY
fi
.tools/uv python install 3.13.5
if ! [ -x .venv/bin/python ]; then
    .tools/uv venv --python 3.13.5 --seed .venv
fi
.tools/uv pip install --python .venv/bin/python -r requirements.lock
if ! command -v mosquitto >/dev/null && ! [ -x .tools/mosquitto/usr/sbin/mosquitto ]; then
    (cd .local/downloads && apt download mosquitto libmosquitto1 libdlt3 libwebsockets19t64)
    for package in .local/downloads/*.deb; do dpkg-deb -x "$package" .tools/mosquitto; done
fi
if ! [ -f .local/runtime/credentials.json ]; then .venv/bin/python scripts/provision.py; fi
chmod 600 config/*.acl
.venv/bin/python -m pip check
