"""Fotos IA das peças pelo pedido em lote do Gemini (metade do preço). O Google é simulado aqui."""
import base64
import io

from PIL import Image

from app import config, db, fila, lote_ia

from .conftest import esperar, foto


class Resposta:
    def __init__(self, dados, status=200):
        self._dados, self.status_code, self.text = dados, status, str(dados)

    def json(self):
        return self._dados


def _imagem_gemini() -> dict:
    b = io.BytesIO()
    Image.new("RGB", (300, 400), (0, 255, 0)).save(b, "PNG")
    return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png",
                                                                  "data": base64.b64encode(b.getvalue()).decode()}}]}}],
            "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 1290}}


def _google_falso(monkeypatch, estado="JOB_STATE_SUCCEEDED", erro_em=None):
    enviados = {}

    def post(url, headers, json, timeout):
        assert url.endswith(":batchGenerateContent")
        enviados["pedidos"] = json["batch"]["input_config"]["requests"]["requests"]
        return Resposta({"name": "batches/teste1"})

    def get(url, headers, timeout):
        assert url.endswith("batches/teste1")
        itens = []
        for p in enviados["pedidos"]:
            chave = p["metadata"]["key"]
            if chave == erro_em:
                itens.append({"metadata": {"key": chave}, "error": {"code": 400, "message": "não deu"}})
            else:
                itens.append({"metadata": {"key": chave}, "response": _imagem_gemini()})
        return Resposta({"name": "batches/teste1", "metadata": {"state": estado},
                         "response": {"inlinedResponses": {"inlinedResponses": itens}}, "done": True})

    monkeypatch.setattr(lote_ia.httpx, "post", post)
    monkeypatch.setattr(lote_ia.httpx, "get", get)
    return enviados


def _peca_com_ficha(cliente) -> int:
    pid = cliente.post("/pecas/lote", files=[("fotos", ("a.jpg", foto(), "image/jpeg"))]).json()["pecas"][0]
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["status"] == "em_revisao")
    return pid


def _ligar(monkeypatch):
    monkeypatch.setattr(config, "IA_DE_MENTIRA", False)
    monkeypatch.setattr(config, "FOTOS_EM_LOTE", True)


def test_foto_ia_vai_no_lote_e_volta_pela_metade_do_preco(cliente, monkeypatch):
    monkeypatch.setattr(config, "FOTOS_EM_LOTE", False)  # a ficha de mentira sai antes de ligar o lote
    p1, p2 = _peca_com_ficha(cliente), _peca_com_ficha(cliente)
    with db.conectar() as c:  # a fila de teste já fez as fotos de mentira; volta para "pendente"
        c.execute("UPDATE fotos_ia SET status='pendente', arquivo=NULL")
        c.execute("DELETE FROM gastos_ia")
    _ligar(monkeypatch)
    enviados = _google_falso(monkeypatch, erro_em=str(p2))

    assert ("foto_ia", p1) not in fila.pendentes()  # não vai pela fila cara
    assert lote_ia.enviar() == "batches/teste1"
    assert sorted(int(p["metadata"]["key"]) for p in enviados["pedidos"]) == [p1, p2]
    assert cliente.get(f"/pecas/{p1}").json()["foto_ia_no_lote"] == 1
    assert lote_ia.enviar() is None  # não manda a mesma peça duas vezes

    assert lote_ia.consultar(forcar_consulta=True) == 1
    a, b = cliente.get(f"/pecas/{p1}").json(), cliente.get(f"/pecas/{p2}").json()
    assert a["foto_ia_status"] == "pronta" and a["foto_ia"] and not a["foto_ia_no_lote"]
    assert b["foto_ia_status"] == "erro"
    gasto = cliente.get("/gastos").json()["mes"]["custo"]
    assert abs(gasto - (config.PRECO_IMAGEM_SAIDA + 1000 * config.PRECO_IMAGEM_ENTRADA / 1e6) / 2) < 1e-4  # o /gastos arredonda


def test_lote_que_falhou_vira_erro_sem_tentar_de_novo_sozinho(cliente, monkeypatch):
    monkeypatch.setattr(config, "FOTOS_EM_LOTE", False)
    pid = _peca_com_ficha(cliente)
    with db.conectar() as c:
        c.execute("UPDATE fotos_ia SET status='pendente', arquivo=NULL")
    _ligar(monkeypatch)
    _google_falso(monkeypatch, estado="JOB_STATE_EXPIRED")
    lote_ia.enviar()
    lote_ia.consultar(forcar_consulta=True)
    assert cliente.get(f"/pecas/{pid}").json()["foto_ia_status"] == "erro"


def test_lote_respeita_a_trava_e_espera_as_fichas(cliente, monkeypatch):
    monkeypatch.setattr(config, "FOTOS_EM_LOTE", False)
    pid = _peca_com_ficha(cliente)
    with db.conectar() as c:
        c.execute("UPDATE fotos_ia SET status='pendente', arquivo=NULL")
        c.execute("INSERT INTO pecas (status) VALUES ('processando')")  # ainda tem ficha sendo lida
    _ligar(monkeypatch)
    _google_falso(monkeypatch)
    assert lote_ia.enviar() is None
    assert lote_ia.enviar(forcar_envio=True) == "batches/teste1"  # a chamada diária manda mesmo assim

    with db.conectar() as c:
        c.execute("UPDATE fotos_ia SET lote=NULL")
        c.execute("DELETE FROM fila_trava")
        c.execute("INSERT INTO gastos_ia (tipo, modelo, custo) VALUES ('ajuste', 'teste', ?)",
                  (config.LIMITE_FOTOS_PECAS,))
    assert lote_ia.enviar(forcar_envio=True) is None
    assert cliente.get(f"/pecas/{pid}").json()["foto_ia_status"] == "pendente"
