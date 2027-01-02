#!/usr/bin/env bash
# Builds the release zip from a commit: ./release.sh v0.1.0 [tree-ish, default HEAD] [output folder, default release]
# The zip needs neither Node.js nor Python: the frontend ships built, and app\python\ holds Python with the packages.
# In it is one folder, Tsumugi\, with Tsumugi.exe, README.md and app\. The first start makes data\ beside them.
# Needs git, npm, curl, zip, a python3 with pip, and Rust with: rustup target add x86_64-pc-windows-msvc
set -euo pipefail
cd "$(dirname "$0")"

python_version=3.13.17
python_sha256=9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38

version=${1:?usage: ./release.sh <version> [tree-ish] [output folder]}
tree=${2:-HEAD}
out=$(mkdir -p "${3:-release}" && cd "${3:-release}" && pwd)
name="tsumugi-$version"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

git archive --prefix="$name/" "$tree" | tar -x -C "$work"
src="$work/$name"
(cd "$src/frontend" && npm ci --no-audit --no-fund && npm run build)

top="$work/stage/Tsumugi"
stage="$top/app"
mkdir -p "$stage/frontend" "$stage/backend"
cp -R "$src/frontend/dist" "$stage/frontend/dist"
cp -R "$src/backend/"{app,main.py,frontend_stale.py,requirements.txt} "$stage/backend/"
cp -R "$src/"{tools,start.bat,start.sh,USAGE.md,CHANGELOG.md,LICENSE} "$stage/"
# the links between the files, as they lie in the zip
# docs/ is not in the zip, so the pictures come from GitHub
pictures='s#\]\((docs/images/[^)]+)\)#](https://raw.githubusercontent.com/reAlpha39/tsumugi/main/\1)#g'
sed -E -e 's#\]\((USAGE\.md|LICENSE|tools/README\.md)\)#](app/\1)#g' -e "$pictures" "$src/README.md" > "$top/README.md"
sed -E -e 's#\]\(README\.md\)#](../README.md)#g' -e "$pictures" "$src/USAGE.md" > "$stage/USAGE.md"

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

# Tsumugi.exe, and app\python\TsumugiServer.exe in place of python.exe. /STACK is python.exe's: Python counts on it.
# /Brepro leaves the build time out, so the same source gives the same file on any computer.
rm "$stage/python/python.exe" "$stage/python/pythonw.exe"
cp "$src/packaging/launcher.py" "$stage/python/"
python3 "$src/packaging/exe_resources.py" "$src/backend/app/tray.ico" "$version" "$work/app.res"
linker="$(rustc --print sysroot)/lib/rustlib/$(rustc -vV | sed -n 's/^host: //p')/bin/rust-lld"
build=(rustc --edition 2024 --target x86_64-pc-windows-msvc -C opt-level=s -C panic=abort -C strip=symbols
  -C "linker=$linker" -C link-arg=/NODEFAULTLIB -C link-arg=/DEBUG:NONE -C link-arg=/Brepro
  -C link-arg=/ENTRY:start -C link-arg=/STACK:3000000 -C link-arg="$work/app.res" "$src/packaging/host.rs")
"${build[@]}" --cfg windowed -C link-arg=/SUBSYSTEM:WINDOWS -o "$top/Tsumugi.exe"
"${build[@]}" -C link-arg=/SUBSYSTEM:CONSOLE -o "$stage/python/TsumugiServer.exe"

rm -f "$out/$name.zip"
(cd "$work/stage" && zip -qr -X "$out/$name.zip" Tsumugi)
(cd "$out" && shasum -a 256 "$name.zip" | tee "$name.zip.sha256")
