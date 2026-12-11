from PIL import Image, ImageDraw

from app.fotos import COR_FUNDO, padronizar_fundo


def _foto_ia(fundo, peca=(40, 40, 120)):
    img = Image.new("RGB", (300, 400), fundo)
    ImageDraw.Draw(img).rectangle((100, 120, 200, 300), fill=peca)
    return img


def test_fundo_bege_e_fundo_branco_viram_o_mesmo_cinza_claro():
    for fundo in [(245, 238, 225), (252, 252, 250), (236, 236, 236)]:
        out = padronizar_fundo(_foto_ia(fundo))
        assert out.getpixel((5, 5)) == COR_FUNDO
        assert out.getpixel((150, 380)) == COR_FUNDO


def test_parte_clara_dentro_da_peca_nao_vira_fundo():
    img = _foto_ia((245, 238, 225), peca=(60, 60, 60))
    ImageDraw.Draw(img).rectangle((130, 180, 170, 240), fill=(244, 237, 224))  # "branco" dentro da peça, cercado
    out = padronizar_fundo(img)
    assert out.getpixel((150, 210)) != COR_FUNDO


def test_a_peca_nao_some():
    out = padronizar_fundo(_foto_ia((245, 238, 225)))
    r, g, b = out.getpixel((150, 200))
    assert max(r, g, b) < 160  # continua escura, não virou fundo


def test_fundo_das_pecas_vira_rosa_sem_pintar_a_peca():
    from PIL import Image
    from app.fotos import COR_FUNDO_PECA, padronizar_fundo
    img = Image.new("RGB", (300, 400), (240, 238, 236))  # a IA entrega quase #F2F2F2
    img.paste((250, 250, 250), (100, 100, 200, 300))  # peça branca
    out = padronizar_fundo(img, pintar=COR_FUNDO_PECA)
    assert out.getpixel((5, 5)) == COR_FUNDO_PECA
    assert min(out.getpixel((150, 200))) >= 245  # a peça continua branca (não fica rosada)


def test_fundo_rosado_tira_manchas_sem_comer_peca_branca_nem_manequim():
    from PIL import Image
    from app.fotos import COR_FUNDO_LOOK, padronizar_fundo
    img = Image.new("RGB", (300, 400), (229, 193, 197))  # rosa mais escuro nos cantos
    img.paste((250, 224, 227), (40, 40, 260, 360))  # mancha clara em volta
    img.paste((255, 255, 255), (110, 100, 190, 200))  # blusa branca
    img.paste((200, 200, 196), (110, 200, 190, 300))  # manequim cinza
    out = padronizar_fundo(img, COR_FUNDO_LOOK, rosado=True)
    assert out.getpixel((5, 5)) == COR_FUNDO_LOOK and out.getpixel((60, 60)) == COR_FUNDO_LOOK
    assert out.getpixel((150, 150)) == (255, 255, 255) and out.getpixel((150, 250)) == (200, 200, 196)


def test_fundo_rosado_corrige_tom_salmao_escuro_e_vao_entre_braco_e_corpo():
    from PIL import Image
    from app.fotos import COR_FUNDO_LOOK, padronizar_fundo
    img = Image.new("RGB", (300, 400), (200, 160, 152))  # a IA fez um rosa mais escuro e salmão
    img.paste((205, 200, 195), (100, 80, 200, 320))  # manequim
    img.paste((205, 160, 152), (140, 150, 160, 200))  # vão fechado entre braço e corpo
    out = padronizar_fundo(img, COR_FUNDO_LOOK, rosado=True)
    assert out.getpixel((5, 5)) == COR_FUNDO_LOOK and out.getpixel((150, 175)) == COR_FUNDO_LOOK
    assert out.getpixel((120, 100)) == (205, 200, 195)


def test_chroma_verde_vira_fundo_rosado_liso_sem_tocar_na_roupa():
    from PIL import Image
    from app.fotos import COR_FUNDO_LOOK, trocar_fundo_chroma
    img = Image.new("RGB", (300, 400), (20, 178, 70))
    img.paste((40, 190, 80), (0, 0, 60, 60))  # verde levemente diferente (mancha)
    img.paste((250, 250, 250), (110, 100, 190, 200))  # blusa branca
    img.paste((120, 150, 200), (110, 200, 190, 380))  # calça jeans
    out = trocar_fundo_chroma(img, "verde", COR_FUNDO_LOOK)
    assert out.getpixel((5, 5)) == COR_FUNDO_LOOK and out.getpixel((280, 20)) == COR_FUNDO_LOOK
    assert out.getpixel((150, 150)) == (250, 250, 250) and out.getpixel((150, 300)) == (120, 150, 200)
    assert out.getpixel((150, 392)) != COR_FUNDO_LOOK  # sombra aos pés


def test_magenta_por_padrao_e_verde_quando_tem_peca_rosa():
    from app import ia
    assert ia.chave_do_look([{"cor_principal": "azul_claro"}]) == "magenta"
    assert ia.chave_do_look([{"cor_principal": "preto", "cores_secundarias": ["rosa"]}]) == "verde"
    assert "#FF00FF" in ia.prompt_imagem_look([{"papel": "parte_de_cima", "cor_principal": "azul"}])


def test_chroma_magenta_vira_fundo_rosado():
    from PIL import Image
    from app.fotos import COR_FUNDO_LOOK, trocar_fundo_chroma
    img = Image.new("RGB", (300, 400), (250, 10, 245))
    img.paste((250, 250, 250), (110, 100, 190, 200))
    img.paste((120, 150, 200), (110, 200, 190, 380))
    out = trocar_fundo_chroma(img, "magenta", COR_FUNDO_LOOK)
    assert out.getpixel((5, 5)) == COR_FUNDO_LOOK
    assert out.getpixel((150, 150)) == (250, 250, 250) and out.getpixel((150, 300)) == (120, 150, 200)


def test_fundo_chroma_apagado_com_vinheta_vira_rosa_limpo():
    """Look 15 (11/12): a IA fez um magenta escuro e acinzentado; o fundo saía marrom e manchado."""
    from PIL import ImageDraw
    from app.fotos import COR_FUNDO_LOOK, chroma_ok, trocar_fundo_chroma
    img = Image.new("RGB", (300, 400), (150, 62, 108))  # magenta apagado
    d = ImageDraw.Draw(img)
    d.rectangle((0, 330, 300, 400), fill=(184, 86, 143))  # parte mais clara embaixo (vinheta)
    d.rectangle((110, 80, 190, 360), fill=(80, 45, 40))  # a "pessoa": jaqueta marrom
    d.rectangle((20, 200, 24, 204), fill=(120, 90, 90))  # mancha solta no fundo
    assert chroma_ok(img, "magenta")
    out = trocar_fundo_chroma(img, "magenta", COR_FUNDO_LOOK)
    for p in [(5, 5), (295, 5), (5, 395), (60, 150), (22, 202)]:
        assert max(abs(a - b) for a, b in zip(out.getpixel(p), COR_FUNDO_LOOK)) < 30, p
    assert max(abs(a - b) for a, b in zip(out.getpixel((150, 200)), (80, 45, 40))) < 15


def test_chroma_fraco_demais_pede_outra_imagem():
    from app.fotos import chroma_ok
    assert not chroma_ok(Image.new("RGB", (300, 400), (120, 110, 112)), "magenta")
    assert chroma_ok(Image.new("RGB", (300, 400), (255, 0, 255)), "magenta")
