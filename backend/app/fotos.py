"""Tratamento das fotos: abre HEIC do iPhone, corrige a rotação e salva em JPEG menor."""
import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from . import config

register_heif_opener()

LADO_MAX = 1600  # px; suficiente para a IA e leve para o celular


def salvar_foto(conteudo: bytes, peca_id: int, prefixo: str = "orig") -> str:
    """Salva a foto da peça e devolve o caminho relativo à pasta de fotos."""
    img = Image.open(io.BytesIO(conteudo))
    img = ImageOps.exif_transpose(img)  # foto de lado ou de cabeça para baixo fica em pé
    img = img.convert("RGB")
    img.thumbnail((LADO_MAX, LADO_MAX))
    pasta = config.PASTA_FOTOS / "pecas" / str(peca_id)
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{prefixo}_{uuid.uuid4().hex[:8]}.jpg"
    img.save(pasta / nome, "JPEG", quality=88)
    return f"pecas/{peca_id}/{nome}"


def caminho_absoluto(relativo: str) -> Path:
    return config.PASTA_FOTOS / relativo


def girar_foto(relativo: str, peca_id: int, graus: int) -> str:
    """Gira a foto (sentido horário) e salva com nome novo, para o celular não mostrar a antiga do cache."""
    img = Image.open(caminho_absoluto(relativo))
    img = img.rotate(-graus, expand=True)  # PIL gira no sentido anti-horário
    pasta = config.PASTA_FOTOS / "pecas" / str(peca_id)
    prefixo = relativo.rsplit("/", 1)[-1].split("_")[0].split(".")[0]  # orig ou ia
    nome = f"{prefixo}_{uuid.uuid4().hex[:8]}.jpg"
    img.convert("RGB").save(pasta / nome, "JPEG", quality=88)
    caminho_absoluto(relativo).unlink(missing_ok=True)
    return f"pecas/{peca_id}/{nome}"


FUNDO = (242, 242, 242)  # #F2F2F2, o mesmo fundo para todas as peças


def padronizar_fundo(img: Image.Image) -> Image.Image:
    """Deixa o fundo exatamente #F2F2F2, seja qual for o tom que a IA usou.

    1. Mede a cor do fundo nas bordas e corrige o tom da foto inteira (balanço de branco),
       então a sombra e a peça continuam naturais.
    2. Pinta de #F2F2F2 liso o fundo que encosta na borda, com transição suave.
    """
    from PIL import ImageChops, ImageDraw, ImageFilter, ImageStat

    img = img.convert("RGB")
    w, h = img.size
    m = max(4, min(w, h) // 50)
    faixas = [img.crop((0, 0, w, m)), img.crop((0, h - m, w, h)),
              img.crop((0, 0, m, h)), img.crop((w - m, 0, w, h))]
    medias = [ImageStat.Stat(f).median for f in faixas]
    fundo = [sorted(c[i] for c in medias)[2] for i in range(3)]  # mediana das 4 bordas
    if min(fundo) < 150:  # borda escura: não parece fundo de catálogo, não mexe
        return img
    luts = []
    for canal, alvo in zip(fundo, FUNDO):
        g = min(1.15, max(0.9, alvo / max(canal, 1)))  # limite: não muda muito a cor da peça
        luts += [min(255, round(v * g)) for v in range(256)]
    img = img.point(luts)

    marca = img.copy()
    for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
                 (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)):
        if max(abs(a - b) for a, b in zip(marca.getpixel((x, y)), FUNDO)) <= 14:
            ImageDraw.floodfill(marca, (x, y), (255, 0, 255), thresh=14)
    r, g, b = marca.split()
    mascara = ImageChops.multiply(ImageChops.multiply(r.point(lambda v: 255 if v == 255 else 0),
                                                      g.point(lambda v: 255 if v == 0 else 0)),
                                  b.point(lambda v: 255 if v == 255 else 0))
    mascara = mascara.filter(ImageFilter.GaussianBlur(2))
    return Image.composite(Image.new("RGB", img.size, FUNDO), img, mascara)
