#!/usr/bin/env bash
# Roda NO NOTEBOOK (Git Bash), na pasta do projeto:  bash deploy/vercel.sh
# Monta o site para a Vercel em deploy/vercel-site (telas web em public/, servidor em api/) e publica.
# As senhas e chaves NÃO vão no pacote: ficam nas variáveis de ambiente do projeto na Vercel.
set -euo pipefail
cd "$(dirname "$0")/.."
SITE=/tmp/guarda-roupa-vercel   # fora do repositório: a Vercel não lê o autor do commit (bloqueava a publicação)
RAIZ=$(pwd)
rm -rf "$SITE" && mkdir -p "$SITE/api/_lib"
(cd app && npx expo export --platform web --output-dir "$SITE/public" >/dev/null)
cp deploy/vercel/index.py "$SITE/api/index.py"
cp deploy/vercel/vercel.json deploy/vercel/requirements.txt "$SITE/"
cp -r backend/app "$SITE/api/_lib/app"
find "$SITE/api" -name __pycache__ -type d -prune -exec rm -rf {} +
if [ -d .vercel ]; then cp -r .vercel "$SITE/"; fi   # o projeto já ligado à Vercel
cd "$SITE"
npx --yes vercel@latest deploy "$@"
[ -d .vercel ] && cp -r .vercel "$RAIZ/" || true
