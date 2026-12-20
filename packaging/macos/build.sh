#!/bin/bash
# Build, test and package Text Evidence Inspector for macOS (Apple Silicon by default).
#
#   packaging/macos/build.sh
#
# Environment (all optional):
#   PYTHON                 Python with Tk 8.6 (default: python.org 3.12 framework build)
#   TEI_TARGET_ARCH        arm64 (default), x86_64 or universal2
#   TEI_CODESIGN_IDENTITY  "Developer ID Application: …" to sign with hardened runtime
#   TEI_NOTARY_PROFILE     notarytool keychain profile; only used with TEI_NOTARIZE=1
#   TEI_NOTARIZE           1 to submit for notarization (requires owner approval)
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT=$PWD
OUT=$ROOT/packaging/out/macos
PYTHON=${PYTHON:-/Library/Frameworks/Python.framework/Versions/3.12/bin/python3}
export TEI_TARGET_ARCH=${TEI_TARGET_ARCH:-arm64}
VERSION=$("$PYTHON" -c 'import textevidence; print(textevidence.APP_VERSION)')
APP="Text Evidence Inspector.app"
DMG="TextEvidenceInspector-$VERSION-macos-$TEI_TARGET_ARCH.dmg"
mkdir -p "$OUT"

VENV=$ROOT/packaging/out/venv-macos
if [ ! -x "$VENV/bin/python" ]; then "$PYTHON" -m venv "$VENV"; fi
"$VENV/bin/python" -m pip install --quiet -r packaging/requirements-build.txt
"$VENV/bin/python" -c 'import tkinter; assert tkinter.TkVersion >= 8.6'

echo "== tests"
"$VENV/bin/python" -m unittest 2>&1 | tail -3

echo "== pyinstaller"
"$VENV/bin/python" -m PyInstaller --noconfirm --clean --distpath "$OUT/dist" --workpath "$OUT/build" \
  packaging/TextEvidenceInspector.spec >"$OUT/pyinstaller.log" 2>&1 || { tail -40 "$OUT/pyinstaller.log"; exit 1; }
BUNDLE="$OUT/dist/$APP"
lipo -archs "$BUNDLE/Contents/MacOS/TextEvidenceInspector"

SIGNED=false
if [ -n "${TEI_CODESIGN_IDENTITY:-}" ]; then
  echo "== codesign"
  codesign --force --deep --options runtime --timestamp --sign "$TEI_CODESIGN_IDENTITY" "$BUNDLE"
  codesign --verify --deep --strict --verbose=2 "$BUNDLE"
  SIGNED=true
else
  echo "== unsigned internal build (set TEI_CODESIGN_IDENTITY to sign)"
  codesign --force --deep --sign - "$BUNDLE"   # ad-hoc, required to run on Apple Silicon
fi

echo "== dmg"
STAGE=$(mktemp -d)
cp -R "$BUNDLE" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp README.md "$STAGE/README.md"
cp docs/QUICKSTART.en.md docs/QUICKSTART.fr-CA.md "$STAGE/" 2>/dev/null || true
rm -f "$OUT/$DMG"
hdiutil create -quiet -volname "Text Evidence Inspector $VERSION" -srcfolder "$STAGE" -ov -format UDZO "$OUT/$DMG"
rm -rf "$STAGE"
if [ "$SIGNED" = true ]; then codesign --force --sign "$TEI_CODESIGN_IDENTITY" --timestamp "$OUT/$DMG"; fi

NOTARIZED=false
if [ "${TEI_NOTARIZE:-0}" = 1 ] && [ -n "${TEI_NOTARY_PROFILE:-}" ] && [ "$SIGNED" = true ]; then
  xcrun notarytool submit "$OUT/$DMG" --keychain-profile "$TEI_NOTARY_PROFILE" --wait
  xcrun stapler staple "$OUT/$DMG"
  NOTARIZED=true
fi

echo "== checksums and manifest"
cd "$OUT"
shasum -a 256 "$DMG" > SHA256SUMS
PYTHONPATH="$ROOT" "$VENV/bin/python" - "$DMG" "$SIGNED" "$NOTARIZED" <<'PY'
import json, platform, subprocess, sys, hashlib, datetime, os
dmg, signed, notarized = sys.argv[1], sys.argv[2] == "true", sys.argv[3] == "true"
def out(*cmd):
    try: return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
    except OSError: return ""
import PyInstaller, textevidence
manifest = {
  "artifact": dmg, "sha256": hashlib.sha256(open(dmg, "rb").read()).hexdigest(),
  "bytes": os.path.getsize(dmg), "version": textevidence.APP_VERSION,
  "architectures": out("lipo", "-archs", "dist/Text Evidence Inspector.app/Contents/MacOS/TextEvidenceInspector"),
  "git_commit": out("git", "rev-parse", "HEAD"), "git_dirty": bool(out("git", "status", "--porcelain")),
  "built_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
  "build_host": {"macos": platform.mac_ver()[0], "machine": platform.machine()},
  "python": platform.python_version(), "pyinstaller": PyInstaller.__version__,
  "tk": out(sys.executable, "-c", "import tkinter; print(tkinter.Tcl().eval('info patchlevel'))"),
  "signed_developer_id": signed, "notarized": notarized,
}
json.dump(manifest, open("manifest.json", "w"), indent=2); print(json.dumps(manifest, indent=2))
PY
