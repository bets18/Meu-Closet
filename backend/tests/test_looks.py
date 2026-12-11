from app import ia

from .conftest import esperar, foto


def _armario(cliente, tipos=("blusa", "calca", "tenis", "camiseta", "short")):
    cores = ["red", "blue", "green", "yellow", "purple", "orange"]
    r = cliente.post("/pecas/lote", files=[("fotos", (f"{i}.jpg", foto(cores[i]), "image/jpeg")) for i in range(len(tipos))])
    ids = r.json()["pecas"]
    esperar(lambda: all(cliente.get(f"/pecas/{i}").json()["status"] == "em_revisao" for i in ids))
    for i, t in zip(ids, tipos):
        assert cliente.patch(f"/pecas/{i}", json={"tipo": t}).status_code == 200
    cliente.post("/pecas/confirmar-todas")
    return dict(zip(tipos, ids))


def test_sugere_2_looks_sem_imagem(cliente):
    _armario(cliente)
    r = cliente.post("/looks/sugerir", json={"pedido": "faculdade amanhã", "clima": "calor"})
    assert r.status_code == 201, r.text
    looks = r.json()
    assert len(looks) == 2
    for l in looks:
        papeis = [p["papel"] for p in l["pecas"]]
        assert papeis == sorted(papeis, key=lambda x: ia.ORDEM_CAMADA[x])  # ordem de vestir: cima, baixo, pés
        assert len(papeis) == len(set(papeis))
        assert l["imagem_status"] is None and l["imagem"] is None and l["status"] == "sugerido"
    assert cliente.get("/looks").json() == []  # sugeridos não aparecem nos guardados


def test_canetinha_troca_pecas_e_barra_repetido(cliente):
    a = _armario(cliente)
    look = cliente.post("/looks/sugerir", json={}).json()[0]
    r = cliente.put(f"/looks/{look['id']}/pecas", json={"pecas": [a["camiseta"], a["short"]]})
    assert r.status_code == 200, r.text
    assert [p["id"] for p in r.json()["pecas"]] == [a["camiseta"], a["short"]]
    r = cliente.put(f"/looks/{look['id']}/pecas", json={"pecas": [a["blusa"], a["camiseta"]]})
    assert r.status_code == 422  # duas partes de cima
    r = cliente.put(f"/looks/{look['id']}/pecas", json={"pecas": [999]})
    assert r.status_code == 422


def test_aprovar_gera_imagem_e_guarda(cliente):
    _armario(cliente)
    look = cliente.post("/looks/sugerir", json={}).json()[0]
    r = cliente.post(f"/looks/{look['id']}/aprovar")
    assert r.json()["status"] == "guardado" and r.json()["imagem_status"] in ("pendente", "pronta")
    esperar(lambda: cliente.get(f"/looks/{look['id']}").json()["imagem_status"] == "pronta")
    l = cliente.get(f"/looks/{look['id']}").json()
    assert l["imagem"].startswith(f"looks/{look['id']}/")
    assert cliente.get(f"/fotos/{l['imagem']}").status_code == 200
    assert [x["id"] for x in cliente.get("/looks").json()] == [look["id"]]
    # depois da imagem, as peças não mudam mais
    assert cliente.put(f"/looks/{look['id']}/pecas", json={"pecas": [look["pecas"][0]["id"]]}).status_code == 409


def test_armario_vazio_avisa(cliente):
    assert cliente.post("/looks/sugerir", json={}).status_code == 409


def test_ia_inventando_peca_e_ignorada():
    armario = [{"id": 1, "papel": "parte_de_cima"}, {"id": 2, "papel": "parte_de_baixo"},
               {"id": 3, "papel": "parte_de_cima"}]
    looks = ia.validar_looks({"looks": [{"pecas": [1, 99, 3, 2, "2"], "nome": "x"}]}, armario)
    assert looks[0]["pecas"] == [1, 2]


def test_prompt_imagem_look_usa_o_manequim_e_as_regras_dela():
    from app import ia
    assert ia.MANEQUIM.exists()
    p = ia.prompt_imagem_look([{"descricao_curta": "calça jeans clara", "papel": "parte_de_baixo",
                                "comprimento": "longo", "descricao_livre": "larga e baixa"}])
    assert "PRIMEIRA imagem é o manequim" in p
    assert "cobre a parte de cima do calçado" in p
    assert "larga e baixa" in p and "PARTE LIVRE" in p
