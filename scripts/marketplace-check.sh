#!/bin/sh
# Checks a plugin package with the validator the Dify Marketplace runs on the packages submitted to it.
# Usage: scripts/marketplace-check.sh PACKAGE
set -eu

REPOSITORY=https://github.com/langgenius/dify-marketplace-toolkit
COMMIT=83ee707c1dde758678f94a311f15b42d74f8c402

if [ $# -ne 1 ] || [ ! -f "$1" ]; then
  echo "Usage: $0 PACKAGE" >&2
  exit 1
fi
if ! command -v yq >/dev/null; then
  echo "The validator reads manifest.yaml with yq: https://github.com/mikefarah/yq" >&2
  exit 1
fi

PACKAGE=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/scrapfly-dify-plugin"
TOOLKIT="$CACHE/dify-marketplace-toolkit-$COMMIT"

if [ ! -d "$TOOLKIT" ]; then
  mkdir -p "$CACHE"
  checkout=$(mktemp -d "$CACHE/toolkit.XXXXXX")
  trap 'rm -rf "$checkout"' EXIT
  git -C "$checkout" init -q
  git -C "$checkout" fetch -q --depth 1 "$REPOSITORY" "$COMMIT"
  git -C "$checkout" checkout -q FETCH_HEAD
  mv "$checkout" "$TOOLKIT"
  trap - EXIT
fi

exec uv run --no-project --python 3.12 --with "requests>=2.33.1,<3" \
  python "$TOOLKIT/validator/validate-difypkg.py" "$PACKAGE" --toolkit-dir "$TOOLKIT" --output-dir "$(dirname "$PACKAGE")/marketplace-check"
