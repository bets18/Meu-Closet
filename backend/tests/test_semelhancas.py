from .conftest import esperar, foto


def _cadastrar(cliente, *fotos):
    r = cliente.post("/pecas/lote", files=[("fotos", (f"f{i}.jpg", f, "image/jpeg")) for i, f in enumerate(fotos)])
    assert r.status_code == 201, r.text
    ids = r.json()["pecas"]
    esperar(lambda: all(cliente.get(f"/pecas/{i}").json()["status"] == "em_revisao" for i in ids))
    return ids


def test_mesma_foto_duas_vezes_e_marcada_como_mesma(cliente):
    a, = _cadastrar(cliente, foto("red"))
    b, = _cadastrar(cliente, foto("red"))
    p = cliente.get(f"/pecas/{b}").json()
    assert [(s["id"], s["nivel"]) for s in p["semelhantes"]] == [(a, "mesma")]
    assert p["semelhantes_a_conferir"] == 1


def test_mesmo_tipo_e_cor_e_parecida(cliente):
    # IA de mentira dá a mesma ficha (blusa preta) para tudo; fotos bem diferentes
    a, b = _cadastrar(cliente, foto("red"), foto("blue", tamanho=(600, 400)))
    import io
    from PIL import Image, ImageDraw
    buf = io.BytesIO()
    img = Image.new("RGB", (400, 600), "white")
    ImageDraw.Draw(img).rectangle((0, 0, 200, 600), fill="black")
    img.save(buf, "JPEG")
    c, = _cadastrar(cliente, buf.getvalue())
    niveis = {s["id"]: s["nivel"] for s in cliente.get(f"/pecas/{c}").json()["semelhantes"]}
    assert niveis[a] == "parecida"
    # fotos lisas de cores diferentes não são "a mesma foto"
    assert {s["id"]: s["nivel"] for s in cliente.get(f"/pecas/{b}").json()["semelhantes"]}[a] == "parecida"


def test_decidir_mesma_arquiva_a_repetida_e_diferentes_some_o_aviso(cliente):
    a, = _cadastrar(cliente, foto("red"))
    b, = _cadastrar(cliente, foto("red"))
    r = cliente.post(f"/pecas/{b}/semelhantes/{a}", json={"decisao": "mesma"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "arquivada"

    c, = _cadastrar(cliente, foto("red"))
    r = cliente.post(f"/pecas/{c}/semelhantes/{a}", json={"decisao": "diferentes"})
    assert r.json()["semelhantes"] == [] and r.json()["semelhantes_a_conferir"] == 0
    # o servidor reinicia e recalcula: a decisão continua valendo
    assert cliente.get(f"/pecas/{a}").json()["semelhantes_a_conferir"] == 0
