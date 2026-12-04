#!/bin/sh
# Sets the next version of the plugin, commits it, tags it and pushes both: the release workflow publishes the tag.
# Usage: scripts/release.sh patch|minor|major|X.Y.Z (YES=1 answers the confirmation)
set -eu

cd "$(dirname "$0")/.."

fail() {
  echo "$1" >&2
  exit 1
}

project_version() { sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml; }
manifest_version() { sed -n 's/^version: \(.*\)$/\1/p' manifest.yaml; }

# Whether version $1 comes after version $2.
later() {
  echo "$1 $2" | awk '{ split($1, a, "."); split($2, b, "."); for (i = 1; i <= 3; i++) if (a[i] != b[i]) exit !(a[i] + 0 > b[i] + 0); exit 1 }'
}

current=$(project_version)
[ "$current" = "$(manifest_version)" ] || fail "pyproject.toml has version $current and manifest.yaml version $(manifest_version)."

major=${current%%.*}
rest=${current#*.}
minor=${rest%%.*}
patch=${rest#*.}
case "${1:-}" in
  major) next="$((major + 1)).0.0" ;;
  minor) next="$major.$((minor + 1)).0" ;;
  patch) next="$major.$minor.$((patch + 1))" ;;
  *)
    echo "${1:-}" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' || fail "Usage: $0 patch|minor|major|X.Y.Z"
    next=$1
    ;;
esac
later "$next" "$current" || fail "$next does not come after $current."

[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || fail "Release from the main branch."
[ -z "$(git status --porcelain)" ] || fail "The checkout has changes: commit or remove them first."
git fetch -q --tags origin main
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || fail "main is not origin/main: pull or push first."
if git rev-parse -q --verify "refs/tags/v$next" >/dev/null; then
  fail "The tag v$next exists."
fi

make test

printf 'Release %s (after %s): commit it to main, tag v%s and push both? [y/N] ' "$next" "$current" "$next"
if [ "${YES:-}" = 1 ]; then
  answer=y
  echo y
else
  read -r answer
fi
[ "$answer" = y ] || fail "Nothing released."

sed -i.bak "s/^version = \"$current\"$/version = \"$next\"/" pyproject.toml
sed -i.bak "s/^version: $current$/version: $next/" manifest.yaml
rm -f pyproject.toml.bak manifest.yaml.bak
[ "$(project_version)" = "$next" ] && [ "$(manifest_version)" = "$next" ] || fail "The version could not be set in pyproject.toml and manifest.yaml."
uv lock

git commit -q -m "Release $next" pyproject.toml manifest.yaml uv.lock
git tag -a "v$next" -m "Release $next"
git push --atomic origin main "v$next"
