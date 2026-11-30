#!/usr/bin/env bash
# Makes the key that signs ShadowSnip's apt repository (0.24.0). Run it once.
#
#   bash make_apt_key.sh
#
# Works on Kali/Linux, or in Git Bash on Windows (Git for Windows has gpg).
# It makes an ed25519 signing key in a throwaway keyring, so your own
# keyring is not touched, and writes the private half to
#
#   shadowsnip-apt-signing-key.asc
#
# Then:
#   1. GitHub > the ShadowSnip repo > Settings > Secrets and variables >
#      Actions > New repository secret. Name: APT_SIGNING_KEY. Value: the
#      whole of that file, from -----BEGIN to -----END.
#   2. Keep a copy somewhere safe (your password manager), then delete the
#      file. Anyone with it can sign packages apt will trust as ShadowSnip.
#
# The key has no passphrase: GitHub keeps the secret encrypted and only the
# release job can read it. If it is ever lost, make a new one the same way;
# everyone using the repository then fetches the new public key once (the
# curl line on the repository page).

set -euo pipefail

out="shadowsnip-apt-signing-key.asc"
[[ -e "$out" ]] && { echo "$out already exists; move it away first." >&2; exit 1; }
command -v gpg >/dev/null || { echo "gpg is needed (sudo apt install gnupg)." >&2; exit 1; }

home="$(mktemp -d)"
trap 'rm -rf "$home"' EXIT
chmod 700 "$home"
export GNUPGHOME="$home"

gpg --batch --quiet --passphrase '' \
  --quick-gen-key "ShadowSnip apt repository <jh-infosec@users.noreply.github.com>" ed25519 sign never
fingerprint="$(gpg --with-colons --list-secret-keys | awk -F: '$1 == "fpr" { print $10; exit }')"

umask 077
gpg --batch --armor --export-secret-keys "$fingerprint" > "$out"

echo "Signing key made: $fingerprint"
echo "Private key written to $out"
echo
echo "Next: add it as the APT_SIGNING_KEY secret on GitHub (see the top of this"
echo "script), keep a copy in your password manager, and delete $out."
