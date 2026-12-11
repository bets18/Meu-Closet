"""Tratamento das fotos: abre HEIC do iPhone, corrige a rotação e salva em JPEG menor."""
import io
import uuid
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageStat
from pillow_heif import register_heif_opener

from . import config

register_heif_opener()

LADO_MAX = 1600  # px; suficiente para a IA e leve para o celular


def salvar_foto(conteudo: bytes, peca_id: int, prefixo: str = "orig") -> str:
    """Salva a foto da peça e devolve o caminho relativo à pasta de fotos."""
    return salvar_em(conteudo, f"pecas/{peca_id}", prefixo)


def salvar_em(conteudo: bytes, pasta_rel: str, prefixo: str) -> str:
    img = Image.open(io.BytesIO(conteudo))
    img = ImageOps.exif_transpose(img)  # foto de lado ou de cabeça para baixo fica em pé
    img = img.convert("RGB")
    img.thumbnail((LADO_MAX, LADO_MAX))
    pasta = config.PASTA_FOTOS / pasta_rel
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{prefixo}_{uuid.uuid4().hex[:8]}.jpg"
    img.save(pasta / nome, "JPEG", quality=88)
    return f"{pasta_rel}/{nome}"


COR_FUNDO = (242, 242, 242)  # #F2F2F2: o mesmo fundo em todas as fotos IA
COR_FUNDO_LOOK = (239, 221, 225)  # #EFDDE1: rosado suave, escolhido por ela (11/12)


def padronizar_fundo(img: Image.Image, cor: tuple[int, int, int] = COR_FUNDO, rosado: bool = False) -> Image.Image:
    """Deixa o fundo da foto IA exatamente #F2F2F2.

    A IA entrega fundos levemente diferentes (mais bege, mais branco). Aqui:
    1. mede a cor da borda (que é fundo) e corrige o tom da foto inteira para ela virar #F2F2F2;
    2. pinta exatamente de #F2F2F2 o que ficou quase igual ao fundo (a sombra, mais escura, fica).
    """
    img = img.convert("RGB")
    w, h = img.size
    m = max(4, int(min(w, h) * 0.03))
    faixas = [img.crop((0, 0, w, m)), img.crop((0, h - m, w, h)), img.crop((0, 0, m, h)), img.crop((w - m, 0, w, h))]
    borda = Image.new("RGB", (w * 2 + h * 2, m))
    x = 0
    for f in faixas:
        f = f if f.width >= f.height else f.rotate(90, expand=True)
        borda.paste(f, (x, 0))
        x += f.width
    medianas = ImageStat.Stat(borda).median
    ganhos = [min(1.15, max(0.85, alvo / max(1, med))) for alvo, med in zip(cor, medianas)]
    if rosado:  # não corrige o tom da foto inteira: deixava o manequim esverdeado
        ganhos = [1.0, 1.0, 1.0]
    canais = [c.point(lambda v, g=g: min(255, round(v * g))) for c, g in zip(img.split(), ganhos)]
    img = Image.merge("RGB", canais)

    fundo = Image.new("RGB", img.size, cor)
    dif = ImageChops.difference(img, fundo).split()
    maior = ImageChops.lighter(ImageChops.lighter(dif[0], dif[1]), dif[2])
    perto = maior.point(lambda v: 255 if v <= 8 else 0)
    if rosado:
        # fundo rosado dos looks: a IA erra o tom (mais escuro, mais salmão) e faz manchas. Vira fundo o que é
        # rosado (vermelho bem acima do verde: peça branca e manequim cinza ficam de fora), encosta na borda e
        # está perto da cor pedida OU da cor que a IA de fato usou na borda.
        r, g, _b = img.split()
        tom = ImageChops.subtract(r, g, offset=-11).point(lambda v: 255 if v > 0 else 0)
        dif_b = ImageChops.difference(img, Image.new("RGB", img.size, tuple(int(v) for v in medianas))).split()
        maior_b = ImageChops.lighter(ImageChops.lighter(dif_b[0], dif_b[1]), dif_b[2])
        parecido = ImageChops.lighter(maior.point(lambda v: 255 if v <= 45 else 0),
                                      maior_b.point(lambda v: 255 if v <= 35 else 0))
        perto = ImageChops.lighter(perto, ImageChops.multiply(tom, parecido))
        rosado_solto = ImageChops.multiply(tom, parecido)  # vãos fechados (entre braço e corpo) também
    # só conta como fundo o que encosta na borda: as partes claras DENTRO da peça (ex.: tênis branco) ficam intactas
    marcado = perto.copy()
    for x in range(0, w, 8):
        for y in (0, h - 1):
            if marcado.getpixel((x, y)) == 255:
                ImageDraw.floodfill(marcado, (x, y), 128)
    for y in range(0, h, 8):
        for x in (0, w - 1):
            if marcado.getpixel((x, y)) == 255:
                ImageDraw.floodfill(marcado, (x, y), 128)
    mascara = marcado.point(lambda v: 255 if v == 128 else 0)
    if rosado:
        mascara = ImageChops.lighter(mascara, rosado_solto)
    mascara = mascara.filter(ImageFilter.GaussianBlur(1.5))
    return Image.composite(fundo, img, mascara)


def girar_foto(relativo: str, sentido: str) -> str:
    """Gira a foto 90° ('direita' = sentido horário) e devolve o caminho novo.

    Salva com nome novo (o celular guarda a foto antiga em cache pelo nome) e apaga a antiga.
    """
    antigo = caminho_absoluto(relativo)
    with Image.open(antigo) as img:
        girada = img.rotate(-90 if sentido == "direita" else 90, expand=True)
    pasta, nome = relativo.rsplit("/", 1)
    prefixo = nome.split("_", 1)[0]
    novo = f"{pasta}/{prefixo}_{uuid.uuid4().hex[:8]}.jpg"
    girada.convert("RGB").save(caminho_absoluto(novo), "JPEG", quality=92)
    antigo.unlink(missing_ok=True)
    return novo


def caminho_absoluto(relativo: str) -> Path:
    return config.PASTA_FOTOS / relativo
