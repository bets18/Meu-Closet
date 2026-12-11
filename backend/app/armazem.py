"""Onde as fotos moram.

No notebook: na pasta de fotos (nada a fazer aqui além de apagar e listar).
Na nuvem: na tabela `arquivos` do banco. A pasta local (/tmp) vira cache: `garantir` baixa o arquivo
quando alguém precisa abrir, e `enviar` sobe o que acabou de ser gravado.
"""
import fnmatch
import time
from pathlib import Path

from . import config, db


def _local(rel: str) -> Path:
    return config.PASTA_FOTOS / rel


def garantir(rel: str) -> Path:
    """Caminho local do arquivo; na nuvem, baixa do banco se ainda não está no cache."""
    p = _local(rel)
    p.parent.mkdir(parents=True, exist_ok=True)  # quem chama pode ir gravar aqui (foto nova da IA)
    if config.NUVEM and not p.is_file():
        with db.conectar() as c:
            r = c.execute("SELECT dados FROM arquivos WHERE caminho=?", (rel,)).fetchone()
        if r is not None:
            p.write_bytes(r[0])
    return p


def enviar(rel: str) -> None:
    """Depois de gravar um arquivo na pasta: na nuvem, guarda no banco (o /tmp some)."""
    if not config.NUVEM:
        return
    p = _local(rel)
    if p.is_file():
        with db.conectar() as c:
            c.execute("INSERT INTO arquivos (caminho, dados, criado_em) VALUES (?,?,?) "
                      "ON CONFLICT(caminho) DO UPDATE SET dados=excluded.dados", (rel, p.read_bytes(), time.time()))


def ler(rel: str) -> bytes | None:
    if config.NUVEM:
        with db.conectar() as c:
            r = c.execute("SELECT dados FROM arquivos WHERE caminho=?", (rel,)).fetchone()
        return r[0] if r else None
    p = _local(rel)
    return p.read_bytes() if p.is_file() else None


def apagar(rel: str) -> None:
    _local(rel).unlink(missing_ok=True)
    if config.NUVEM:
        with db.conectar() as c:
            c.execute("DELETE FROM arquivos WHERE caminho=?", (rel,))


def listar(padroes: list[str]) -> list[tuple[str, float]]:
    """(caminho relativo, quando foi criado) dos arquivos que batem com algum padrão (ex.: looks/*/look_*.jpg)."""
    if config.NUVEM:
        with db.conectar() as c:
            todos = [(r[0], r[1]) for r in c.execute("SELECT caminho, criado_em FROM arquivos")]
        return [(rel, t) for rel, t in todos if any(fnmatch.fnmatch(rel, p) for p in padroes)]
    achados = []
    for padrao in padroes:
        for p in config.PASTA_FOTOS.glob(padrao):
            achados.append((p.relative_to(config.PASTA_FOTOS).as_posix(), p.stat().st_mtime))
    return achados
