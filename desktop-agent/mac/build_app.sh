#!/usr/bin/env bash
# Build "Palverse Agent.app" (macOS): a native SwiftUI menu-bar app (PalverseAgent.swift) + the shared core (../palverse_agent.py)
# in Resources. The app runs the core as its child, so macOS lists "Palverse Agent" in Privacy & Security, not Terminal or Python.
# The app carries its own Python (python-build-standalone, pinned below, one per CPU in Resources/python/<arch>), so users need only
# macOS 13+ (macOS 14 and later included). Building needs Xcode's command line tools (swiftc, lipo, codesign) and internet once (the Python builds are cached).
#   desktop-agent/mac/build_app.sh                 -> dist/Palverse Agent.app, Palverse-Agent-mac.zip (+ .dmg when notarized): universal
#   ARCHS=x86_64 desktop-agent/mac/build_app.sh    -> the same for Intel Macs only, Palverse-Agent-mac-intel.zip/.dmg (smaller)
#   ARCHS=arm64  desktop-agent/mac/build_app.sh    -> Apple silicon only, Palverse-Agent-mac-apple-silicon.zip/.dmg
# For tenants: sign with a Developer ID Application certificate and notarize (then no "unidentified developer" warning).
# (launcher.c is the older minimal launcher without a native UI; not used by this build.)
set -euo pipefail
cd "$(dirname "$0")/.."
VER=$(sed -nE "s/^VERSION = '([^']+)'.*/\1/p" palverse_agent.py)
ARCHS=${ARCHS:-arm64 x86_64}
case "$ARCHS" in
  "arm64 x86_64"|"x86_64 arm64") ARCHS="arm64 x86_64"; PKG=Palverse-Agent-mac ;;
  x86_64) PKG=Palverse-Agent-mac-intel ;;
  arm64)  PKG=Palverse-Agent-mac-apple-silicon ;;
  *) echo "ARCHS must be arm64, x86_64 or \"arm64 x86_64\"" >&2; exit 2 ;;
esac
APP="dist/Palverse Agent.app"; TMP=$(mktemp -d)
rm -rf "$APP"; mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
for A in $ARCHS; do
  swiftc -parse-as-library -swift-version 5 -O -target $A-apple-macos13.0 -o "$TMP/pa-$A" mac/PalverseAgent.swift mac/ControlOverlay.swift mac/Chat.swift mac/ChatStore.swift
done
lipo -create -output "$APP/Contents/MacOS/Palverse Agent" "$TMP"/pa-*; rm -rf "$TMP"
cp palverse_agent.py "$APP/Contents/Resources/palverse_agent.py"

# Python for the core: the same version as the Windows app (windows/build_app.ps1), relocatable builds checked against pinned SHA-256s
PY_TAG=20261208; PY_VER=3.14.11
PY_SHA_arm64=a69f847675d178c7569555ba9d5972eacbc35c537a9dae8cfe659aace7bff657
PY_SHA_x86_64=7edb3fba65467e121e3f95e33312b2b22ec4d4e9fdcd8b97ecb4e3ef4f03c486
CACHE=.cache/python; mkdir -p "$CACHE"
for A in $ARCHS; do
  T=$([ $A = arm64 ] && echo aarch64 || echo x86_64)
  F="$CACHE/cpython-$PY_VER+$PY_TAG-$T-apple-darwin-install_only_stripped.tar.gz"; SHA_VAR=PY_SHA_$A
  if [ ! -f "$F" ] || [ "$(shasum -a 256 "$F" | cut -d' ' -f1)" != "${!SHA_VAR}" ]; then
    curl -fsSL -o "$F.part" "https://github.com/astral-sh/python-build-standalone/releases/download/$PY_TAG/$(basename "$F" | sed 's/+/%2B/')"
    [ "$(shasum -a 256 "$F.part" | cut -d' ' -f1)" = "${!SHA_VAR}" ] || { echo "Python $A download does not match its SHA-256" >&2; rm -f "$F.part"; exit 1; }
    mv "$F.part" "$F"
  fi
  D="$APP/Contents/Resources/python/$A"; mkdir -p "$D"
  tar -xzf "$F" -C "$D" --strip-components 1
  L="$D/lib/python${PY_VER%.*}"  # trim what the core never uses (GUI toolkits, tests, pip, headers)
  rm -rf "$D/include" "$D/share" "$D/lib/pkgconfig" "$D"/lib/itcl* "$D"/lib/tcl* "$D"/lib/tk* "$D"/lib/libtcl* "$D"/lib/libtk* \
         "$L/test" "$L/idlelib" "$L/tkinter" "$L/turtledemo" "$L/ensurepip" "$L/site-packages"/pip* "$L"/lib-dynload/_tkinter* \
         "$L"/config-* 2>/dev/null || true
  find "$D" -name __pycache__ -type d -prune -exec rm -rf {} +
done
# Byte-code is compiled here, before signing, and never at run time (the app starts Python with -B): a .pyc added inside a signed
# bundle breaks its seal and macOS then says the app "is damaged". unchecked-hash: valid whatever the file dates after unzipping.
# Run a bundled Python this Mac can execute: its own CPU's, else the Intel one (on Apple silicon through Rosetta).
HOST_A=$( [ "$(uname -m)" = arm64 ] && echo arm64 || echo x86_64 ); [ -d "$APP/Contents/Resources/python/$HOST_A" ] || HOST_A=x86_64
HOST_PY=(arch "-$HOST_A" "$APP/Contents/Resources/python/$HOST_A/bin/python3")
for A in $ARCHS; do
  "${HOST_PY[@]}" -I -m compileall -q -j 0 --invalidation-mode unchecked-hash "$APP/Contents/Resources/python/$A/lib/python${PY_VER%.*}" >/dev/null
done
cp mac/AppIcon.icns mac/MenuIcon.png mac/MenuIcon@2x.png "$APP/Contents/Resources/"  # from mac/make_icons.py
cat > "$APP/Contents/Info.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
 <key>CFBundleName</key><string>Palverse Agent</string>
 <key>CFBundleDisplayName</key><string>Palverse Agent</string>
 <key>CFBundleIdentifier</key><string>io.palverse.agent</string>
 <key>CFBundleExecutable</key><string>Palverse Agent</string>
 <key>CFBundleIconFile</key><string>AppIcon</string>
 <key>CFBundlePackageType</key><string>APPL</string>
 <key>CFBundleShortVersionString</key><string>$VER</string>
 <key>CFBundleVersion</key><string>$VER</string>
 <key>LSMinimumSystemVersion</key><string>13.0</string>
 <key>LSUIElement</key><true/>
 <key>NSAppleEventsUsageDescription</key><string>Palverse Agent shows you a dialog before an agent uses this computer.</string>
</dict></plist>
PL
# Signing. Only a Developer ID Application certificate + notarization opens on other Macs: Gatekeeper rejects Apple Development
# ("can't be opened") and ad hoc builds. SIGN_ID overrides; else Developer ID, else Apple Development (this Mac only). A stable
# identity also keeps macOS's permissions (Accessibility, Screen Recording) across rebuilds.
SIGN_ID=${SIGN_ID:-$(security find-identity -v -p codesigning | sed -nE 's/.*"(Developer ID Application:[^"]*)".*/\1/p' | head -1)}
SIGN_ID=${SIGN_ID:-$(security find-identity -v -p codesigning | sed -nE 's/.*"(Apple Development:[^"]*)".*/\1/p' | head -1)}
case "$SIGN_ID" in
  "Developer ID Application:"*) SIGN_OPTS=(--options runtime --timestamp); DIST=1 ;;  # hardened runtime + timestamp: notarization needs both
  *) SIGN_OPTS=(--timestamp=none); DIST=0 ;;
esac
# No extended attributes in the bundle (com.apple.provenance and the like): a zip would carry them as ._ files, and Finder's
# Archive Utility writes those for symlinks (python/*/bin/python3 ...) as real files, which breaks the seal ("is damaged").
xattr -crs "$APP" 2>/dev/null || true
# every binary of the bundled Python first (codesign --deep does not reach loose files in Resources), then the app
find "$APP/Contents/Resources/python" -type f \( -perm -u+x -o -name '*.so' -o -name '*.dylib' \) -print0 |
  while IFS= read -r -d '' f; do
    if file -b "$f" | grep -q Mach-O; then codesign --force "${SIGN_OPTS[@]}" --sign "${SIGN_ID:--}" "$f"; fi
  done
codesign --force "${SIGN_OPTS[@]}" --sign "${SIGN_ID:--}" "$APP"
codesign --verify --deep --strict "$APP"
echo "Signed with: ${SIGN_ID:-ad hoc (permissions reset on every rebuild)}"
# Notarize (Developer ID only): NOTARY_PROFILE names a profile saved once with
#   xcrun notarytool store-credentials palverse --key AuthKey_<id>.p8 --key-id <id> --issuer <issuer-uuid>
if [ "$DIST" = 1 ] && [ -n "${NOTARY_PROFILE:-}" ]; then
  (cd dist && rm -f notarize.zip && ditto -c -k --norsrc --noextattr --noqtn --keepParent "Palverse Agent.app" notarize.zip)
  xcrun notarytool submit dist/notarize.zip --keychain-profile "$NOTARY_PROFILE" --wait
  rm -f dist/notarize.zip
  xcrun stapler staple "$APP"
  spctl -a -t exec -vv "$APP"
elif [ "$DIST" = 1 ]; then echo "Not notarized (set NOTARY_PROFILE): other Macs will refuse to open it." >&2
else echo "Not a Developer ID signature: only this Mac will open the app; other Macs say it can't be opened." >&2
fi
(cd dist && rm -f $PKG.zip && ditto -c -k --norsrc --noextattr --noqtn --keepParent "Palverse Agent.app" $PKG.zip)
# Disk image: macOS mounts it as is, with no unzip step that can alter the bundle. Signed and notarized like the app.
if [ "$DIST" = 1 ] && [ -n "${NOTARY_PROFILE:-}" ]; then
  STAGE=$(mktemp -d); ditto "$APP" "$STAGE/Palverse Agent.app"; ln -s /Applications "$STAGE/Applications"
  rm -f dist/$PKG.dmg
  hdiutil create -quiet -volname "Palverse Agent" -srcfolder "$STAGE" -fs HFS+ -format UDZO -ov dist/$PKG.dmg
  rm -r "$STAGE"
  codesign --force --timestamp --sign "$SIGN_ID" dist/$PKG.dmg
  xcrun notarytool submit dist/$PKG.dmg --keychain-profile "$NOTARY_PROFILE" --wait
  xcrun stapler staple dist/$PKG.dmg
  spctl -a -t open --context context:primary-signature -vv dist/$PKG.dmg
fi
echo "Built $APP ($VER, $ARCHS) and dist/$PKG.zip: move it to /Applications, then open it (menu-bar icon → Settings…)."
