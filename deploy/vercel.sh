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
# a Vercel não publica pastas chamadas node_modules: os ícones (fonte Ionicons) e imagens que o Expo põe em
# assets/node_modules sumiam no site. Muda o nome da pasta e os endereços dentro do código.
if [ -d "$SITE/public/assets/node_modules" ]; then
  mv "$SITE/public/assets/node_modules" "$SITE/public/assets/pacotes"
  grep -rl 'assets/node_modules/' "$SITE/public/_expo" | xargs -r sed -i 's#assets/node_modules/#assets/pacotes/#g'
fi
# ícone e nome na Tela de Início do iPhone (o export "single" do Expo não põe essas linhas)
# viewport-fit=cover: o app sabe onde fica a barrinha de baixo do iPhone (senão as abas ficam cortadas)
sed -i 's#shrink-to-fit=no#shrink-to-fit=no, viewport-fit=cover#' "$SITE/public/index.html"
sed -i 's#</head>#<link rel="apple-touch-icon" href="/apple-touch-icon.png"/><link rel="manifest" href="/manifest.webmanifest"/><meta name="apple-mobile-web-app-capable" content="yes"/><meta name="apple-mobile-web-app-title" content="Meu Closet"/></head>#' "$SITE/public/index.html"
cp deploy/vercel/index.py "$SITE/api/index.py"
cp deploy/vercel/vercel.json deploy/vercel/requirements.txt "$SITE/"
cp -r backend/app "$SITE/api/_lib/app"
find "$SITE/api" -name __pycache__ -type d -prune -exec rm -rf {} +
if [ -d .vercel ]; then cp -r .vercel "$SITE/"; fi   # o projeto já ligado à Vercel
cd "$SITE"
npx --yes vercel@latest deploy "$@"
[ -d .vercel ] && cp -r .vercel "$RAIZ/" || true
