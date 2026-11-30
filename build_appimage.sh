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
# The image is packed by appimagetool, pinned to release 1.9.1 and checked
# against its SHA-256 before it runs. Set APPIMAGETOOL to use a copy you
# already have. appimagetool runs with --appimage-extract-and-run, so the
# build needs no FUSE (GitHub's runners have none).

set -euo pipefail

binary="${1:?usage: build_appimage.sh <ShadowSnip binary> <version> <output folder>}"
version="${2:?version, e.g. 0.24.0}"
out="${3:?output folder}"
version="${version#v}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
TOOL_SHA256="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"

[[ -x "$binary" ]] || { echo "Not an executable: $binary" >&2; exit 1; }
[[ "$version" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]] || { echo "Not a version: $version" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
app="$work/ShadowSnip.AppDir"

install -d "$app/usr/bin" "$app/gio-modules"
install -m 755 "$binary" "$app/usr/bin/ShadowSnip"
install -m 644 "$here/shadowsnip.png" "$app/shadowsnip.png"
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
  curl -fsSL -o "$tool" "$TOOL_URL"
  echo "$TOOL_SHA256  $tool" | sha256sum -c --quiet - || {
    echo "appimagetool's SHA-256 does not match the pinned one; not running it." >&2
    exit 1
  }
  chmod +x "$tool"
fi

mkdir -p "$out"
target="$(cd "$out" && pwd)/ShadowSnip-v${version}-x86_64.AppImage"
ARCH=x86_64 "$tool" --appimage-extract-and-run --no-appstream "$app" "$target" >"$work/log" 2>&1 || {
  cat "$work/log" >&2
  exit 1
}
echo "$target"
