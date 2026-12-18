#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if [[ $(ruff --version) != 'ruff 0.14.10' ]]; then
  echo 'Install ruff==0.14.10' >&2
  exit 1
fi
files=()
# Preserve arbitrary filenames and the exit status of Git.
list=$(mktemp)
trap 'rm -f -- "$list"' EXIT
git ls-files -z -- '*.py' '*.pyi' > "$list"
while IFS= read -r -d '' path; do
  case "$path" in
    sources/*|vendor/*) continue ;;
  esac
  files+=("./$path")
done < "$list"
if (( ${#files[@]} == 0 )); then
  echo "No tracked Python files" >&2
  exit 1
fi
flags=(--isolated --target-version py312 --no-cache)
ruff check "${flags[@]}" -- "${files[@]}"
ruff format --check "${flags[@]}" -- "${files[@]}"
