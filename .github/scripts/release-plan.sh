#!/bin/sh
# Decides what a version tag publishes, and refuses a tag that must not become a release.
# It reads TAG and DEFAULT_BRANCH, needs every branch and tag of the repository, and writes to GITHUB_OUTPUT:
#   version      the tag without its v, which is also the tag of the images
#   prerelease   true for anything but a plain X.Y.Z
#   aliases      the tags that move to this release: X.Y, X and latest, each only if no newer release has it
#   latest       true if this is the newest release
set -eu

tag=${TAG:?}
version=${tag#v}
plain='^[0-9]+\.[0-9]+\.[0-9]+$'

refuse() {
  echo "::error::$1"
  exit 1
}

declared=$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
[ "$tag" = "v$declared" ] ||
  refuse "The tag is $tag, but pyproject.toml has version $declared. Tag v$declared, or change the version first."
echo "$version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+[0-9A-Za-z.-]*$' ||
  refuse "$version cannot be the tag of an image. Use X.Y.Z, with letters, digits, dots and dashes after it at most."
git merge-base --is-ancestor HEAD "origin/${DEFAULT_BRANCH:?}" ||
  refuse "The commit of $tag is not on $DEFAULT_BRANCH."

prerelease=true
latest=false
aliases=
if echo "$version" | grep -Eq "$plain"; then
  prerelease=false
  released=$(git tag --list 'v*' | sed 's/^v//' | grep -E "$plain" || true)

  # True if no release whose version starts with $1 is newer than this one.
  newest() {
    line="^$(printf '%s' "$1" | sed 's/\./\\./g')"
    [ "$(printf '%s\n%s\n' "$released" "$version" | grep -E "$line" | sort -V | tail -n 1)" = "$version" ]
  }

  major=${version%%.*}
  minor=${version%.*}
  if newest "$minor."; then aliases="$minor"; fi
  # 0 would promise a compatibility that versions before 1.0 do not have.
  if [ "$major" != 0 ] && newest "$major."; then aliases="$aliases $major"; fi
  if newest ""; then
    aliases="$aliases latest"
    latest=true
  fi
fi

{
  echo "version=$version"
  echo "prerelease=$prerelease"
  echo "aliases=${aliases# }"
  echo "latest=$latest"
} >> "${GITHUB_OUTPUT:-/dev/stdout}"
