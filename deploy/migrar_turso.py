"""Copia o banco e as fotos do notebook para o Turso (a nuvem). Roda NO NOTEBOOK, na pasta backend:

    .venv\\Scripts\\python ..\\deploy\\migrar_turso.py ..\\.env.vercel.local

O arquivo indicado (baixado com `vercel env pull`) tem TURSO_DATABASE_URL e TURSO_AUTH_TOKEN; nada é impresso.
Pode rodar de novo: só copia o que ainda não está lá (linhas pelo id; as fotos são substituídas).
"""
import sqlite3
import sys
import time
from pathlib import Path

from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import config, turso  # noqa: E402

env = dotenv_values(sys.argv[1])
url = env.get("TURSO_DATABASE_URL") or env.get("TURSO_URL")
token = env.get("TURSO_AUTH_TOKEN") or env.get("TURSO_TOKEN")
if not url or not token:
    sys.exit("faltou TURSO_DATABASE_URL / TURSO_AUTH_TOKEN no arquivo")

nuvem = turso.Conexao(url, token, config.AJUSTE_HORA)
nuvem.executescript((Path(config.__file__).parent / "schema.sql").read_text(encoding="utf-8"))

local = sqlite3.connect(config.ARQUIVO_BANCO)
from app.db import MIGRACOES  # noqa: E402
for sql in MIGRACOES:
    try:
        nuvem.execute(sql)
    except turso.ErroTurso as e:
        if "duplicate column" not in str(e):
            raise

tabelas = [r[0] for r in local.execute(
    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
for tabela in tabelas:
    cur = local.execute(f"SELECT * FROM {tabela}")
    colunas = [d[0] for d in cur.description]
    sql = f"INSERT OR IGNORE INTO {tabela} ({', '.join(colunas)}) VALUES ({', '.join('?' * len(colunas))})"
    linhas = cur.fetchall()
    for i in range(0, len(linhas), 50):
        nuvem.executar_varios([(sql, tuple(l)) for l in linhas[i:i + 50]])
    print(f"{tabela}: {len(linhas)} linhas")

fotos = [p for p in config.PASTA_FOTOS.rglob("*") if p.is_file()]
for n, p in enumerate(fotos, 1):
    rel = p.relative_to(config.PASTA_FOTOS).as_posix()
    nuvem.execute("INSERT OR REPLACE INTO arquivos (caminho, dados, criado_em) VALUES (?,?,?)",
                  (rel, p.read_bytes(), p.stat().st_mtime))
    if n % 25 == 0 or n == len(fotos):
        print(f"fotos: {n}/{len(fotos)}")
print("pronto", time.strftime("%H:%M"))
