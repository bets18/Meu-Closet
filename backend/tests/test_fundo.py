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


def test_fundo_do_look_tem_cor_propria():
    from PIL import Image
    from app.fotos import COR_FUNDO_LOOK, padronizar_fundo
    img = Image.new("RGB", (300, 400), (236, 222, 226))
    img.paste((250, 250, 250), (100, 100, 200, 300))  # manequim claro
    out = padronizar_fundo(img, COR_FUNDO_LOOK)
    assert out.getpixel((5, 5)) == COR_FUNDO_LOOK
    assert min(out.getpixel((150, 200))) >= 235  # o manequim continua claro e se destaca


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
