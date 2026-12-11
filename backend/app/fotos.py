"""Tratamento das fotos: abre HEIC do iPhone, corrige a rotação e salva em JPEG menor."""
import io
import uuid
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageStat
from pillow_heif import register_heif_opener

from . import armazem, config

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
    publicar(f"{pasta_rel}/{nome}")
    return f"{pasta_rel}/{nome}"


COR_FUNDO = (242, 242, 242)  # #F2F2F2: o mesmo fundo em todas as fotos IA
COR_ROSA = (235, 203, 208)  # #EBCBD0: o rosa que ela escolheu para o fundo das peças e dos looks (11/12)
COR_FUNDO_LOOK = COR_ROSA
COR_FUNDO_PECA = COR_ROSA  # a IA gera em #F2F2F2 (que ela acerta); o servidor troca pelo rosa


def padronizar_fundo(img: Image.Image, cor: tuple[int, int, int] = COR_FUNDO, rosado: bool = False,
                     pintar: tuple[int, int, int] | None = None) -> Image.Image:
    """`pintar`: cor que entra no lugar do fundo (ex.: o rosa das peças); sem ela, o próprio `cor`."""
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
    if pintar:
        fundo = Image.new("RGB", img.size, pintar)
    return Image.composite(fundo, img, mascara)


def _borda(k: Image.Image) -> list[int]:
    w, h = k.size
    m = max(2, min(w, h) // 50)
    valores = []
    for caixa in ((0, 0, w, m), (0, h - m, w, h), (0, 0, m, h), (w - m, 0, w, h)):
        valores += list(k.crop(caixa).tobytes())
    return sorted(valores)


def limites_chroma(k: Image.Image) -> tuple[int, int]:
    """Faixa de "quanto é fundo" (do canal chroma). Padrão 25 a 70; se o fundo da borda veio mais fraco, desce."""
    borda = _borda(k)
    fraco = borda[len(borda) // 10]  # 10% mais fracos da borda (a sombra/vinheta)
    alto = max(16, min(70, int(fraco * 0.8)))
    baixo = max(8, min(25, int(alto * 0.4)))
    return baixo, alto


def chroma_ok(img: Image.Image, chave: str) -> bool:
    """O fundo chroma veio forte o bastante para recortar? (borda quase toda com cor de chroma bem acima do resto)"""
    r, g, b = img.convert("RGB").split()
    if chave == "verde":
        k = ImageChops.subtract(g, ImageChops.lighter(r, b))
    else:
        k = ImageChops.subtract(ImageChops.darker(r, b), g)
    borda = _borda(k)
    return borda[len(borda) // 10] >= 20


def _so_a_figura(mascara: Image.Image) -> Image.Image:
    """Máscara (0/255) só com a parte ligada ao centro da figura (o manequim vestido); o resto some."""
    w, h = mascara.size
    f = 4  # em tamanho reduzido: rápido, e liga pedacinhos que quase se encostam
    pequena = mascara.resize((max(1, w // f), max(1, h // f))).point(lambda v: 255 if v > 60 else 0)
    pw, ph = pequena.size
    semente = next(((pw // 2 + dx, y) for y in range(ph * 2 // 5, ph * 4 // 5) for dx in (0, -pw // 10, pw // 10)
                    if pequena.getpixel((pw // 2 + dx, y)) == 255), None)
    if semente is None:
        return Image.new("L", mascara.size, 255)
    ImageDraw.floodfill(pequena, semente, 128)
    manter = pequena.point(lambda v: 255 if v == 128 else 0).filter(ImageFilter.MaxFilter(5))
    return manter.resize(mascara.size)


def trocar_fundo_chroma(img: Image.Image, chave: str, cor: tuple[int, int, int], sombra: str = "pes") -> Image.Image:
    """sombra: "pes" (look: elipse embaixo dos pés) ou "atras" (peça: sombra suave logo atrás dela)."""
    """Troca o fundo chroma key (verde ou magenta) pela cor dos looks, sem manchas, e põe uma sombra suave aos pés.

    A IA não acerta um tom pastel uniforme, mas acerta um verde/magenta chapado; o recorte por cor é exato.
    """
    img = img.convert("RGB")
    r, g, b = img.split()
    if chave == "verde":
        dom, outros = g, ImageChops.lighter(r, b)
    else:  # magenta: vermelho e azul altos, verde baixo
        dom, outros = ImageChops.darker(r, b), g
    k = ImageChops.subtract(dom, outros)  # quanto "é fundo"
    # a IA às vezes faz o fundo escuro/apagado (ex.: magenta acinzentado com vinheta): os limites se ajustam ao
    # fundo que veio de fato, medido nas bordas; com limites fixos o fundo ficava meio transparente e marrom
    baixo, alto = limites_chroma(k)
    alpha_fundo = k.point(lambda v: 0 if v < baixo else 255 if v > alto else int((v - baixo) * 255 / (alto - baixo)))
    # tira o reflexo da cor do fundo nas bordas (despill): o canal dominante não passa dos outros
    if chave == "verde":
        g = ImageChops.darker(g, ImageChops.lighter(r, b))
    else:
        excesso = ImageChops.subtract(ImageChops.darker(r, b), g)  # só onde vermelho E azul passam do verde
        r, b = ImageChops.subtract(r, excesso), ImageChops.subtract(b, excesso)
    figura = Image.merge("RGB", (r, g, b))
    mascara_fig = ImageOps.invert(alpha_fundo)
    if sombra == "pes":  # look: uma figura só; manchas soltas no fundo (textura que a IA fez) viram fundo
        mascara_fig = ImageChops.multiply(mascara_fig, _so_a_figura(mascara_fig))
    mascara_fig = mascara_fig.filter(ImageFilter.GaussianBlur(0.8))

    fundo = Image.new("RGB", img.size, cor)
    caixa = mascara_fig.point(lambda v: 255 if v > 128 else 0).getbbox()
    if caixa and sombra == "atras":  # peça: sombra suave e difusa atrás, levemente para baixo
        s = mascara_fig.point(lambda v: int(v * 0.45)).filter(ImageFilter.GaussianBlur(img.height * 0.015))
        s = ImageChops.offset(s, 0, int(img.height * 0.012))
        escuro = Image.new("RGB", img.size, tuple(int(c * 0.80) for c in cor))
        fundo = Image.composite(escuro, fundo, s)
    elif caixa:  # sombra suave e curta embaixo dos pés
        x0, _, x1, y1 = caixa
        sombra = Image.new("L", img.size, 0)
        larg = (x1 - x0) * 0.55
        cx, alt = (x0 + x1) / 2, max(10, img.height * 0.025)
        ImageDraw.Draw(sombra).ellipse((cx - larg / 2, y1 - alt * 0.6, cx + larg / 2, y1 + alt * 0.4), fill=90)
        sombra = sombra.filter(ImageFilter.GaussianBlur(img.height * 0.012))
        escuro = Image.new("RGB", img.size, tuple(int(c * 0.82) for c in cor))
        fundo = Image.composite(escuro, fundo, sombra)
    return Image.composite(figura, fundo, mascara_fig)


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
    publicar(novo)
    armazem.apagar(relativo)
    return novo


def caminho_absoluto(relativo: str) -> Path:
    """Caminho na pasta de fotos. Na nuvem, baixa o arquivo do banco se ele ainda não está no cache."""
    return armazem.garantir(relativo)


def publicar(relativo: str) -> None:
    """Chamar depois de gravar uma foto: na nuvem ela vai para o banco (junto com a versão _chroma.png, se houver)."""
    armazem.enviar(relativo)
    chroma = relativo.rsplit(".", 1)[0] + "_chroma.png"
    if (config.PASTA_FOTOS / chroma).is_file():
        armazem.enviar(chroma)
