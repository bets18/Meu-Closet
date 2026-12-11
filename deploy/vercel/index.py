"""Entrada do servidor na Vercel: o mesmo app do notebook, atendendo em /api (as telas ficam no resto do site).

`app` precisa existir no topo do arquivo: é assim que a Vercel acha a função Python.
"""
import sys
import traceback
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

sys.path.insert(0, str(Path(__file__).parent / "_lib"))

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

try:
    from app import db
    from app.main import app as principal

    db.iniciar()  # o app montado não roda o próprio "ao ligar": aqui cria as tabelas que faltarem
    app.mount("/api", principal)
except Exception:  # aparece nos logs da Vercel; o app recebe só um aviso curto
    traceback.print_exc()

    @app.get("/{caminho:path}")
    def servidor_nao_ligou(caminho: str):
        return PlainTextResponse("o servidor não conseguiu ligar (veja os logs da Vercel)", status_code=500)
