"""Entrada do servidor na Vercel: o mesmo app do notebook, atendendo em /api (as telas ficam no resto do site)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "_lib"))

from fastapi import FastAPI  # noqa: E402

from app import db  # noqa: E402
from app.main import app as principal  # noqa: E402

db.iniciar()  # o app montado abaixo não roda o próprio "ao ligar"; aqui cria as tabelas que faltarem

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/api", principal)
