"""Copia o banco e as fotos do notebook para o app na nuvem, pela própria API dele (com a senha do app).
Roda NO NOTEBOOK, na pasta backend:

    .venv\\Scripts\\python ..\\deploy\\migrar_nuvem.py https://ENDERECO-DO-SITE/api

A senha vem do backend/.env (APP_SENHA); nada é impresso. Pode rodar de novo: linhas que já existem
(pelo id) ficam como estão; as fotos são regravadas.
"""
import json
import sqlite3
import sys
from pathlib import Path

import httpx
from dotenv import dotenv_values

base = sys.argv[1].rstrip("/")
backend = Path(__file__).resolve().parent.parent / "backend"
senha = dotenv_values(backend / ".env")["APP_SENHA"]
cli = httpx.Client(timeout=120, headers={"X-Senha": senha})

local = sqlite3.connect(backend / "dados" / "guarda_roupa.db")
tabelas = [r[0] for r in local.execute(
    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
    "AND name NOT IN ('arquivos','fila_trava') ORDER BY rowid")]
for tabela in tabelas:
    cur = local.execute(f"SELECT * FROM {tabela}")
    colunas = [d[0] for d in cur.description]
    linhas = [list(l) for l in cur.fetchall()]
    parte, tamanho = [], 0
    def mandar(parte):
        r = cli.post(f"{base}/importar/linhas", json={"tabela": tabela, "colunas": colunas, "linhas": parte})
        r.raise_for_status()
    for l in linhas:
        parte.append(l)
        tamanho += len(json.dumps(l, ensure_ascii=False))
        if tamanho > 1_500_000 or len(parte) >= 200:
            mandar(parte)
            parte, tamanho = [], 0
    if parte:
        mandar(parte)
    print(f"{tabela}: {len(linhas)} linhas", flush=True)

fotos_dir = backend / "dados" / "fotos"
fotos = sorted(p for p in fotos_dir.rglob("*") if p.is_file())
inicio = int(sys.argv[2]) if len(sys.argv) > 2 else 0  # para retomar de onde parou


def enviar_foto(p):
    rel = p.relative_to(fotos_dir).as_posix()
    for tentativa in range(3):
        try:
            r = cli.post(f"{base}/importar/arquivo", data={"caminho": rel, "criado_em": str(p.stat().st_mtime)},
                         files={"arquivo": (p.name, p.read_bytes())})
            r.raise_for_status()
            return
        except httpx.HTTPError:
            if tentativa == 2:
                raise


from concurrent.futures import ThreadPoolExecutor  # noqa: E402

with ThreadPoolExecutor(max_workers=6) as pool:  # várias ao mesmo tempo: cada envio espera mais a rede que o disco
    for n, _ in enumerate(pool.map(enviar_foto, fotos[inicio:]), inicio + 1):
        if n % 25 == 0 or n == len(fotos):
            print(f"fotos: {n}/{len(fotos)}", flush=True)
print("pronto")
