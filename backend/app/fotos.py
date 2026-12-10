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
