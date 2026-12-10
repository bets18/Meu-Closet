"""Acha peças repetidas (mesma foto/peça cadastrada duas vezes) ou muito parecidas.

Sem custo de IA:
- "mesma": as fotos originais são quase idênticas (hash da imagem) — provavelmente cadastrou duas vezes;
- "parecida": mesmo tipo, mesma cor principal e mesma estampa (ex.: duas calças jeans azul-claro lisas).
Você decide depois: é a mesma (arquiva a repetida), são parecidas (fica registrado) ou são diferentes (some o aviso).
"""
from PIL import Image

from .fotos import caminho_absoluto

DIST_MESMA = 8  # bits diferentes (de 64) para considerar a mesma foto


def hash_foto(relativo: str) -> tuple[int, tuple[int, int, int]] | None:
    """dHash 8x8 (formato da imagem, resiste a tamanho e compressão) + cor média (o hash sozinho não vê cor)."""
    try:
        with Image.open(caminho_absoluto(relativo)) as img:
            g = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
            media = img.convert("RGB").resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    except OSError:
        return None
    px = g.tobytes()
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = (bits << 1) | (px[y * 9 + x] > px[y * 9 + x + 1])
    return bits, media


def _mesma_foto(a, b) -> bool:
    (ha, ca), (hb, cb) = a, b
    return bin(ha ^ hb).count("1") <= DIST_MESMA and max(abs(x - y) for x, y in zip(ca, cb)) <= 30


def _principal(c, peca_id: int) -> str | None:
    r = c.execute("SELECT arquivo_original FROM fotos_peca WHERE peca_id=? ORDER BY principal DESC, id LIMIT 1",
                  (peca_id,)).fetchone()
    return r[0] if r else None


def detectar(c, peca_id: int) -> int:
    """Compara a peça com as outras (não arquivadas) e registra o que achar. Devolve quantas achou."""
    p = c.execute("SELECT id, tipo, cor_principal, estampa FROM pecas WHERE id=?", (peca_id,)).fetchone()
    if p is None:
        return 0
    foto = _principal(c, peca_id)
    h = hash_foto(foto) if foto else None
    achadas = 0
    outras = c.execute("SELECT id, tipo, cor_principal, estampa FROM pecas "
                       "WHERE id<>? AND status IN ('em_revisao','ativa')", (peca_id,)).fetchall()
    for o in outras:
        nivel = None
        foto_o = _principal(c, o["id"])
        h_o = hash_foto(foto_o) if foto_o else None
        if h is not None and h_o is not None and _mesma_foto(h, h_o):
            nivel = "mesma"
        elif p["tipo"] and p["tipo"] == o["tipo"] and p["cor_principal"] == o["cor_principal"] \
                and (p["estampa"] or "") == (o["estampa"] or ""):
            nivel = "parecida"
        if nivel:
            a, b = sorted((peca_id, o["id"]))
            # não mexe no que você já decidiu; só atualiza o palpite
            c.execute("INSERT INTO semelhancas (peca_a, peca_b, nivel) VALUES (?,?,?) "
                      "ON CONFLICT(peca_a, peca_b) DO UPDATE SET nivel=excluded.nivel WHERE decisao IS NULL",
                      (a, b, nivel))
            achadas += 1
    return achadas


def detectar_todas(c) -> None:
    for (pid,) in c.execute("SELECT id FROM pecas WHERE status IN ('em_revisao','ativa')").fetchall():
        detectar(c, pid)


def da_peca(c, peca_id: int) -> list[dict]:
    """Peças parecidas com esta que ainda contam (não marcadas como diferentes nem arquivadas)."""
    linhas = c.execute(
        """SELECT CASE WHEN s.peca_a=? THEN s.peca_b ELSE s.peca_a END AS outra, s.nivel, s.decisao
           FROM semelhancas s WHERE (s.peca_a=? OR s.peca_b=?) AND COALESCE(s.decisao,'') <> 'diferentes'""",
        (peca_id, peca_id, peca_id)).fetchall()
    out = []
    for r in linhas:
        o = c.execute(
            """SELECT p.id, p.tipo, p.status, p.descricao_curta, fi.arquivo AS foto_ia, fi.status AS foto_ia_status,
               (SELECT arquivo_original FROM fotos_peca f WHERE f.peca_id=p.id ORDER BY principal DESC, id LIMIT 1)
                 AS foto_original
               FROM pecas p LEFT JOIN fotos_ia fi ON fi.peca_id=p.id WHERE p.id=?""", (r["outra"],)).fetchone()
        if o and o["status"] in ("em_revisao", "ativa"):
            out.append({**dict(o), "nivel": r["nivel"], "decisao": r["decisao"]})
    # o que é provavelmente repetido aparece primeiro
    return sorted(out, key=lambda x: (x["decisao"] is not None, x["nivel"] != "mesma", x["id"]))
