#!/usr/bin/env bash
# Publica os índices do commit atual na branch "publicado". Só o CI usa.
set -euo pipefail
commit=$(git rev-parse HEAD)
out=$(mktemp -d)
python tools/build_index.py "$commit" "$out"
cd "$out"
git init -q -b publicado
git add -A
git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
  commit -q -m "Índice de $commit"
git push -q --force "$1" publicado
