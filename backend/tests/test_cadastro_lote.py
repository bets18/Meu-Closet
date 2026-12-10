import io

from PIL import Image
from pillow_heif import register_heif_opener

from app import ia
from .conftest import esperar, foto

register_heif_opener()


def test_sem_senha_e_recusado(cliente):
    r = cliente.get("/pecas", headers={"X-Senha": "errada"})
    assert r.status_code == 401


def test_lote_cada_foto_vira_uma_peca(cliente):
    arquivos = [("fotos", (f"f{i}.jpg", foto(), "image/jpeg")) for i in range(5)]
    r = cliente.post("/pecas/lote", files=arquivos)
    assert r.status_code == 201, r.text
    lote, ids = r.json()["lote"], r.json()["pecas"]
    assert len(ids) == 5

    esperar(lambda: cliente.get(f"/lotes/{lote}").json()["fotos_ia_prontas"] == 5)
    prog = cliente.get(f"/lotes/{lote}").json()
    assert prog["fichas_prontas"] == 5
    assert prog["por_status"] == {"em_revisao": 5}
    p = prog["pecas"][0]
    assert p["tipo"] == "blusa" and p["papel"] == "parte_de_cima"
    assert p["comprimento"] == "cintura" and p["regras_visuais"]
    # a foto IA é servida em 3:4
    img = Image.open(io.BytesIO(cliente.get(f"/fotos/{p['foto_ia']}").content))
    assert img.size == (900, 1200)


def test_grupos_juntam_frente_e_costas_e_observacao(cliente):
    arquivos = [("fotos", (f"f{i}.jpg", foto(), "image/jpeg")) for i in range(3)]
    r = cliente.post("/pecas/lote", files=arquivos,
                     data={"grupos": "[[0,1],[2]]", "observacoes": '["vai quase até o chão", null]'})
    assert r.status_code == 201, r.text
    ids = r.json()["pecas"]
    assert len(ids) == 2
    p = cliente.get(f"/pecas/{ids[0]}").json()
    assert [f["lado"] for f in p["fotos"]] == ["frente", "costas"]
    assert p["descricao_livre"] == "vai quase até o chão"


def test_grupos_invalidos(cliente):
    arquivos = [("fotos", (f"f{i}.jpg", foto(), "image/jpeg")) for i in range(2)]
    assert cliente.post("/pecas/lote", files=arquivos, data={"grupos": "[[0]]"}).status_code == 400


def test_heic_e_foto_deitada_sao_convertidas(cliente):
    b = io.BytesIO()
    img = Image.new("RGB", (600, 400), "blue")
    exif = img.getexif()
    exif[0x0112] = 6  # iPhone: girar 90°
    img.save(b, "HEIF", exif=exif.tobytes())
    r = cliente.post("/pecas/lote", files=[("fotos", ("IMG_1.HEIC", b.getvalue(), "image/heic"))])
    assert r.status_code == 201, r.text
    p = cliente.get(f"/pecas/{r.json()['pecas'][0]}").json()
    salva = Image.open(io.BytesIO(cliente.get(f"/fotos/{p['fotos'][0]['arquivo_original']}").content))
    assert salva.format == "JPEG" and salva.size == (400, 600)


def test_revisar_confirmar_e_armario(cliente):
    r = cliente.post("/pecas/lote", files=[("fotos", ("a.jpg", foto(), "image/jpeg"))])
    pid = r.json()["pecas"][0]
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["status"] == "em_revisao")
    assert cliente.get("/pecas").json() == []  # ainda não está no armário

    r = cliente.patch(f"/pecas/{pid}", json={"tipo": "vestido", "comprimento": "quase_no_chao",
                                               "regras_visuais": ["barra cobre o tornozelo"]})
    assert r.status_code == 200 and r.json()["papel"] == "peca_unica"
    assert cliente.patch(f"/pecas/{pid}", json={"cor_principal": "azul-bebe"}).status_code == 400

    assert cliente.post(f"/pecas/{pid}/confirmar").json()["status"] == "ativa"
    cliente.post(f"/pecas/{pid}/usos")
    armario = cliente.get("/pecas", params={"papel": "peca_unica"}).json()
    assert [p["id"] for p in armario] == [pid] and armario[0]["usos"] == 1
    assert cliente.get("/pecas", params={"papel": "calcado"}).json() == []


def test_erro_da_ia_tenta_de_novo_e_marca_erro(cliente, monkeypatch):
    chamadas = []

    def falha(*a, **k):
        chamadas.append(1)
        raise ia.ErroIA("Gemini respondeu 503")

    monkeypatch.setattr(ia, "gerar_ficha", falha)
    pid = cliente.post("/pecas/lote", files=[("fotos", ("a.jpg", foto(), "image/jpeg"))]).json()["pecas"][0]
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["status"] == "erro")
    assert len(chamadas) == 3
    assert "503" in cliente.get(f"/pecas/{pid}").json()["erro"]

    monkeypatch.setattr(ia, "gerar_ficha", lambda fotos, obs: ia.validar_ficha({"tipo": "saia"}))
    assert cliente.post(f"/pecas/{pid}/tentar-de-novo").status_code == 200
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["status"] == "em_revisao")
    assert cliente.get(f"/pecas/{pid}").json()["tipo"] == "saia"


def test_validar_ficha_descarta_valores_fora_da_lista():
    f = ia.validar_ficha({"tipo": "kimono", "cor_principal": "azul", "estilos": ["boho", "gotico", "casual", "sexy"],
                          "formalidade": 9})
    assert f["tipo"] == "outro" and f["papel"] == "acessorio"
    assert f["estilos"] == ["boho", "casual"]
    assert f["formalidade"] == 5
    assert any("kimono" in d for d in f["duvidas"])


def test_lote_grande_em_partes_e_pendentes(cliente):
    r1 = cliente.post("/pecas/lote", files=[("fotos", ("a.jpg", foto(), "image/jpeg"))])
    lote = r1.json()["lote"]
    r2 = cliente.post("/pecas/lote", files=[("fotos", ("b.jpg", foto(), "image/jpeg"))], data={"lote": lote})
    assert r2.json()["lote"] == lote
    esperar(lambda: cliente.get(f"/lotes/{lote}").json()["fichas_prontas"] == 2)
    assert cliente.get("/lotes/pendentes").json()["total"] == 2
    assert cliente.post("/pecas/confirmar-todas", params={"lote": lote}).json()["confirmadas"] == 2
    assert cliente.get("/lotes/pendentes").json()["total"] == 0
    assert len(cliente.get("/pecas").json()) == 2


def test_fichas_antes_das_fotos_ia(cliente, monkeypatch):
    ordem = []
    ficha_original, foto_original = ia.gerar_ficha, ia.gerar_foto_ia
    monkeypatch.setattr(ia, "gerar_ficha", lambda *a: (ordem.append("ficha"), ficha_original(*a))[1])
    monkeypatch.setattr(ia, "gerar_foto_ia", lambda *a: (ordem.append("foto"), foto_original(*a))[1])
    arquivos = [("fotos", (f"f{i}.jpg", foto(), "image/jpeg")) for i in range(6)]
    lote = cliente.post("/pecas/lote", files=arquivos).json()["lote"]
    esperar(lambda: cliente.get(f"/lotes/{lote}").json()["fotos_ia_prontas"] == 6)
    assert ordem[:6] == ["ficha"] * 6


def test_girar_foto(cliente):
    pid = cliente.post("/pecas/lote", files=[("fotos", ("a.jpg", foto(tamanho=(600, 400)), "image/jpeg"))]).json()["pecas"][0]
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["foto_ia_status"] == "pronta")
    antigo = cliente.get(f"/pecas/{pid}").json()["foto_original"]
    r = cliente.post(f"/pecas/{pid}/girar", params={"graus": 270})
    assert r.status_code == 200, r.text
    novo = r.json()["foto_original"]
    assert novo != antigo
    assert Image.open(io.BytesIO(cliente.get(f"/fotos/{novo}").content)).size == (400, 600)
    ia_antes = r.json()["foto_ia"]
    r = cliente.post(f"/pecas/{pid}/girar", params={"graus": 90, "foto": "ia"})
    assert r.json()["foto_ia"] != ia_antes
    assert Image.open(io.BytesIO(cliente.get(f"/fotos/{r.json()['foto_ia']}").content)).size == (1200, 900)
    assert cliente.post(f"/pecas/{pid}/girar", params={"graus": 45}).status_code == 400


def test_ler_de_novo_refaz_a_foto_ia_com_a_observacao(cliente, monkeypatch):
    prompts = []
    foto_original = ia.gerar_foto_ia
    monkeypatch.setattr(ia, "gerar_foto_ia", lambda f, ficha, d: (prompts.append(ia.prompt_foto_ia(ficha)), foto_original(f, ficha, d))[1])
    pid = cliente.post("/pecas/lote", files=[("fotos", ("a.jpg", foto(), "image/jpeg"))]).json()["pecas"][0]
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["foto_ia_status"] == "pronta")
    primeira = cliente.get(f"/pecas/{pid}").json()["foto_ia"]
    cliente.patch(f"/pecas/{pid}", json={"descricao_livre": "tem alças finas"})
    cliente.post(f"/pecas/{pid}/tentar-de-novo")
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["foto_ia"] not in (None, primeira)
            and cliente.get(f"/pecas/{pid}").json()["foto_ia_status"] == "pronta")
    assert "tem alças finas" in prompts[-1]


def test_prompt_foto_ia_de_calcado_mostra_o_par():
    from app import ia
    tenis = ia.prompt_foto_ia({"papel": "calcado", "cor_principal": "branco", "descricao_curta": "tênis"})
    assert "PAR" in tenis and "ghost mannequin" not in tenis
    blusa = ia.prompt_foto_ia({"papel": "parte_de_cima", "cor_principal": "preto", "descricao_curta": "blusa"})
    assert "ghost mannequin" in blusa


def test_prompt_foto_ia_de_peca_clara_pede_sombra_sem_mudar_o_fundo():
    from app import ia
    branca = ia.prompt_foto_ia({"papel": "parte_de_cima", "cor_principal": "branco", "descricao_curta": "blusa"})
    assert "sombra suave" in branca and "#F2F2F2" in branca
    preta = ia.prompt_foto_ia({"papel": "parte_de_cima", "cor_principal": "preto", "descricao_curta": "blusa"})
    assert "sombra suave" not in preta


def test_padronizar_fundo_deixa_qualquer_tom_em_f2f2f2():
    from PIL import Image, ImageDraw
    from app.fotos import padronizar_fundo
    for tom in [(238, 230, 214), (250, 250, 250), (228, 228, 228)]:
        img = Image.new("RGB", (300, 400), tom)
        ImageDraw.Draw(img).rectangle((100, 100, 200, 300), fill=(20, 20, 20))
        out = padronizar_fundo(img)
        assert out.getpixel((3, 3)) == (242, 242, 242)
        assert out.getpixel((150, 200))[0] < 40  # a peça não vira fundo


def test_padronizar_fundo_nao_apaga_peca_branca():
    from PIL import Image, ImageDraw
    from app.fotos import padronizar_fundo
    img = Image.new("RGB", (300, 400), (240, 238, 232))
    ImageDraw.Draw(img).ellipse((60, 150, 240, 260), fill=(252, 251, 248))  # tênis branco
    out = padronizar_fundo(img)
    assert out.getpixel((3, 3)) == (242, 242, 242)
    assert min(out.getpixel((150, 205))) >= 250  # o tênis continua mais branco que o fundo
