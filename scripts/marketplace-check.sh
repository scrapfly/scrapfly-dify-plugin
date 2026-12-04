#!/bin/sh
# Checks a plugin package with the validator the Dify Marketplace runs on the packages submitted to it.
# Usage: scripts/marketplace-check.sh PACKAGE [PULL_REQUEST_BODY]
# With the text of the Marketplace pull request, it also checks that the text discloses what the package can do.
set -eu

REPOSITORY=https://github.com/langgenius/dify-marketplace-toolkit
COMMIT=83ee707c1dde758678f94a311f15b42d74f8c402

if [ $# -lt 1 ] || [ $# -gt 2 ] || [ ! -f "$1" ] || { [ $# -eq 2 ] && [ ! -f "$2" ]; }; then
  echo "Usage: $0 PACKAGE [PULL_REQUEST_BODY]" >&2
  exit 1
fi
if ! command -v yq >/dev/null; then
  echo "The validator reads manifest.yaml with yq: https://github.com/mikefarah/yq" >&2
  exit 1
fi

PACKAGE=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
BODY=
if [ $# -eq 2 ]; then
  BODY=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
fi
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

set -- "$PACKAGE" --toolkit-dir "$TOOLKIT" --output-dir "$(dirname "$PACKAGE")/marketplace-check"
if [ -n "$BODY" ]; then
  set -- "$@" --pr-body-file "$BODY"
fi

exec uv run --no-project --python 3.12 --with "requests>=2.33.1,<3" \
  python "$TOOLKIT/validator/validate-difypkg.py" "$@"
