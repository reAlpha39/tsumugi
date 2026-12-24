#!/usr/bin/env bash
# Builds the release zip from a commit: ./release.sh v0.1.0 [tree-ish, default HEAD] [output folder, default release]
# The zip needs neither Node.js nor Python: the frontend ships built, and python\ holds Python with the packages.
# Needs git, npm, curl, zip, and a python3 with pip.
set -euo pipefail
cd "$(dirname "$0")"

python_version=3.13.17
python_sha256=9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38
distlib="distlib==0.4.0 --hash=sha256:9659f7d87e46584a30b5780e43ac7a2143098441670ff0a49d5f9034c54a6c16"

version=${1:?usage: ./release.sh <version> [tree-ish] [output folder]}
tree=${2:-HEAD}
out=$(mkdir -p "${3:-release}" && cd "${3:-release}" && pwd)
name="tsumugi-$version"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

git archive --prefix="$name/" "$tree" | tar -x -C "$work"
src="$work/$name"
(cd "$src/frontend" && npm ci --no-audit --no-fund && npm run build)

stage="$work/stage/$name"
mkdir -p "$stage/frontend" "$stage/backend"
cp -R "$src/frontend/dist" "$stage/frontend/dist"
cp -R "$src/backend/"{app,main.py,frontend_stale.py,requirements.txt} "$stage/backend/"
cp -R "$src/"{tools,start.bat,start.sh,README.md,USAGE.md,CHANGELOG.md,LICENSE} "$stage/"

# python\: the embeddable Python with the packages. Its ._pth file is the whole import path, relative to python\.
curl -fsSL --retry 3 -o "$work/python.zip" \
  "https://www.python.org/ftp/python/$python_version/python-$python_version-embed-amd64.zip"
echo "$python_sha256  $work/python.zip" | shasum -a 256 -c -
unzip -q "$work/python.zip" -d "$stage/python"
printf '%s\r\n' python313.zip . 'Lib\site-packages' '..\backend' > "$stage/python/python313._pth"
pip=(python3 -m pip install --quiet --disable-pip-version-check --no-deps --no-compile --require-hashes)
"${pip[@]}" --only-binary :all: --platform win_amd64 --python-version 3.13 --implementation cp \
  --target "$stage/python/Lib/site-packages" -r "$src/packaging/requirements-windows.txt"
rm -rf "$stage/python/Lib/site-packages/bin"  # macOS launchers of the packages' commands

# Tsumugi.exe: distlib's windowless launcher with our icon, the interpreter it starts, and a zip with our __main__.py
echo "$distlib" > "$work/distlib.txt"
"${pip[@]}" --target "$work/distlib" -r "$work/distlib.txt"
cp "$src/packaging/launcher.py" "$work/__main__.py"
(cd "$work" && zip -q -X main.zip __main__.py)
python3 "$src/packaging/exe_icon.py" "$work/distlib/distlib/w64.exe" "$src/backend/app/tray.ico" "$work/launcher.exe"
{ cat "$work/launcher.exe"; printf '#!"<launcher_dir>\\python\\pythonw.exe"\r\n'; cat "$work/main.zip"; } > "$stage/Tsumugi.exe"
cp "$work/distlib/"distlib-*.dist-info/LICENSE.txt "$stage/python/LICENSE-distlib-launcher.txt"

rm -f "$out/$name.zip"
(cd "$work/stage" && zip -qr -X "$out/$name.zip" "$name")
(cd "$out" && shasum -a 256 "$name.zip" | tee "$name.zip.sha256")
