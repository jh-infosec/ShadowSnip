#!/usr/bin/env bash
# Builds the Kali / Debian / Ubuntu package from a release build (0.20.0).
#
#   bash build_deb.sh dist/folder/ShadowSnip 0.20.0 out/
#
# makes out/shadowsnip_0.20.0_amd64.deb, which installs:
#
#   /opt/shadowsnip/ShadowSnip                       the program (PyInstaller)
#   /opt/shadowsnip/ShadowSnip-files/                what it needs, unpacked (1.6.0), so it
#                                                    opens sooner. A one-file build has none
#   /opt/shadowsnip/gio-modules/                     empty: see install.sh on GIO modules
#   /usr/bin/shadowsnip                              the command, the same launcher install.sh writes
#   /usr/share/applications/shadowsnip.desktop       the applications menu entry
#   /usr/share/icons/hicolor/256x256/apps/shadowsnip.png
#
# Install it with   sudo apt install ./shadowsnip_0.20.0_amd64.deb
# (apt, not dpkg -i, so the system packages it needs come with it), and
# remove it with   sudo apt remove shadowsnip   (snips and labs are kept).
# Starting at login stays a per-user choice: Settings > Appearance.
#
# The GitHub workflow runs this for every release; it needs dpkg-deb, which
# every Debian-family system has.

set -euo pipefail

binary="${1:?usage: build_deb.sh <ShadowSnip folder or binary> <version> <output folder>}"
version="${2:?version, e.g. 0.20.0}"
out="${3:?output folder}"
version="${version#v}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

files=""
if [[ -d "$binary" ]]; then
  files="$binary/ShadowSnip-files"
  binary="$binary/ShadowSnip"
  [[ -d "$files" ]] || { echo "Not a folder build: no $files" >&2; exit 1; }
fi
[[ -x "$binary" && -f "$binary" ]] || { echo "Not an executable: $binary" >&2; exit 1; }
[[ "$version" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]] || { echo "Not a version: $version" >&2; exit 1; }

root="$(mktemp -d)"
chmod 755 "$root"
trap 'rm -rf "$root"' EXIT

install -d "$root/DEBIAN" "$root/opt/shadowsnip/gio-modules" "$root/usr/bin" \
  "$root/usr/share/applications" "$root/usr/share/icons/hicolor/256x256/apps" \
  "$root/usr/share/doc/shadowsnip"
install -m 755 "$binary" "$root/opt/shadowsnip/ShadowSnip"
if [[ -n "$files" ]]; then
  cp -a "$files" "$root/opt/shadowsnip/ShadowSnip-files"
  chmod -R u+rwX,go+rX,go-w "$root/opt/shadowsnip/ShadowSnip-files"
fi
install -m 644 "$here/shadowsnip.png" "$root/usr/share/icons/hicolor/256x256/apps/shadowsnip.png"
install -m 644 "$here/README.md" "$root/usr/share/doc/shadowsnip/README.md"
install -m 644 "$here/LICENSE" "$root/usr/share/doc/shadowsnip/LICENSE"
install -m 644 "$here/THIRD_PARTY_NOTICES.txt" "$root/usr/share/doc/shadowsnip/THIRD_PARTY_NOTICES.txt"
touch "$root/opt/shadowsnip/gio-modules/.keep"

cat > "$root/usr/bin/shadowsnip" <<'LAUNCH'
#!/usr/bin/env bash
# ShadowSnip, installed from the .deb. The binary carries its own GLib, so
# the system's GIO plugins (gvfs, dconf) are kept away from it.
export GIO_MODULE_DIR=/opt/shadowsnip/gio-modules
exec /opt/shadowsnip/ShadowSnip "$@"
LAUNCH
chmod 755 "$root/usr/bin/shadowsnip"

cat > "$root/usr/share/applications/shadowsnip.desktop" <<'ENTRY'
[Desktop Entry]
Type=Application
Name=ShadowSnip
GenericName=Screenshot and pentest evidence tool
Comment=Snip, file evidence into labs, and build the writeup as you go
Exec=/usr/bin/shadowsnip
Icon=shadowsnip
Terminal=false
Categories=Utility;Graphics;Security;
StartupNotify=false
ENTRY

cat > "$root/usr/share/doc/shadowsnip/copyright" <<'COPY'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: ShadowSnip
Source: https://github.com/jh-infosec/ShadowSnip

Files: *
Copyright: 2026 JHinfosec
License: GPL-3.0-or-later
 On Debian systems, the full text is in /usr/share/common-licenses/GPL-3,
 and it is also in /usr/share/doc/shadowsnip/LICENSE.

Files: cvss.py
Copyright: FIRST, Red Hat, and contributors (CVSS 4.0 scoring tables)
License: BSD-2-Clause
 Ported from github.com/FIRSTdotorg/cvss-v4-calculator. The full notice is
 in /usr/share/doc/shadowsnip/THIRD_PARTY_NOTICES.txt.
COPY

size_kb="$(du -sk "$root" | cut -f1)"
cat > "$root/DEBIAN/control" <<CONTROL
Package: shadowsnip
Version: $version
Section: graphics
Priority: optional
Architecture: amd64
Installed-Size: $size_kb
Depends: libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxkbcommon-x11-0, libegl1, libxkbcommon0, libfontconfig1, libdbus-1-3, libpulse0, libva2, libva-drm2, x11-utils
Recommends: tesseract-ocr, gstreamer1.0-pipewire
Maintainer: jh-infosec <jh-infosec@users.noreply.github.com>
Homepage: https://github.com/jh-infosec/ShadowSnip
Description: Snipping tool for pentest evidence
 Snips are compressed to the clipboard, marked up and redacted in place,
 numbered and filed by section into a lab.md report you can paste straight
 into a writeup. Video clips, findings with CVSS, HTML, Word and PDF
 reports, and encrypted labs. Needs an X11 session (Kali's Xfce is X11).
CONTROL

cat > "$root/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
POST
chmod 755 "$root/DEBIAN/postinst"

mkdir -p "$out"
target="$out/shadowsnip_${version}_amd64.deb"
dpkg-deb --root-owner-group --build "$root" "$target" >/dev/null
echo "$target"
