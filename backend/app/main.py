"""API do app de guarda-roupa. Rodar: uvicorn app.main:app --host 0.0.0.0 --port 8000"""
import hmac
import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import config, db, semelhancas
from .fila import Fila
from .fotos import caminho_absoluto, girar_foto, salvar_foto
from .ia import VOCAB

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
MAX_FOTOS_LOTE = 60
fila: Fila  # criada ao ligar o servidor


@asynccontextmanager
async def ciclo(_app):
    global fila
    db.iniciar()
    with db.conectar() as c:  # peças cadastradas antes desta função existir também são comparadas
        semelhancas.detectar_todas(c)
    fila = Fila()
    fila.iniciar()
    yield
    fila.parar()


app = FastAPI(title="Guarda-roupa", lifespan=ciclo)
if config.CORS_ORIGENS:  # só para testar o app no navegador (o iPhone não precisa)
    app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGENS, allow_methods=["*"], allow_headers=["*"])


def checar_senha(x_senha: str = Header(default="")):
    if not config.APP_SENHA or not hmac.compare_digest(x_senha.encode(), config.APP_SENHA.encode()):
        raise HTTPException(401, "senha errada")


auth = [Depends(checar_senha)]


# ---------------- básicos ----------------
@app.get("/saude")
def saude():
    return {"ok": True, "ia": "mentira" if config.IA_DE_MENTIRA else "gemini"}


@app.get("/vocabulario", dependencies=auth)
def vocabulario():
    return VOCAB


@app.get("/fotos/{caminho:path}", dependencies=auth)
def foto(caminho: str):
    arq = caminho_absoluto(caminho).resolve()
    if config.PASTA_FOTOS not in arq.parents or not arq.is_file():
        raise HTTPException(404)
    return FileResponse(arq, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


# ---------------- peças ----------------
SELECT_PECA = """
SELECT p.*,
  (SELECT arquivo_original FROM fotos_peca f WHERE f.peca_id=p.id ORDER BY principal DESC, id LIMIT 1) AS foto_original,
  fi.status AS foto_ia_status, fi.arquivo AS foto_ia,
  (SELECT COUNT(*) FROM usos u WHERE u.peca_id=p.id) AS usos,
  (SELECT MAX(data) FROM usos u WHERE u.peca_id=p.id) AS ultimo_uso,
  (SELECT COUNT(*) FROM semelhancas s JOIN pecas o ON o.id = CASE WHEN s.peca_a=p.id THEN s.peca_b ELSE s.peca_a END
     WHERE (s.peca_a=p.id OR s.peca_b=p.id) AND s.decisao IS NULL AND o.status IN ('em_revisao','ativa'))
     AS semelhantes_a_conferir
FROM pecas p LEFT JOIN fotos_ia fi ON fi.peca_id=p.id
"""


def buscar_peca(c, peca_id: int) -> dict:
    row = c.execute(SELECT_PECA + " WHERE p.id=?", (peca_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "peça não encontrada")
    d = db.linha_para_dict(row)
    d["fotos"] = [dict(r) for r in c.execute(
        "SELECT id, lado, arquivo_original, principal FROM fotos_peca WHERE peca_id=? ORDER BY principal DESC, id",
        (peca_id,))]
    d["semelhantes"] = semelhancas.da_peca(c, peca_id)
    return d


@app.post("/pecas/lote", dependencies=auth, status_code=201)
async def cadastrar_lote(
    fotos: list[UploadFile] = File(...),
    grupos: str | None = Form(None, description='JSON: [[0,1],[2],[3]] junta fotos da mesma peça'),
    observacoes: str | None = Form(None, description='JSON: uma observação por grupo (ou null)'),
    lote: str | None = Form(None, description='para mandar um lote grande em partes: o id devolvido na 1ª parte'),
):
    """Recebe várias fotos de uma vez. Cada grupo vira uma peça; sem `grupos`, cada foto é uma peça."""
    if not fotos or len(fotos) > MAX_FOTOS_LOTE:
        raise HTTPException(400, f"mande de 1 a {MAX_FOTOS_LOTE} fotos por lote")
    try:
        grp = json.loads(grupos) if grupos else [[i] for i in range(len(fotos))]
        obs = json.loads(observacoes) if observacoes else [None] * len(grp)
    except json.JSONDecodeError:
        raise HTTPException(400, "grupos/observacoes não são JSON válido")
    usados = [i for g in grp for i in g]
    if sorted(usados) != list(range(len(fotos))) or len(obs) != len(grp) or any(not g for g in grp):
        raise HTTPException(400, "cada foto deve estar em exatamente um grupo")

    conteudos = [await f.read() for f in fotos]
    if lote and not lote.isalnum():
        raise HTTPException(400, "lote inválido")
    lote = lote or uuid.uuid4().hex[:10]
    ids = []
    with db.conectar() as c:
        for g, o in zip(grp, obs):
            # a peça só entra na fila depois de as fotos estarem salvas
            peca_id = c.execute("INSERT INTO pecas (status, lote, descricao_livre) VALUES ('salvando', ?, ?)",
                                (lote, (o or "").strip() or None)).lastrowid
            for pos, i in enumerate(g):
                try:
                    rel = salvar_foto(conteudos[i], peca_id)
                except Exception:
                    raise HTTPException(400, f"a foto '{fotos[i].filename}' não abriu (formato não suportado?)")
                c.execute("INSERT INTO fotos_peca (peca_id, lado, arquivo_original, principal) VALUES (?,?,?,?)",
                          (peca_id, "frente" if pos == 0 else "costas", rel, int(pos == 0)))
            ids.append(peca_id)
        c.execute(f"UPDATE pecas SET status='processando' WHERE id IN ({','.join('?' * len(ids))})", ids)
    fila.avisar()
    return {"lote": lote, "pecas": ids}


def _resumo(lote: str, linhas: list[dict]) -> dict:
    contagem = {}
    for p in linhas:
        contagem[p["status"]] = contagem.get(p["status"], 0) + 1
    fichas_prontas = sum(1 for p in linhas if p["status"] not in ("processando", "salvando"))
    return {"lote": lote, "total": len(linhas), "fichas_prontas": fichas_prontas,
            "fotos_ia_prontas": sum(1 for p in linhas if p["foto_ia_status"] == "pronta"),
            "por_status": contagem, "pecas": linhas}


@app.get("/lotes/pendentes", dependencies=auth)
def pendentes():
    """Tudo que ainda não foi para o armário, de qualquer lote: na fila, para conferir ou com erro."""
    with db.conectar() as c:
        linhas = [db.linha_para_dict(r) for r in c.execute(
            SELECT_PECA + " WHERE p.status IN ('salvando','processando','em_revisao','erro') ORDER BY p.id")]
    return _resumo("pendentes", linhas)


@app.get("/lotes/{lote}", dependencies=auth)
def progresso_lote(lote: str):
    with db.conectar() as c:
        linhas = [db.linha_para_dict(r) for r in c.execute(SELECT_PECA + " WHERE p.lote=? ORDER BY p.id", (lote,))]
    if not linhas:
        raise HTTPException(404, "lote não encontrado")
    return _resumo(lote, linhas)


@app.get("/pecas", dependencies=auth)
def listar(status: str = "ativa", papel: str | None = None, cor: str | None = None,
           estilo: str | None = None, ocasiao: str | None = None, busca: str | None = None,
           ordem: str = "recentes"):
    sql, args = SELECT_PECA + " WHERE p.status=?", [status]
    if papel:
        sql += " AND p.papel=?"; args.append(papel)
    if cor:
        sql += " AND (p.cor_principal=? OR EXISTS (SELECT 1 FROM json_each(p.cores_secundarias) WHERE value=?))"
        args += [cor, cor]
    if estilo:
        sql += " AND EXISTS (SELECT 1 FROM json_each(p.estilos) WHERE value=?)"; args.append(estilo)
    if ocasiao:
        sql += " AND EXISTS (SELECT 1 FROM json_each(p.ocasioes) WHERE value=?)"; args.append(ocasiao)
    if busca:
        sql += " AND (p.descricao_curta LIKE ? OR p.descricao_livre LIKE ? OR p.tipo LIKE ?)"
        args += [f"%{busca}%"] * 3
    sql += {"mais_usadas": " ORDER BY usos DESC, p.id DESC",
            "esquecidas": " ORDER BY ultimo_uso IS NOT NULL, ultimo_uso, p.id"}.get(ordem, " ORDER BY p.id DESC")
    with db.conectar() as c:
        return [db.linha_para_dict(r) for r in c.execute(sql, args)]


@app.get("/pecas/{peca_id}", dependencies=auth)
def detalhe(peca_id: int):
    with db.conectar() as c:
        return buscar_peca(c, peca_id)


class EdicaoFicha(BaseModel):
    tipo: str | None = None
    descricao_curta: str | None = None
    descricao_livre: str | None = None
    cor_principal: str | None = None
    cores_secundarias: list[str] | None = None
    estampa: str | None = None
    tecido: str | None = None
    caimento: str | None = None
    comprimento: str | None = None
    regras_visuais: list[str] | None = None
    sensacao_termica: str | None = None
    climas: list[str] | None = None
    pode_na_chuva: bool | None = None
    formalidade: int | None = None
    estilos: list[str] | None = None
    ocasioes: list[str] | None = None
    detalhes: list[str] | None = None
    nunca_sugerir: bool | None = None


VOCAB_DO_CAMPO = {"tipo": "tipo", "cor_principal": "cor", "cores_secundarias": "cor", "estampa": "estampa",
                  "tecido": "tecido", "caimento": "caimento", "comprimento": "comprimento",
                  "sensacao_termica": "sensacao_termica", "climas": "climas", "estilos": "estilos",
                  "ocasioes": "ocasioes"}


@app.patch("/pecas/{peca_id}", dependencies=auth)
def editar(peca_id: int, ed: EdicaoFicha):
    mudancas = ed.model_dump(exclude_unset=True)
    for campo, v in mudancas.items():
        if campo in VOCAB_DO_CAMPO:
            validos = VOCAB[VOCAB_DO_CAMPO[campo]]
            for x in (v if isinstance(v, list) else [v]):
                if x is not None and x not in validos:
                    raise HTTPException(400, f"'{x}' não é um valor válido para {campo}")
    if "formalidade" in mudancas and not 1 <= (mudancas["formalidade"] or 0) <= 5:
        raise HTTPException(400, "formalidade vai de 1 a 5")
    if "tipo" in mudancas:
        mudancas["papel"] = VOCAB["tipo"][mudancas["tipo"]]
    with db.conectar() as c:
        buscar_peca(c, peca_id)
        if mudancas:
            vals = [json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v for v in mudancas.values()]
            c.execute(f"UPDATE pecas SET {', '.join(k + '=?' for k in mudancas)} WHERE id=?", (*vals, peca_id))
            if {"tipo", "cor_principal", "estampa"} & mudancas.keys():
                semelhancas.detectar(c, peca_id)
        return buscar_peca(c, peca_id)


class DecisaoSemelhanca(BaseModel):
    decisao: Literal["mesma", "parecidas", "diferentes"]


@app.post("/pecas/{peca_id}/semelhantes/{outra_id}", dependencies=auth)
def decidir_semelhanca(peca_id: int, outra_id: int, d: DecisaoSemelhanca):
    """Você diz o que são as duas peças. 'mesma' arquiva ESTA peça (a repetida); dá para desarquivar depois."""
    a, b = sorted((peca_id, outra_id))
    with db.conectar() as c:
        buscar_peca(c, peca_id)
        if c.execute("SELECT 1 FROM semelhancas WHERE peca_a=? AND peca_b=?", (a, b)).fetchone() is None:
            raise HTTPException(404, "essas peças não estão marcadas como parecidas")
        c.execute("UPDATE semelhancas SET decisao=? WHERE peca_a=? AND peca_b=?",
                  ("parecidas" if d.decisao == "mesma" else d.decisao, a, b))
        if d.decisao == "mesma":
            c.execute("UPDATE pecas SET status='arquivada' WHERE id=?", (peca_id,))
        return buscar_peca(c, peca_id)


def _mudar_status(peca_id: int, de: tuple, para: str, extra: str = ""):
    with db.conectar() as c:
        p = buscar_peca(c, peca_id)
        if p["status"] not in de:
            raise HTTPException(409, f"a peça está '{p['status']}'")
        c.execute(f"UPDATE pecas SET status=?{extra} WHERE id=?", (para, peca_id))
        return buscar_peca(c, peca_id)


@app.post("/pecas/{peca_id}/confirmar", dependencies=auth)
def confirmar(peca_id: int):
    """Você conferiu a ficha: a peça vai para o armário."""
    return _mudar_status(peca_id, ("em_revisao",), "ativa")


@app.post("/pecas/confirmar-todas", dependencies=auth)
def confirmar_todas(lote: str | None = None):
    with db.conectar() as c:
        sql, args = "UPDATE pecas SET status='ativa' WHERE status='em_revisao'", []
        if lote:
            sql += " AND lote=?"; args.append(lote)
        n = c.execute(sql, args).rowcount
    return {"confirmadas": n}


@app.post("/pecas/{peca_id}/tentar-de-novo", dependencies=auth)
def tentar_de_novo(peca_id: int):
    """Refaz a ficha de uma peça que deu erro (ou que você quer que a IA leia de novo)."""
    r = _mudar_status(peca_id, ("erro", "em_revisao"), "processando", ", tentativas=0, erro=NULL")
    fila.avisar()
    return r


@app.post("/pecas/{peca_id}/foto-ia/gerar-de-novo", dependencies=auth)
def refazer_foto_ia(peca_id: int):
    with db.conectar() as c:
        buscar_peca(c, peca_id)
        c.execute("INSERT INTO fotos_ia (peca_id) VALUES (?) ON CONFLICT(peca_id) DO UPDATE "
                  "SET status='pendente', erro=NULL", (peca_id,))
    fila.avisar()
    return {"ok": True}


class Giro(BaseModel):
    qual: Literal["original", "ia"]
    sentido: Literal["direita", "esquerda"]


@app.post("/pecas/{peca_id}/girar", dependencies=auth)
def girar(peca_id: int, giro: Giro):
    """Gira 90° a foto principal original ou a foto IA (para fotos que ficaram deitadas)."""
    with db.conectar() as c:
        p = buscar_peca(c, peca_id)
        if giro.qual == "original":
            if not p["fotos"]:
                raise HTTPException(409, "a peça não tem foto")
            principal = p["fotos"][0]
            novo = girar_foto(principal["arquivo_original"], giro.sentido)
            c.execute("UPDATE fotos_peca SET arquivo_original=? WHERE id=?", (novo, principal["id"]))
        else:
            if p["foto_ia_status"] != "pronta" or not p["foto_ia"]:
                raise HTTPException(409, "a foto IA ainda não está pronta")
            novo = girar_foto(p["foto_ia"], giro.sentido)
            c.execute("UPDATE fotos_ia SET arquivo=? WHERE peca_id=?", (novo, peca_id))
        return buscar_peca(c, peca_id)


@app.post("/pecas/{peca_id}/fotos", dependencies=auth, status_code=201)
async def adicionar_foto(peca_id: int, foto: UploadFile = File(...), lado: str = Form("costas")):
    if lado not in ("frente", "costas", "detalhe"):
        raise HTTPException(400, "lado deve ser frente, costas ou detalhe")
    conteudo = await foto.read()
    with db.conectar() as c:
        buscar_peca(c, peca_id)
        rel = salvar_foto(conteudo, peca_id)
        c.execute("INSERT INTO fotos_peca (peca_id, lado, arquivo_original) VALUES (?,?,?)", (peca_id, lado, rel))
        return buscar_peca(c, peca_id)


@app.delete("/pecas/{peca_id}", dependencies=auth)
def arquivar(peca_id: int):
    """Não apaga: arquiva (some do armário e dos looks, mas dá para voltar)."""
    return _mudar_status(peca_id, ("ativa", "em_revisao", "erro"), "arquivada")


@app.post("/pecas/{peca_id}/usos", dependencies=auth, status_code=201)
def registrar_uso(peca_id: int):
    with db.conectar() as c:
        buscar_peca(c, peca_id)
        c.execute("INSERT INTO usos (peca_id) VALUES (?)", (peca_id,))
        return buscar_peca(c, peca_id)
