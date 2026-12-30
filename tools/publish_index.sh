#!/usr/bin/env bash
# Publica na branch "publicado" os índices que o app lê, feitos a partir do commit atual. Rode depois do push da main.
# Uso: tools/publish_index.sh   (PYTHON="uv run --no-project python" onde não há python)
set -euo pipefail
cd "$(dirname "$0")/.."
commit=$(git rev-parse HEAD)
if [ -n "$(git status --porcelain -- content tools)" ]; then echo "Há mudanças sem commit em content/ ou tools/" >&2; exit 1; fi
git fetch -q origin main
if ! git merge-base --is-ancestor "$commit" origin/main; then echo "Envie a main antes" >&2; exit 1; fi
remote=$(git remote get-url origin) name=$(git config user.name) email=$(git config user.email)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
${PYTHON:-python} tools/build_index.py "$commit" "$out"
cd "$out"
git init -q -b publicado
git config core.autocrlf false
git add -A
git -c user.name="$name" -c user.email="$email" commit -q -m "Índice de $commit"
git push -q --force "$remote" publicado:publicado
