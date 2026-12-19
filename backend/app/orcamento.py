"""Trava de créditos da IA (combinada em 11/12): o crédito é de US$ 10 por mês e renova todo mês.

Prioridade quando o mês aperta (pelo contador de gastos, que é estimativa):
- fichas das peças e sugestões de look (texto, baratos): nunca pausam;
- foto no manequim das peças: pausa a partir de US$ 6 (as peças entram com a foto original; dá para
  pedir uma peça "agora mesmo assim");
- imagens de look (e o manequim): pausam a partir de US$ 8,50, inclusive as pedidas "mesmo assim".
No mês seguinte o contador zera e a fila retoma sozinha, na ordem.
"""
from . import config


def gasto_do_mes(c) -> float:
    r = c.execute("SELECT COALESCE(SUM(custo),0) FROM gastos_ia "
                  "WHERE strftime('%Y-%m', criado_em, 'localtime') = strftime('%Y-%m', 'now', 'localtime')").fetchone()
    return float(r[0])


def situacao(c) -> dict:
    gasto = gasto_do_mes(c)
    retoma = c.execute("SELECT date('now','localtime','start of month','+1 month')").fetchone()[0]
    return {
        "gasto_mes": round(gasto, 4),
        "limite_fotos_pecas": config.LIMITE_FOTOS_PECAS,
        "limite_imagens_look": config.LIMITE_IMAGENS_LOOK,
        "fotos_pecas_pausadas": gasto >= config.LIMITE_FOTOS_PECAS,
        "imagens_look_pausadas": gasto >= config.LIMITE_IMAGENS_LOOK,
        "retoma_em": retoma,
    }
