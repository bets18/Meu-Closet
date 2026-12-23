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
    # depois da imagem, dá para trocar peças; a imagem continua a antiga até pedir outra
    primeira = look["pecas"][0]["id"]
    r = cliente.put(f"/looks/{look['id']}/pecas", json={"pecas": [primeira]})
    assert r.status_code == 200 and [p["id"] for p in r.json()["pecas"]] == [primeira]
    assert r.json()["imagem"] == l["imagem"] and r.json()["imagem_status"] == "pronta"
    cliente.post(f"/looks/{look['id']}/refazer-imagem")
    esperar(lambda: cliente.get(f"/looks/{look['id']}").json()["imagem_status"] == "pronta")
    l2 = cliente.get(f"/looks/{look['id']}").json()
    assert len(l2["versoes"]) == 2 and l2["imagem"] != l["imagem"]


def test_armario_vazio_avisa(cliente):
    assert cliente.post("/looks/sugerir", json={}).status_code == 409


def test_ia_inventando_peca_e_ignorada():
    armario = [{"id": 1, "papel": "parte_de_cima"}, {"id": 2, "papel": "parte_de_baixo"},
               {"id": 3, "papel": "parte_de_cima"}]
    looks = ia.validar_looks({"looks": [{"pecas": [1, 99, 3, 2, "2"], "nome": "x"}]}, armario)
    assert looks[0]["pecas"] == [1, 2]


def test_pecas_de_sempre_entram_nos_2_looks(cliente):
    a = _armario(cliente)
    r = cliente.put("/ocasioes/faculdade/fixas", json={"pecas": [a["tenis"], a["short"]]})
    assert [p["id"] for p in r.json()] == [a["tenis"], a["short"]]
    for l in cliente.post("/looks/sugerir", json={"ocasiao": "faculdade"}).json():
        ids = [p["id"] for p in l["pecas"]]
        assert a["tenis"] in ids and a["short"] in ids and a["calca"] not in ids  # short ganha da calça
    # em outra ocasião não vale
    assert cliente.get("/ocasioes/festa/fixas").json() == []
    assert cliente.put("/ocasioes/inventada/fixas", json={"pecas": []}).status_code == 404


def test_nao_gostei_vira_regra(cliente):
    _armario(cliente)
    look = cliente.post("/looks/sugerir", json={"ocasiao": "faculdade"}).json()[0]
    r = cliente.post(f"/looks/{look['id']}/nao-gostei", json={"texto": "decote grande não"})
    assert r.json()["status"] == "descartado"
    prefs = cliente.get("/preferencias").json()
    assert [(p["texto"], p["contexto"]) for p in prefs] == [("decote grande não", "faculdade")]
    assert cliente.delete(f"/preferencias/{prefs[0]['id']}").status_code == 204
    assert cliente.get("/preferencias").json() == []


def test_regras_e_fixas_vao_no_pedido():
    pr = ia.prompt_looks([], "facul", "faculdade", None, None, ["evitar: vestido (quando: faculdade)"], [7, 9])
    assert "vestido" in pr and "[7, 9]" in pr


def test_imagem_do_look_respeita_calca_comprida():
    pecas = [{"papel": "parte_de_cima", "tipo": "cropped"},
             {"papel": "parte_de_baixo", "tipo": "calca", "comprimento": "quase_no_chao", "caimento": "solto",
              "regras_visuais": ["wide leg"]},
             {"papel": "calcado", "tipo": "tenis"}]
    pr = ia.prompt_imagem_look(pecas)
    assert "cobre a parte de cima do calçado" in pr and "quase no chao" in pr and "wide leg" in pr
    assert "caimento solto" in pr


def test_manequim_entra_na_imagem_do_look(cliente):
    assert cliente.get("/manequim").json() is None
    assert cliente.post("/manequim", data={"descricao": ""}).status_code == 422
    r = cliente.post("/manequim", data={"descricao": "1,62m, curvilínea, pele morena, cabelo cacheado"},
                     files={"foto": ("eu.jpg", foto("pink"), "image/jpeg")})
    assert r.status_code == 201, r.text
    assert r.json()["arquivo"].startswith("manequim/")
    _armario(cliente)
    look = cliente.post("/looks/sugerir", json={}).json()[0]
    assert cliente.post(f"/looks/{look['id']}/refazer-imagem").status_code == 409  # ainda não aprovado
    cliente.post(f"/looks/{look['id']}/aprovar")
    esperar(lambda: cliente.get(f"/looks/{look['id']}").json()["imagem_status"] == "pronta")
    antes = cliente.get(f"/looks/{look['id']}").json()["imagem"]
    cliente.post(f"/looks/{look['id']}/refazer-imagem")
    esperar(lambda: cliente.get(f"/looks/{look['id']}").json()["imagem"] != antes)
    assert "modelo-base" in ia.prompt_imagem_look([{"papel": "parte_de_cima"}], True)


def test_descricao_do_manequim_vem_da_configuracao(monkeypatch):
    from app import config, ia
    pecas = [{"papel": "parte_de_cima"}]
    assert "use exatamente esse corpo. Mesmas" in ia.prompt_imagem_look(pecas)
    monkeypatch.setattr(config, "MANEQUIM_DESCRICAO", "corpo de teste")
    assert "use exatamente esse corpo (corpo de teste). Mesmas" in ia.prompt_imagem_look(pecas)
    assert "corpo de teste" not in ia.prompt_imagem_look(pecas, True)


def test_prompt_imagem_look_usa_o_manequim_e_as_regras_dela():
    from app import ia
    assert ia.MANEQUIM.exists()
    p = ia.prompt_imagem_look([{"descricao_curta": "calça jeans clara", "papel": "parte_de_baixo",
                                "comprimento": "longo", "descricao_livre": "larga e baixa"}])
    assert "PRIMEIRA imagem é o manequim" in p
    assert "cobre a parte de cima do calçado" in p and "amassadinho" in p
    assert "larga e baixa" in p and "PARTE LIVRE" in p and "DE FRENTE" in p and "descolada" in p


def test_ajustar_guarda_versoes_e_volta(cliente):
    _armario(cliente)
    look = cliente.post("/looks/sugerir", json={}).json()[0]
    lid = look["id"]
    assert cliente.post(f"/looks/{lid}/ajustar", json={"texto": "x"}).status_code == 409  # ainda sem imagem
    cliente.post(f"/looks/{lid}/aprovar")
    esperar(lambda: cliente.get(f"/looks/{lid}").json()["imagem_status"] == "pronta")
    v1 = cliente.get(f"/looks/{lid}").json()["imagem"]
    assert cliente.post(f"/looks/{lid}/ajustar", json={"texto": "  "}).status_code == 422
    r = cliente.post(f"/looks/{lid}/ajustar", json={"texto": "deixe a jaqueta aberta"})
    assert r.status_code == 200, r.text
    esperar(lambda: cliente.get(f"/looks/{lid}").json()["imagem_status"] == "pronta")
    l = cliente.get(f"/looks/{lid}").json()
    assert l["imagem"] != v1 and len(l["versoes"]) == 2
    assert l["versoes"][1]["ajuste_texto"] == "deixe a jaqueta aberta" and l["versoes"][1]["atual"] == 1
    # gerar de novo: do zero, sem texto de ajuste
    cliente.post(f"/looks/{lid}/refazer-imagem")
    esperar(lambda: len(cliente.get(f"/looks/{lid}").json()["versoes"]) == 3
            and cliente.get(f"/looks/{lid}").json()["imagem_status"] == "pronta")
    assert cliente.get(f"/looks/{lid}").json()["versoes"][2]["ajuste_texto"] is None
    # voltar para a primeira, sem gastar crédito
    primeira = l["versoes"][0]["id"]
    l = cliente.post(f"/looks/{lid}/versoes/{primeira}/usar").json()
    assert l["imagem"] == v1 and [v["atual"] for v in l["versoes"]] == [1, 0, 0]


def test_prompt_de_ajuste_muda_so_o_pedido():
    p = ia.prompt_ajuste_look([{"tipo": "calca", "papel": "parte_de_baixo", "cor_principal": "azul"}], "tire a bolsa")
    assert "PEDIDO DELA: tire a bolsa" in p and "Mude SÓ isso" in p
    assert "CHROMA KEY" in p and ia.REGRAS_DELA[0] in p  # regras fixas de sempre continuam


def test_usei_hoje_no_look_e_na_peca(cliente):
    a = _armario(cliente)
    look = cliente.post("/looks/sugerir", json={"origem": "do_dia"}).json()[0]
    hoje = cliente.get("/looks/hoje").json()
    assert len(hoje["sugestoes"]) == 2 and hoje["usado"] is None
    l = cliente.post(f"/looks/{look['id']}/usei-hoje").json()
    assert l["usado_hoje"] and l["usos"] == 1
    p = cliente.get(f"/pecas/{look['pecas'][0]['id']}").json()
    assert p["usado_hoje"] and p["usos"] == 1
    # tocar de novo no mesmo dia não conta duas vezes
    assert cliente.post(f"/pecas/{p['id']}/usos").json()["usos"] == 1
    assert cliente.get("/looks/hoje").json()["usado"]["id"] == look["id"]
    # desfazer
    assert not cliente.delete(f"/looks/{look['id']}/usei-hoje").json()["usado_hoje"]
    assert cliente.get(f"/pecas/{p['id']}").json()["usos"] == 0
    assert cliente.post(f"/pecas/{a['short']}/usos").json()["usado_hoje"]
    assert not cliente.delete(f"/pecas/{a['short']}/usos/hoje").json()["usado_hoje"]


def test_novo_look_do_dia_troca_as_sugestoes_de_hoje(cliente):
    _armario(cliente)
    cliente.post("/looks/sugerir", json={"origem": "do_dia"})
    novos = cliente.post("/looks/sugerir", json={"origem": "do_dia"}).json()
    assert [l["id"] for l in cliente.get("/looks/hoje").json()["sugestoes"]] == [l["id"] for l in novos]


def test_estilista_recebe_o_que_ela_usou():
    p = ia.prompt_looks([{"id": 1, "papel": "parte_de_cima"}], None, None, None, None, [], [],
                        ["2026-12-10: peças 1,4"])
    assert "NOS ÚLTIMOS DIAS" in p and "2026-12-10: peças 1,4" in p
    assert "NOS ÚLTIMOS DIAS" not in ia.prompt_looks([], None, None, None, None, [])


def test_clima_vira_vocabulario():
    assert ia.resumir_clima(31, 22, 70, 63)["clima"] == "calor"
    assert ia.resumir_clima(31, 22, 70, 63)["vai_chover"]
    assert ia.resumir_clima(22, 15, 0, 0)["clima"] == "ameno"
    assert ia.resumir_clima(16, 9, 0, 3)["clima"] == "frio"


def test_look_do_dia_pede_inovacao_e_nao_repetir():
    p = ia.prompt_looks([], None, None, None, None, [], [], [], [[1, 2, 3]])
    assert "MODO LOOK DO DIA" in p and "- [1, 2, 3]" in p
    assert "MODO LOOK DO DIA" not in ia.prompt_looks([], None, None, None, None, [])


def test_look_montado_por_ela_sem_ia(cliente):
    a = _armario(cliente)
    r = cliente.post("/looks", json={"pecas": [a["blusa"], a["calca"], a["tenis"]], "nome": "Do meu jeito"})
    assert r.status_code == 201, r.text
    l = r.json()
    assert l["status"] == "guardado" and l["imagem_status"] is None and l["nome"] == "Do meu jeito"
    assert [x["id"] for x in cliente.get("/looks").json()] == [l["id"]]
    # ainda sem imagem: dá para trocar peças; depois pede a imagem
    assert cliente.put(f"/looks/{l['id']}/pecas", json={"pecas": [a["camiseta"], a["short"]]}).status_code == 200
    assert cliente.post(f"/looks/{l['id']}/aprovar").json()["imagem_status"] in ("pendente", "pronta")
    assert cliente.post("/looks", json={"pecas": [a["blusa"], a["camiseta"]]}).status_code == 422


def test_pecas_escolhidas_entram_nos_2_looks(cliente):
    a = _armario(cliente)
    for l in cliente.post("/looks/sugerir", json={"pecas_escolhidas": [a["short"]]}).json():
        assert a["short"] in [p["id"] for p in l["pecas"]]


def test_look_do_dia_automatico_uma_vez_por_periodo(cliente, monkeypatch):
    from app import main
    _armario(cliente)
    chamadas = []
    original = ia.sugerir_looks
    monkeypatch.setattr(ia, "sugerir_looks", lambda *a, **k: chamadas.append(a[1]) or original(*a, **k))
    assert cliente.get("/looks/hoje").json()["montar_automatico"] is True
    primeiros = cliente.post("/looks/sugerir", json={"origem": "do_dia", "automatico": True}).json()
    de_novo = cliente.post("/looks/sugerir", json={"origem": "do_dia", "automatico": True}).json()
    assert [l["id"] for l in de_novo] == [l["id"] for l in primeiros] and len(chamadas) == 1  # não gastou de novo
    hoje = cliente.get("/looks/hoje").json()
    assert hoje["montar_automatico"] is False and len(hoje["sugestoes"]) == 2
    periodo = hoje["periodo"]
    assert ("DIA" if periodo == "dia" else "NOITE") in chamadas[0]
    # virou o outro período: as sugestões de antes saem da tela e pode montar o automático de novo
    outro = "noite" if periodo == "dia" else "dia"
    monkeypatch.setattr(main, "_periodo_agora", lambda c: outro)
    hoje = cliente.get("/looks/hoje").json()
    assert hoje["periodo"] == outro
    # (o filtro usa a hora em que o look foi criado: no outro período não há looks ainda)
    assert hoje["montar_automatico"] is True and hoje["sugestoes"] == []
    # o botão (não automático) continua montando outro quando ela quiser
    cliente.post("/looks/sugerir", json={"origem": "do_dia"})
    assert len(chamadas) == 2
