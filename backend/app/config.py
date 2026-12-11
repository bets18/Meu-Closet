"""Configurações lidas do arquivo .env (ou de variáveis de ambiente)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

APP_SENHA = os.getenv("APP_SENHA", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
MODELO_FICHA = os.getenv("MODELO_FICHA", "gemini-3.8-flash")
MODELO_IMAGEM = os.getenv("MODELO_IMAGEM", "gemini-3.1-flash-image")
PASTA_DADOS = Path(os.getenv("PASTA_DADOS", "./dados")).resolve()
CORS_ORIGENS = [o for o in os.getenv("CORS_ORIGENS", "").split(",") if o]
IA_PARALELO = int(os.getenv("IA_PARALELO", "2"))
# Preço estimado do modelo de texto, em US$ por milhão de tokens (só para o contador de gastos;
# o valor certo fica na página de faturamento do AI Studio). Ajuste no .env se o Google mudar o preço.
PRECO_TEXTO_ENTRADA = float(os.getenv("PRECO_TEXTO_ENTRADA", "0.50"))
PRECO_TEXTO_SAIDA = float(os.getenv("PRECO_TEXTO_SAIDA", "3.00"))

# Trava de créditos (US$ por mês, pelo contador de gastos): ver orcamento.py
LIMITE_FOTOS_PECAS = float(os.getenv("LIMITE_FOTOS_PECAS", "7"))
LIMITE_IMAGENS_LOOK = float(os.getenv("LIMITE_IMAGENS_LOOK", "9.5"))

# Sem chave, o app usa a IA de mentira (respostas fixas, sem custo).
IA_DE_MENTIRA = not GEMINI_API_KEY

# Nuvem (Vercel + Turso): com o endereço do banco Turso, o banco E as fotos ficam lá (as fotos numa tabela),
# a pasta local vira só cache temporário e a fila roda quando o app chama /fila/trabalhar.
# A integração do Turso na Vercel cria TURSO_DATABASE_URL e TURSO_AUTH_TOKEN sozinha.
TURSO_URL = os.getenv("TURSO_URL") or os.getenv("TURSO_DATABASE_URL", "")
TURSO_TOKEN = os.getenv("TURSO_TOKEN") or os.getenv("TURSO_AUTH_TOKEN", "")
NUVEM = bool(TURSO_URL)
AJUSTE_HORA = os.getenv("AJUSTE_HORA", "-3 hours")  # fuso do Brasil (o servidor do Turso usa UTC)
CRON_SECRET = os.getenv("CRON_SECRET", "")  # a Vercel manda este segredo na chamada diária de manutenção
if NUVEM:
    PASTA_DADOS = Path(os.getenv("PASTA_DADOS", "/tmp/guarda-roupa")).resolve()

PASTA_FOTOS = PASTA_DADOS / "fotos"
ARQUIVO_BANCO = PASTA_DADOS / "guarda_roupa.db"
