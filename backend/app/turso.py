"""Banco na nuvem (Turso, que é SQLite) com a mesma cara do sqlite3 que o resto do código usa.

Fala com o Turso pela API HTTP dele (protocolo "Hrana", POST /v2/pipeline): sem driver nativo, só httpx,
que já é dependência. Cada `execute` é um pedido HTTP com commit automático (o app tem uma usuária só,
não precisa de transação longa).

Usado só quando TURSO_URL está configurado (na Vercel). No notebook continua o arquivo .db local.
"""
import base64
import re

import httpx

_cliente = httpx.Client(timeout=60)


class ErroTurso(Exception):
    pass


class Linha(tuple):
    """Como sqlite3.Row: linha[0], linha["coluna"] e dict(linha)."""

    def __new__(cls, valores, nomes):
        obj = super().__new__(cls, valores)
        obj._nomes = nomes
        return obj

    def keys(self):
        return list(self._nomes)

    def __getitem__(self, k):
        if isinstance(k, str):
            try:
                return tuple.__getitem__(self, self._nomes.index(k))
            except ValueError:
                raise IndexError(k) from None
        return tuple.__getitem__(self, k)


class Cursor:
    def __init__(self, linhas: list, rowcount: int, lastrowid: int | None):
        self._linhas = linhas
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._linhas.pop(0) if self._linhas else None

    def fetchall(self):
        linhas, self._linhas = self._linhas, []
        return linhas

    def __iter__(self):
        return iter(self.fetchall())


def _valor(v):
    if v is None:
        return {"type": "null"}
    if isinstance(v, bool):
        return {"type": "integer", "value": str(int(v))}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"type": "blob", "base64": base64.b64encode(bytes(v)).decode()}
    return {"type": "text", "value": str(v)}


def _de_valor(v):
    t = v["type"]
    if t == "null":
        return None
    if t == "integer":
        return int(v["value"])
    if t == "float":
        return float(v["value"])
    if t == "blob":
        s = v["base64"]
        return base64.b64decode(s + "=" * (-len(s) % 4))  # o Turso manda sem o "=" do fim
    return v["value"]


class Conexao:
    def __init__(self, url: str, token: str, ajuste_hora: str):
        self._url = re.sub(r"^libsql://", "https://", url.rstrip("/")) + "/v2/pipeline"
        self._cab = {"Authorization": f"Bearer {token}"}
        self._ajuste = ajuste_hora

    def _sql(self, sql: str) -> str:
        # o servidor do Turso está em UTC: 'localtime' vira o fuso do Brasil
        return sql.replace("'localtime'", f"'{self._ajuste}'")

    def _pipeline(self, pedidos: list[dict]) -> list[dict]:
        corpo = {"requests": [{"type": "execute", "stmt": {"sql": "PRAGMA foreign_keys=ON"}}, *pedidos,
                              {"type": "close"}]}
        r = _cliente.post(self._url, json=corpo, headers=self._cab)
        if r.status_code != 200:
            raise ErroTurso(f"Turso respondeu {r.status_code}: {r.text[:300]}")
        resultados = r.json()["results"][1:-1]
        for res in resultados:
            if res["type"] == "error":
                raise ErroTurso(res["error"].get("message", "erro no banco"))
        return resultados

    def execute(self, sql: str, parametros=()) -> Cursor:
        stmt = {"sql": self._sql(sql), "args": [_valor(p) for p in parametros]}
        res = self._pipeline([{"type": "execute", "stmt": stmt}])[0]["response"]["result"]
        nomes = [c["name"] for c in res["cols"]]
        linhas = [Linha([_de_valor(v) for v in row], nomes) for row in res["rows"]]
        ultimo = res.get("last_insert_rowid")
        return Cursor(linhas, res.get("affected_row_count", 0), int(ultimo) if ultimo is not None else None)

    def executar_varios(self, comandos: list[tuple[str, tuple]]) -> None:
        """Vários comandos num pedido só (para copiar muitas linhas de uma vez)."""
        if comandos:
            self._pipeline([{"type": "execute", "stmt": {"sql": self._sql(s), "args": [_valor(p) for p in ps]}}
                            for s, ps in comandos])

    def executescript(self, script: str) -> None:
        self._pipeline([{"type": "sequence", "sql": self._sql(script)}])

    def commit(self):
        pass

    def close(self):
        pass
