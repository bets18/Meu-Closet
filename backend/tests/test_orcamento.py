"""Trava de créditos: fotos das peças pausam em US$ 7, imagens de look em US$ 9,50; fichas nunca."""
from app import db, fila

from .conftest import esperar, foto


def _gastar(valor):
    with db.conectar() as c:
        c.execute("INSERT INTO gastos_ia (tipo, modelo, custo) VALUES ('ajuste', 'teste', ?)", (valor,))


def test_situacao_aparece_no_contador(cliente):
    _gastar(7.2)
    o = cliente.get("/gastos").json()["orcamento"]
    assert o["fotos_pecas_pausadas"] and not o["imagens_look_pausadas"]
    assert o["retoma_em"].endswith("-01")
    assert cliente.get("/gastos").json()["mes"]["chamadas"] == 0  # o ajuste manual não conta como chamada


def test_acima_de_7_peca_ganha_ficha_mas_nao_foto_ia(cliente):
    _gastar(7.5)
    pid = cliente.post("/pecas/lote", files=[("fotos", ("a.jpg", foto(), "image/jpeg"))]).json()["pecas"][0]
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["status"] == "em_revisao")
    assert ("foto_ia", pid) not in fila.pendentes()
    assert cliente.get(f"/pecas/{pid}").json()["foto_ia_status"] == "pendente"

    cliente.post(f"/pecas/{pid}/foto-ia/agora")  # "gerar agora mesmo assim"
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["foto_ia_status"] == "pronta")


def test_acima_de_9_50_nada_de_imagem_nem_forcada(cliente):
    _gastar(9.6)
    pid = cliente.post("/pecas/lote", files=[("fotos", ("a.jpg", foto(), "image/jpeg"))]).json()["pecas"][0]
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["status"] == "em_revisao")
    cliente.post(f"/pecas/{pid}/foto-ia/agora")
    assert ("foto_ia", pid) not in fila.pendentes()
    assert cliente.post("/manequim", data={"descricao": "morena"}).status_code == 402
