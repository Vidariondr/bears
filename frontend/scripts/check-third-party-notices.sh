#!/usr/bin/env bash
# Fails the build when dist/ lacks the third-party notices, or they miss a production
# dependency or the font's OFL-1.1: the bundle is served with no license comments, so this
# file is how the MIT and OFL notices ship with it.
set -euo pipefail
cd "$(dirname "$0")/.."
# The file name the Vite plugin writes (its NOTICES_FILE), read from there so the two can't drift.
name=$(sed -n "s/^export const NOTICES_FILE = '\(.*\)'$/\1/p" scripts/third-party-notices.ts)
if [ -z "$name" ]; then
  echo "check-third-party-notices: no NOTICES_FILE in scripts/third-party-notices.ts"
  exit 1
fi
notices=dist/$name

if [ ! -s "$notices" ]; then
  echo "check-third-party-notices: $notices is missing or empty"
  exit 1
fi
fail=0
for dep in $(node -p "Object.keys(require('./package.json').dependencies).join(' ')"); do
  if ! grep -q "^$dep [^ ]* (" "$notices"; then
    echo "check-third-party-notices: $dep is not in $notices"
    fail=1
  fi
done
if ! grep -q "SIL OPEN FONT LICENSE" "$notices"; then
  echo "check-third-party-notices: the font's OFL-1.1 text is not in $notices"
  fail=1
fi
exit $fail
