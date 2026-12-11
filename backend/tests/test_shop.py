from app import ia

from .test_looks import _armario


def test_shop_analisa_e_guarda(cliente):
    assert cliente.get("/shop").json() is None
    _armario(cliente)
    r = cliente.post("/shop/analisar")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["itens"][0]["peca"] and len(d["itens"][0]["pecas"]) == 2
    assert cliente.get("/shop").json()["itens"] == d["itens"]


def test_shop_ignora_pecas_inventadas():
    itens = ia.validar_shop({"itens": [{"peca": "x", "combina_com": [1, 99, "2"], "prioridade": "urgente"},
                                       {"por_que": "sem nome"}]}, [{"id": 1}, {"id": 2}])
    assert itens == [{"peca": "x", "por_que": "", "combina_com": [1, 2], "prioridade": "media"}]
