#!/usr/bin/env bash
# Roda NO NOTEBOOK (Git Bash), na pasta do projeto:  bash deploy/enviar.sh IP_DA_ORACLE [--com-dados]
# Manda o código (e o .env) para a máquina da Oracle e reinstala. Com --com-dados, copia também
# o banco e as fotos (use só na primeira vez, ou para trocar os dados da nuvem pelos do notebook).
set -euo pipefail
IP="$1"; COM_DADOS="${2:-}"
CHAVE="${CHAVE:-$HOME/.ssh/guarda_roupa_oracle}"
SSH="ssh -i $CHAVE -o StrictHostKeyChecking=accept-new ubuntu@$IP"
cd "$(dirname "$0")/.."

# versão web do app (abre no Safari e vai para a Tela de Início do iPhone)
(cd app && npx expo export --platform web --output-dir ../deploy/web >/dev/null)
tar --exclude=.venv --exclude=__pycache__ --exclude=dados --exclude=.pytest_cache -czf /tmp/gr_codigo.tgz backend deploy
scp -i "$CHAVE" /tmp/gr_codigo.tgz "ubuntu@$IP:/tmp/"
$SSH "mkdir -p ~/guarda-roupa && rm -rf ~/guarda-roupa/web && tar -xzf /tmp/gr_codigo.tgz -C ~/guarda-roupa \
  && mv ~/guarda-roupa/deploy/web ~/guarda-roupa/web && rm /tmp/gr_codigo.tgz"
scp -i "$CHAVE" backend/.env "ubuntu@$IP:guarda-roupa/backend/.env"   # a chave do Gemini e a senha: só por ssh

if [ "$COM_DADOS" = "--com-dados" ]; then
  $SSH "sudo systemctl stop guarda-roupa 2>/dev/null || true"
  # cópia consistente mesmo com o servidor do notebook ligado: backup do SQLite + as fotos
  rm -rf /tmp/gr_snap && mkdir -p /tmp/gr_snap/dados
  cp -r backend/dados/fotos /tmp/gr_snap/dados/
  backend/.venv/Scripts/python -c "import sqlite3,sys; a=sqlite3.connect(sys.argv[1]); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.close()" \
    backend/dados/guarda_roupa.db "$(cygpath -w /tmp/gr_snap/dados/guarda_roupa.db 2>/dev/null || echo /tmp/gr_snap/dados/guarda_roupa.db)"
  tar -czf /tmp/gr_dados.tgz -C /tmp/gr_snap dados && rm -rf /tmp/gr_snap
  scp -i "$CHAVE" /tmp/gr_dados.tgz "ubuntu@$IP:/tmp/"
  $SSH "tar -xzf /tmp/gr_dados.tgz -C ~/guarda-roupa/backend && rm /tmp/gr_dados.tgz"
  rm /tmp/gr_dados.tgz
fi
rm /tmp/gr_codigo.tgz
$SSH "bash ~/guarda-roupa/deploy/instalar.sh"
