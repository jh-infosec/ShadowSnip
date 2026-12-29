#!/usr/bin/env bash
# Builds dist/ShadowSnip (one file) and dist/folder/ShadowSnip (a folder) for
# Linux inside Ubuntu 22.04 (0.44.9).
#
#   docker run --rm -v "$PWD":/src -w /src ubuntu:22.04 bash build_linux.sh
#
# A program built on a newer Linux does not start on an older one: it asks
# for a newer glibc than is there. Built here it starts on Ubuntu 22.04,
# Debian 12, Mint 21 and anything newer. A container rather than GitHub's own
# 22.04 machines, which go away in April 2027.
#
# It is for the GitHub workflow and for making a release by hand. To build for
# your own computer, `pyinstaller ShadowSnip.spec` is enough (BUILD.md).

set -euo pipefail

export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
apt-get update -q
# What PyInstaller finds here it packs into the program, so everything Qt's
# window and video plugins link to has to be present.
apt-get install -y -q --no-install-recommends \
  python3 python3-venv libpython3.10 binutils ca-certificates \
  libegl1 libgl1 libglib2.0-0 libfontconfig1 libdbus-1-3 \
  libpulse0 libva2 libva-drm2 \
  libxkbcommon0 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 \
  libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 \
  libxcb-shape0 libxcb-sync1 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1

python3 -m venv /tmp/build-venv
/tmp/build-venv/bin/pip install -q -r requirements.txt pyinstaller
/tmp/build-venv/bin/pyinstaller --clean ShadowSnip.spec
# 1.6.0: and not packed into one file, for the .deb: it opens sooner.
SHADOWSNIP_FOLDER=1 /tmp/build-venv/bin/pyinstaller --distpath dist/folder ShadowSnip.spec

# The container runs as root: hand what it made to whoever owns the folder.
chown -R "$(stat -c %u:%g .)" build dist
