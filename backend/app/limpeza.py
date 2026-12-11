"""Limpeza das versões de imagem, como aprovado no modelo de dados (09/12):
guardar todas as versões por 30 dias; depois, só as aprovadas (as que estão em uso).

Só apaga imagens geradas pela IA (fotos IA das peças e imagens de look) que:
- não estão em uso (não são a foto IA atual da peça nem a imagem aprovada do look), e
- foram criadas há mais de 30 dias.
As fotos originais que ela tirou nunca são apagadas.
"""
import logging
import time

from . import config, db

DIAS = 30
log = logging.getLogger("limpeza")


def limpar(dias: int = DIAS) -> int:
    limite = time.time() - dias * 86400
    apagadas = 0
    with db.conectar() as c:
        # versões de look não aprovadas e antigas
        velhas = c.execute(
            "SELECT id, arquivo FROM imagens_look WHERE aprovada=0 AND criada_em < datetime('now', ?)",
            (f"-{dias} days",)).fetchall()
        for img_id, arquivo in velhas:
            c.execute("UPDATE imagens_look SET anterior_id=NULL WHERE anterior_id=?", (img_id,))
            c.execute("DELETE FROM imagens_look WHERE id=?", (img_id,))
            caminho = config.PASTA_FOTOS / arquivo
            if caminho.is_file():
                caminho.unlink()
            apagadas += 1
        em_uso = {r[0] for r in c.execute("SELECT arquivo FROM fotos_ia WHERE arquivo IS NOT NULL")}
        em_uso |= {r[0] for r in c.execute("SELECT arquivo FROM imagens_look")}
    # arquivos de versões antigas que nenhuma linha usa mais (ex.: foto IA refeita)
    for padrao in ("pecas/*/ia_*.jpg", "looks/*/look_*.jpg"):
        for caminho in config.PASTA_FOTOS.glob(padrao):
            relativo = caminho.relative_to(config.PASTA_FOTOS).as_posix()
            if relativo not in em_uso and caminho.stat().st_mtime < limite:
                caminho.unlink()
                apagadas += 1
    if apagadas:
        log.info("limpeza: %s versões antigas apagadas", apagadas)
    return apagadas
