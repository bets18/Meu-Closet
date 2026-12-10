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

# Sem chave, o app usa a IA de mentira (respostas fixas, sem custo).
IA_DE_MENTIRA = not GEMINI_API_KEY

PASTA_FOTOS = PASTA_DADOS / "fotos"
ARQUIVO_BANCO = PASTA_DADOS / "guarda_roupa.db"
