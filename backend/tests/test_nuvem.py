"""Modo nuvem (Vercel + Turso) com um Turso de mentira: um SQLite local atrás da mesma API HTTP."""
import base64
import json
import shutil
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, ia, turso

from .conftest import SENHA, foto


def _turso_falso(arquivo_db):
    def valor(v):
        t = v["type"]
        return None if t == "null" else int(v["value"]) if t == "integer" else \
            base64.b64decode(v["base64"]) if t == "blob" else v["value"]

    def de_python(v):
        if v is None:
            return {"type": "null"}
        if isinstance(v, int):
            return {"type": "integer", "value": str(v)}
        if isinstance(v, float):
            return {"type": "float", "value": v}
        if isinstance(v, bytes):  # como o Turso de verdade: base64 sem o "=" do fim
            return {"type": "blob", "base64": base64.b64encode(v).decode().rstrip("=")}
        return {"type": "text", "value": v}

    def responder(pedido: httpx.Request):
        assert pedido.headers["Authorization"] == "Bearer segredo"
        corpo = json.loads(pedido.content)
        c = sqlite3.connect(arquivo_db, isolation_level=None)  # cada pedido: uma conexão nova, commit automático
        resultados = []
        for r in corpo["requests"]:
            try:
                if r["type"] == "close":
                    resultados.append({"type": "ok", "response": {"type": "close"}})
                elif r["type"] == "sequence":
                    c.executescript(r["sql"])
                    resultados.append({"type": "ok", "response": {"type": "sequence"}})
                else:
                    cur = c.execute(r["stmt"]["sql"], [valor(a) for a in r["stmt"].get("args", [])])
                    linhas = cur.fetchall()
                    resultados.append({"type": "ok", "response": {"type": "execute", "result": {
                        "cols": [{"name": d[0]} for d in (cur.description or [])],
                        "rows": [[de_python(v) for v in linha] for linha in linhas],
                        "affected_row_count": max(cur.rowcount, 0),
                        "last_insert_rowid": str(cur.lastrowid) if cur.lastrowid else None}}})
            except sqlite3.Error as e:
                resultados.append({"type": "error", "error": {"message": str(e)}})
        c.close()
        return httpx.Response(200, json={"baton": None, "results": resultados})

    return responder


@pytest.fixture()
def nuvem(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "NUVEM", True)
    monkeypatch.setattr(config, "TURSO_URL", "libsql://banco-falso.turso.io")
    monkeypatch.setattr(config, "TURSO_TOKEN", "segredo")
    monkeypatch.setattr(config, "PASTA_FOTOS", tmp_path / "cache")
    monkeypatch.setattr(config, "APP_SENHA", SENHA)
    monkeypatch.setattr(config, "IA_DE_MENTIRA", True)
    monkeypatch.setattr(config, "CRON_SECRET", "cron123")
    monkeypatch.setattr(ia, "ATRASO_MENTIRA", 0)
    monkeypatch.setattr(turso, "_cliente", httpx.Client(transport=httpx.MockTransport(_turso_falso(tmp_path / "turso.db"))))
    from app.main import app
    with TestClient(app, headers={"X-Senha": SENHA}) as c:
        c.cache = tmp_path / "cache"
        yield c


def test_cadastro_fila_e_fotos_ficam_no_banco(nuvem):
    assert nuvem.get("/saude").json()["fila"] == "sob_demanda"
    r = nuvem.post("/pecas/lote", files=[("fotos", ("a.jpg", foto("navy"), "image/jpeg"))]).json()
    pid = r["pecas"][0]
    assert nuvem.get(f"/pecas/{pid}").json()["status"] == "processando"  # sem fila automática na nuvem

    shutil.rmtree(nuvem.cache)  # o /tmp da Vercel some entre pedidos: tudo tem que vir do banco
    feito = nuvem.post("/fila/trabalhar").json()
    assert feito["feitas"] == 1
    p = nuvem.get(f"/pecas/{pid}").json()
    assert p["status"] == "em_revisao" and p["foto_ia_status"] == "pendente"

    shutil.rmtree(nuvem.cache)
    nuvem.post("/fila/trabalhar")
    p = nuvem.get(f"/pecas/{pid}").json()
    assert p["foto_ia_status"] == "pronta"
    shutil.rmtree(nuvem.cache)
    for arq in (p["foto_original"], p["foto_ia"]):
        img = nuvem.get(f"/fotos/{arq}")
        assert img.status_code == 200 and img.content[:2] == b"\xff\xd8"  # JPEG
    assert nuvem.post("/fila/trabalhar").json() == {"feitas": 0, "faltam": 0}


def test_girar_e_look_na_nuvem(nuvem):
    ids = nuvem.post("/pecas/lote", files=[("fotos", ("a.jpg", foto("red"), "image/jpeg")),
                                          ("fotos", ("b.jpg", foto("blue"), "image/jpeg"))]).json()["pecas"]
    while nuvem.post("/fila/trabalhar").json()["faltam"]:
        pass
    p = nuvem.get(f"/pecas/{ids[0]}").json()
    antiga = p["foto_original"]
    girada = nuvem.post(f"/pecas/{ids[0]}/girar", json={"qual": "original", "sentido": "direita"}).json()
    assert girada["foto_original"] != antiga
    assert nuvem.get(f"/fotos/{antiga}").status_code == 404  # a antiga saiu do banco
    assert nuvem.get(f"/fotos/{girada['foto_original']}").status_code == 200

    for i in ids:
        nuvem.post(f"/pecas/{i}/confirmar")
    resp = nuvem.post("/looks", json={"pecas": ids[:1]})
    assert resp.status_code == 201, resp.text
    look = resp.json()
    r = nuvem.post(f"/looks/{look['id']}/refazer-imagem")
    assert r.status_code == 200
    while nuvem.post("/fila/trabalhar").json()["faltam"]:
        pass
    look = nuvem.get(f"/looks/{look['id']}").json()
    assert look["imagem_status"] == "pronta"
    assert nuvem.get(f"/fotos/{look['imagem']}").status_code == 200


def test_trava_impede_fazer_a_mesma_tarefa_duas_vezes(nuvem):
    from app import fila
    assert fila._pegar(("look", 7)) is True
    assert fila._pegar(("look", 7)) is False
    fila._soltar(("look", 7))
    assert fila._pegar(("look", 7)) is True


def test_manutencao_aceita_o_segredo_da_vercel(nuvem):
    sem = TestClient(nuvem.app)
    assert sem.get("/manutencao").status_code == 401
    assert sem.get("/manutencao", headers={"Authorization": "Bearer cron123"}).json() == {"apagadas": 0}


def test_localtime_vira_fuso_do_brasil():
    c = turso.Conexao("libsql://x.turso.io", "t", "-3 hours")
    assert c._sql("date('now','localtime')") == "date('now','-3 hours')"
    assert c._url == "https://x.turso.io/v2/pipeline"


def test_importar_dados_do_notebook(nuvem):
    r = nuvem.post("/importar/linhas", json={"tabela": "pecas", "colunas": ["id", "status", "descricao_curta"],
                                              "linhas": [[40, "ativa", "blusa importada"]]})
    assert r.json() == {"copiadas": 1}
    nuvem.post("/importar/linhas", json={"tabela": "pecas", "colunas": ["id", "status", "descricao_curta"],
                                          "linhas": [[40, "ativa", "outra"]]})  # de novo: não duplica nem troca
    assert nuvem.get("/pecas/40").json()["descricao_curta"] == "blusa importada"
    assert nuvem.post("/importar/arquivo", data={"caminho": "pecas/40/orig_x.jpg"},
                      files={"arquivo": ("x.jpg", foto(), "image/jpeg")}).status_code == 200
    shutil.rmtree(nuvem.cache)
    assert nuvem.get("/fotos/pecas/40/orig_x.jpg").status_code == 200
    assert nuvem.post("/importar/linhas", json={"tabela": "arquivos; DROP", "colunas": ["x"], "linhas": []}).status_code == 400
    assert nuvem.post("/importar/arquivo", data={"caminho": "../fora.jpg"},
                      files={"arquivo": ("x.jpg", b"x", "image/jpeg")}).status_code == 400


def test_fotos_com_cookie_da_sessao_web(nuvem):
    nuvem.post("/importar/arquivo", data={"caminho": "pecas/41/orig_y.jpg"}, files={"arquivo": ("y.jpg", foto(), "image/jpeg")})
    r = nuvem.post("/sessao")
    assert "gr_fotos=" in r.headers["set-cookie"] and "HttpOnly" in r.headers["set-cookie"]
    token = r.headers["set-cookie"].split("gr_fotos=")[1].split(";")[0]
    assert SENHA not in r.headers["set-cookie"]  # a senha nunca vai no cookie
    sem_senha = TestClient(nuvem.app)
    assert sem_senha.get("/fotos/pecas/41/orig_y.jpg").status_code == 401
    ok = sem_senha.get("/fotos/pecas/41/orig_y.jpg", headers={"Cookie": f"gr_fotos={token}"})
    assert ok.status_code == 200 and "immutable" in ok.headers["cache-control"]
    assert sem_senha.get("/fotos/pecas/41/orig_y.jpg", headers={"Cookie": "gr_fotos=errado"}).status_code == 401
    assert sem_senha.get("/pecas", headers={"Cookie": f"gr_fotos={token}"}).status_code == 401  # o cookie só abre fotos
