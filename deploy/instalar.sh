#!/usr/bin/env bash
# Roda NA MÁQUINA DA ORACLE (Ubuntu), como o usuário ubuntu:  bash ~/guarda-roupa/deploy/instalar.sh
# Instala o backend como serviço (reinicia sozinho) atrás do Caddy, que dá o https automático.
# Pode rodar de novo a cada atualização: não apaga o banco nem as fotos.
set -euo pipefail

APP=~/guarda-roupa
IP=$(curl -s https://api.ipify.org)
DOMINIO="${DOMINIO:-$(echo "$IP" | tr . -).sslip.io}"   # servidor: endereço grátis com https, a partir do IP
SITE="app-$DOMINIO"                                      # o app (versão web, para a Tela de Início do iPhone)

sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv python3-pip debian-keyring debian-archive-keyring apt-transport-https curl
if ! command -v caddy >/dev/null; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
  sudo apt-get update -qq && sudo apt-get install -y -qq caddy
fi

cd "$APP/backend"
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
test -f .env || { echo "Falta o backend/.env (o enviar.sh copia o do notebook)"; exit 1; }

# serviço do backend: só escuta na própria máquina; quem fala com a internet é o Caddy
sudo tee /etc/systemd/system/guarda-roupa.service >/dev/null <<UNIT
[Unit]
Description=Guarda-roupa (backend)
After=network-online.target

[Service]
User=$USER
WorkingDirectory=$APP/backend
Environment=CORS_ORIGENS=https://$SITE
ExecStart=$APP/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
UNIT

sudo tee /etc/caddy/Caddyfile >/dev/null <<CADDY
$DOMINIO {
  request_body { max_size 200MB }
  reverse_proxy 127.0.0.1:8000
}

$SITE {
  request_body { max_size 200MB }
  handle_path /api/* {
    reverse_proxy 127.0.0.1:8000
  }
  handle {
    root * $APP/web
    try_files {path} /index.html
    file_server
  }
}
CADDY

# a imagem Ubuntu da Oracle bloqueia 80/443 no iptables da própria máquina
for p in 80 443; do
  sudo iptables -C INPUT -p tcp --dport $p -j ACCEPT 2>/dev/null || sudo iptables -I INPUT -p tcp --dport $p -j ACCEPT
done
sudo netfilter-persistent save 2>/dev/null || sudo sh -c 'iptables-save > /etc/iptables/rules.v4' || true

sudo systemctl daemon-reload
sudo systemctl enable --now guarda-roupa
chmod o+x ~ "$APP"   # o Caddy precisa ler a pasta web
sudo systemctl restart guarda-roupa caddy
sleep 3
curl -s "https://$DOMINIO/saude" && echo
echo "Servidor: https://$DOMINIO"
echo "App:      https://$SITE"
