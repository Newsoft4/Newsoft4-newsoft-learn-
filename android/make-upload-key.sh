#!/usr/bin/env bash
# Run once, on your own computer (needs Java's keytool). Makes the upload key
# that proves to Google Play that new versions come from Newsoft.
# Keep upload.jks and its password in two safe places. Never put them on
# GitHub (this repository is public), in email or in a chat.
set -euo pipefail
OUT="${1:-$HOME/learn-app-upload.jks}"
[ ! -e "$OUT" ] || { echo "$OUT already exists. Not overwritten." >&2; exit 1; }
keytool -genkeypair -v -keystore "$OUT" -alias upload -keyalg RSA -keysize 4096 \
  -validity 10000 -storetype PKCS12 -dname "CN=Learn App, O=Newsoft PLC, L=Abuja, C=NG"
base64 < "$OUT" | tr -d '\n' > "$OUT.base64.txt"
echo
echo "Key:                      $OUT"
echo "For the GitHub secret:    $OUT.base64.txt (paste its contents, then delete the file)"
