#!/bin/sh
# Runs the dify plugin CLI of the pinned release, downloaded once and checked against its SHA-256.
set -eu

VERSION=0.6.16
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) ASSET=linux-amd64 SHA256=f7778a1a9b3631e8716cd6d9071368d61bbece4bb2b2103bb1d9705ff1723a39 ;;
  Linux-aarch64 | Linux-arm64) ASSET=linux-arm64 SHA256=c796640eece0e7a970259905c609d8708109d75226a784215396ad1dd1b7fccd ;;
  Darwin-x86_64) ASSET=darwin-amd64 SHA256=b253e666600d21043fa6270999798157f038555dbe14187a821b03fa72227a22 ;;
  Darwin-arm64) ASSET=darwin-arm64 SHA256=44b59f3f6813e7207d8b2efd98e8672dbcd3d4f507d23a007b03a7ba01a30ee5 ;;
  *) echo "The dify plugin CLI has no release for $(uname -s) $(uname -m)." >&2; exit 1 ;;
esac

CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/scrapfly-dify-plugin"
CLI="$CACHE/dify-plugin-$VERSION-$ASSET"

if [ ! -x "$CLI" ]; then
  mkdir -p "$CACHE"
  download=$(mktemp "$CACHE/download.XXXXXX")
  trap 'rm -f "$download"' EXIT
  curl -fsSL -o "$download" "https://github.com/langgenius/dify-plugin-daemon/releases/download/$VERSION/dify-plugin-$ASSET"
  if command -v sha256sum >/dev/null; then sum=$(sha256sum "$download"); else sum=$(shasum -a 256 "$download"); fi
  if [ "${sum%% *}" != "$SHA256" ]; then
    echo "The download of the dify plugin CLI $VERSION does not match its SHA-256." >&2
    exit 1
  fi
  chmod +x "$download"
  mv "$download" "$CLI"
  trap - EXIT
fi

exec "$CLI" "$@"
