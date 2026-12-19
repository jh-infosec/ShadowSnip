#!/usr/bin/env bash
# Builds the AppImage, for Linux outside the Debian family (0.24.0).
#
#   bash build_appimage.sh dist/ShadowSnip 0.24.0 out/
#
# makes out/ShadowSnip-v0.24.0-x86_64.AppImage: one file that runs on any
# x86_64 Linux with an X11 session, with nothing to install.
#
#   chmod +x ShadowSnip-v0.24.0-x86_64.AppImage
#   ./ShadowSnip-v0.24.0-x86_64.AppImage
#
# Inside it is the same PyInstaller binary the .deb and the .tar.gz carry,
# with the launcher, icon and menu entry beside it:
#
#   AppRun                    the launcher: keeps the system's GIO plugins away
#                             from the binary's own GLib, as the .deb's does
#   usr/bin/ShadowSnip        the program
#   gio-modules/              empty, for GIO_MODULE_DIR
#   shadowsnip.desktop, shadowsnip.png, .DirIcon
#
# The image is packed by appimagetool, pinned to release 1.9.1, with the
# AppImage runtime pinned to type2-runtime's 20251108 release (0.26.1: left to
# itself appimagetool fetches whatever is newest, at build time). Both are
# checked against their SHA-256 before use, and both downloads are retried,
# since one failed download once failed a whole release. Set APPIMAGETOOL
# and APPIMAGE_RUNTIME to use copies you already have. appimagetool runs with
# --appimage-extract-and-run, so the build needs no FUSE (GitHub's runners
# have none).

set -euo pipefail

binary="${1:?usage: build_appimage.sh <ShadowSnip binary> <version> <output folder>}"
version="${2:?version, e.g. 0.24.0}"
out="${3:?output folder}"
version="${version#v}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
TOOL_SHA256="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
RUNTIME_URL="https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64"
RUNTIME_SHA256="2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"

# fetch <url> <sha256> <file>: download with retries, and refuse a file that does not match.
fetch() {
  curl -fsSL --retry 4 --retry-delay 3 --retry-all-errors -o "$3" "$1" || {
    echo "Could not download $1" >&2
    return 1
  }
  echo "$2  $3" | sha256sum -c --quiet - || {
    echo "$(basename "$3")'s SHA-256 does not match the pinned one; not using it." >&2
    return 1
  }
}

[[ -x "$binary" ]] || { echo "Not an executable: $binary" >&2; exit 1; }
[[ "$version" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]] || { echo "Not a version: $version" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
app="$work/ShadowSnip.AppDir"

install -d "$app/usr/bin" "$app/gio-modules"
install -m 755 "$binary" "$app/usr/bin/ShadowSnip"
install -m 644 "$here/shadowsnip.png" "$app/shadowsnip.png"
install -m 644 "$here/LICENSE" "$app/LICENSE"
install -m 644 "$here/THIRD_PARTY_NOTICES.txt" "$app/THIRD_PARTY_NOTICES.txt"
ln -s shadowsnip.png "$app/.DirIcon"
touch "$app/gio-modules/.keep"

cat > "$app/AppRun" <<'LAUNCH'
#!/usr/bin/env bash
# ShadowSnip, run from the AppImage. The binary carries its own GLib, so the
# system's GIO plugins (gvfs, dconf) are kept away from it. $APPIMAGE (the
# file's own path, set by the AppImage runtime) is what ShadowSnip writes
# into its login entry and hotkeys, since this folder is gone after it exits.
here="$(dirname "$(readlink -f "$0")")"
export GIO_MODULE_DIR="$here/gio-modules"
exec "$here/usr/bin/ShadowSnip" "$@"
LAUNCH
chmod 755 "$app/AppRun"

cat > "$app/shadowsnip.desktop" <<'ENTRY'
[Desktop Entry]
Type=Application
Name=ShadowSnip
GenericName=Screenshot and pentest evidence tool
Comment=Snip, file evidence into labs, and build the writeup as you go
Exec=ShadowSnip
Icon=shadowsnip
Terminal=false
Categories=Utility;Graphics;
StartupNotify=false
ENTRY

tool="${APPIMAGETOOL:-}"
if [[ -z "$tool" ]]; then
  tool="$work/appimagetool"
  fetch "$TOOL_URL" "$TOOL_SHA256" "$tool"
  chmod +x "$tool"
fi
runtime="${APPIMAGE_RUNTIME:-}"
if [[ -z "$runtime" ]]; then
  runtime="$work/runtime-x86_64"
  fetch "$RUNTIME_URL" "$RUNTIME_SHA256" "$runtime"
fi

mkdir -p "$out"
target="$(cd "$out" && pwd)/ShadowSnip-v${version}-x86_64.AppImage"
ARCH=x86_64 "$tool" --appimage-extract-and-run --no-appstream --runtime-file "$runtime" "$app" "$target" \
  >"$work/log" 2>&1 || {
  cat "$work/log" >&2
  exit 1
}
echo "$target"
