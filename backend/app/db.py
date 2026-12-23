"""Acesso ao SQLite. Uma conexão por uso; o modo WAL deixa a fila e a API lerem ao mesmo tempo."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from . import config, turso

CAMPOS_LISTA = {"cores_secundarias", "regras_visuais", "climas", "estilos", "ocasioes", "detalhes", "duvidas"}


def iniciar() -> None:
    config.PASTA_FOTOS.mkdir(parents=True, exist_ok=True)
    with conectar() as c:
        c.executescript((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))
        for sql in MIGRACOES:  # colunas novas em bancos que já existiam
            try:
                c.execute(sql)
            except (sqlite3.OperationalError, turso.ErroTurso) as e:
                if "duplicate column" not in str(e):
                    raise


MIGRACOES = [
    "ALTER TABLE looks ADD COLUMN nome TEXT",
    "ALTER TABLE looks ADD COLUMN ocasiao TEXT",
    "ALTER TABLE looks ADD COLUMN imagem_status TEXT",  # NULL (não pedida), pendente, pronta, erro
    "ALTER TABLE looks ADD COLUMN imagem_erro TEXT",
    "ALTER TABLE looks ADD COLUMN imagem_ajuste TEXT",  # pedido de ajuste esperando na fila (NULL: gerar do zero)
    "ALTER TABLE fotos_ia ADD COLUMN forcar INTEGER NOT NULL DEFAULT 0",  # "gerar agora mesmo assim" (fura a trava de US$ 7)
    "ALTER TABLE fotos_ia ADD COLUMN lote TEXT",  # nome do pedido em lote do Gemini (batches/...) enquanto espera
]


@contextmanager
def conectar():
    if config.NUVEM:
        yield turso.Conexao(config.TURSO_URL, config.TURSO_TOKEN, config.AJUSTE_HORA)
        return
    c = sqlite3.connect(config.ARQUIVO_BANCO, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def linha_para_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    for k in CAMPOS_LISTA & d.keys():
        d[k] = json.loads(d[k] or "[]")
    if "pode_na_chuva" in d and d["pode_na_chuva"] is not None:
        d["pode_na_chuva"] = bool(d["pode_na_chuva"])
    if "nunca_sugerir" in d:
        d["nunca_sugerir"] = bool(d["nunca_sugerir"])
    return d
