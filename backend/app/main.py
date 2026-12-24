"""API do app de guarda-roupa. Rodar: uvicorn app.main:app --host 0.0.0.0 --port 8000"""
import asyncio
import hmac
import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Cookie, Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from . import armazem, config, db, limpeza, orcamento, semelhancas
from .fila import Fila
from .fotos import caminho_absoluto, girar_foto, publicar, salvar_em, salvar_foto
from .ia import VOCAB

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
MAX_FOTOS_LOTE = 60


class _FilaNaNuvem:
    """Na nuvem não há processo ligado o tempo todo: o app chama /fila/trabalhar enquanto houver tarefa."""

    def avisar(self):
        pass


fila: Fila | _FilaNaNuvem = _FilaNaNuvem()


@asynccontextmanager
async def ciclo(_app):
    global fila
    db.iniciar()
    if config.NUVEM:  # na Vercel: sem fila em segundo plano; a limpeza vem pela chamada diária /manutencao
        fila = _FilaNaNuvem()
        yield
        return
    with db.conectar() as c:  # peças cadastradas antes desta função existir também são comparadas
        semelhancas.detectar_todas(c)
    fila = Fila()
    fila.iniciar()
    tarefa = asyncio.create_task(_limpeza_diaria())
    yield
    tarefa.cancel()
    fila.parar()


async def _limpeza_diaria():
    """Uma vez por dia apaga versões de imagem não usadas com mais de 30 dias (regra aprovada)."""
    await asyncio.sleep(60)  # não disputa com o começo do servidor
    while True:
        try:
            await asyncio.to_thread(limpeza.limpar)
        except Exception as e:  # noqa: BLE001 - a limpeza nunca derruba o servidor
            logging.getLogger("limpeza").warning("falhou: %s", e)
        await asyncio.sleep(24 * 3600)


app = FastAPI(title="Guarda-roupa", lifespan=ciclo)
if config.CORS_ORIGENS:  # só para testar o app no navegador (o iPhone não precisa)
    app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGENS, allow_methods=["*"], allow_headers=["*"])


def checar_senha(x_senha: str = Header(default="")):
    if not config.APP_SENHA or not hmac.compare_digest(x_senha.encode(), config.APP_SENHA.encode()):
        raise HTTPException(401, "senha errada")


auth = [Depends(checar_senha)]

COOKIE_FOTOS = "gr_fotos"


def _token_fotos() -> str:
    """Vai no cookie (nunca a senha em si): o navegador carrega as fotos como imagem comum e guarda em cache."""
    return hmac.new(config.APP_SENHA.encode(), b"fotos", "sha256").hexdigest()


def checar_senha_ou_cookie(x_senha: str = Header(default=""), gr_fotos: str = Cookie(default="")):
    if gr_fotos and config.APP_SENHA and hmac.compare_digest(gr_fotos.encode(), _token_fotos().encode()):
        return
    checar_senha(x_senha)


@app.post("/sessao", dependencies=auth)
def sessao(resposta: Response):
    """Versão web: guarda um cookie só para ver as fotos (sem ele o navegador baixava tudo de novo, piscando)."""
    resposta.set_cookie(COOKIE_FOTOS, _token_fotos(), max_age=365 * 86400, httponly=True, secure=True,
                        samesite="strict", path="/")
    return {"ok": True}


# ---------------- básicos ----------------
@app.get("/gastos", dependencies=auth)
def gastos():
    """Estimativa do que a IA gastou (contado desde que o contador existe). O valor certo fica no AI Studio."""
    with db.conectar() as c:
        def soma(onde: str) -> dict:
            r = c.execute(f"SELECT COALESCE(SUM(custo),0), COALESCE(SUM(tipo!='ajuste'),0), COALESCE(SUM(tipo='imagem'),0) "
                          f"FROM gastos_ia WHERE {onde}").fetchone()
            return {"custo": round(r[0], 4), "chamadas": r[1], "imagens": r[2]}
        desde = c.execute("SELECT MIN(criado_em) FROM gastos_ia").fetchone()[0]
        return {
            "hoje": soma("date(criado_em, 'localtime') = date('now', 'localtime')"),
            "mes": soma("strftime('%Y-%m', criado_em, 'localtime') = strftime('%Y-%m', 'now', 'localtime')"),
            "total": soma("1=1"),
            "desde": desde,
            "estimativa": True,
            "orcamento": orcamento.situacao(c),
        }


@app.get("/saude")
def saude():
    return {"ok": True, "ia": "mentira" if config.IA_DE_MENTIRA else "gemini",
            "fila": "sob_demanda" if config.NUVEM else "automatica"}


@app.post("/fila/trabalhar", dependencies=auth)
def fila_trabalhar():
    """Na nuvem: faz o que está na fila (fichas, fotos IA, imagens de look) e responde quando terminar."""
    if not config.NUVEM:
        return {"feitas": 0, "faltam": 0}
    from .fila import trabalhar_agora
    return trabalhar_agora()


# ---------------- cópia dos dados do notebook para a nuvem (feita uma vez, pelo deploy/migrar_nuvem.py) ----------------
class LinhasImportadas(BaseModel):
    tabela: str
    colunas: list[str]
    linhas: list[list]


def _nome_ok(nome: str) -> bool:
    return nome.replace("_", "").isalnum()


@app.post("/importar/linhas", dependencies=auth)
def importar_linhas(dados: LinhasImportadas):
    """Copia linhas de uma tabela (as que já existem pelo id ficam como estão)."""
    if not _nome_ok(dados.tabela) or not all(_nome_ok(c) for c in dados.colunas):
        raise HTTPException(400, "nome inválido")
    with db.conectar() as c:
        existe = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (dados.tabela,)).fetchone()
        if not existe or dados.tabela in ("arquivos", "fila_trava"):
            raise HTTPException(400, "tabela desconhecida")
        sql = (f"INSERT OR IGNORE INTO {dados.tabela} ({', '.join(dados.colunas)}) "
               f"VALUES ({', '.join('?' * len(dados.colunas))})")
        if config.NUVEM:
            c.executar_varios([(sql, tuple(l)) for l in dados.linhas])
        else:
            for l in dados.linhas:
                c.execute(sql, tuple(l))
    return {"copiadas": len(dados.linhas)}


@app.post("/importar/arquivo", dependencies=auth)
def importar_arquivo(caminho: str = Form(...), arquivo: UploadFile = File(...), criado_em: float = Form(0)):
    """Copia uma foto para o lugar dela (na nuvem, a tabela `arquivos`)."""
    if ".." in caminho.split("/") or caminho.startswith("/"):
        raise HTTPException(400, "caminho inválido")
    destino = config.PASTA_FOTOS / caminho
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(arquivo.file.read())
    publicar(caminho)
    return {"ok": True}


@app.get("/manutencao")
def manutencao(authorization: str = Header(default=""), x_senha: str = Header(default="")):
    """Chamada uma vez por dia pela Vercel: limpeza das versões antigas (e mantém o banco grátis acordado)."""
    pelo_cron = bool(config.CRON_SECRET) and hmac.compare_digest(authorization.encode(),
                                                                  f"Bearer {config.CRON_SECRET}".encode())
    if not pelo_cron:
        checar_senha(x_senha)
    from . import lote_ia
    lote_ia.consultar(forcar_consulta=True)  # com o app fechado, o lote de fotos IA anda pelo menos 1 vez por dia
    lote_ia.enviar(forcar_envio=True)
    return {"apagadas": limpeza.limpar()}


@app.get("/vocabulario", dependencies=auth)
def vocabulario():
    return VOCAB


@app.get("/fotos/{caminho:path}", dependencies=[Depends(checar_senha_ou_cookie)])
def foto(caminho: str):
    # cada foto nova tem nome novo, então o celular pode guardar por muito tempo
    cache = {"Cache-Control": "private, max-age=31536000, immutable"}
    if config.NUVEM:  # a foto está no banco
        if ".." in caminho.split("/"):
            raise HTTPException(404)
        dados = armazem.ler(caminho)
        if dados is None:
            raise HTTPException(404)
        tipo = "image/png" if caminho.endswith(".png") else "image/jpeg"
        return Response(dados, media_type=tipo, headers=cache)
    arq = (config.PASTA_FOTOS / caminho).resolve()
    if config.PASTA_FOTOS not in arq.parents or not arq.is_file():
        raise HTTPException(404)
    return FileResponse(arq, media_type="image/jpeg", headers=cache)


# ---------------- peças ----------------
SELECT_PECA = """
SELECT p.*,
  (SELECT arquivo_original FROM fotos_peca f WHERE f.peca_id=p.id ORDER BY principal DESC, id LIMIT 1) AS foto_original,
  fi.status AS foto_ia_status, fi.arquivo AS foto_ia, (fi.lote IS NOT NULL) AS foto_ia_no_lote,
  (SELECT COUNT(*) FROM usos u WHERE u.peca_id=p.id) AS usos,
  (SELECT MAX(data) FROM usos u WHERE u.peca_id=p.id) AS ultimo_uso,
  EXISTS(SELECT 1 FROM usos u WHERE u.peca_id=p.id AND u.data=date('now','localtime')) AS usado_hoje,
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


@app.post("/pecas/{peca_id}/foto-ia/agora", dependencies=auth)
def foto_ia_agora(peca_id: int):
    """Fura a pausa de US$ 6 para esta peça (as imagens ainda param em US$ 8,50)."""
    with db.conectar() as c:
        buscar_peca(c, peca_id)
        c.execute("INSERT INTO fotos_ia (peca_id, forcar) VALUES (?, 1) ON CONFLICT(peca_id) DO UPDATE "
                  "SET forcar=1, status=CASE WHEN status='pronta' THEN status ELSE 'pendente' END, erro=NULL, lote=NULL",
                  (peca_id,))
    fila.avisar()
    return {"ok": True}


@app.post("/pecas/{peca_id}/foto-ia/gerar-de-novo", dependencies=auth)
def refazer_foto_ia(peca_id: int):
    with db.conectar() as c:
        buscar_peca(c, peca_id)
        c.execute("INSERT INTO fotos_ia (peca_id) VALUES (?) ON CONFLICT(peca_id) DO UPDATE "
                  "SET status='pendente', erro=NULL, lote=NULL", (peca_id,))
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


@app.post("/pecas/{peca_id}/restaurar", dependencies=auth)
def restaurar(peca_id: int):
    """Traz de volta para o armário uma peça arquivada."""
    return _mudar_status(peca_id, ("arquivada",), "ativa")


HOJE = "date('now','localtime')"
HORA_NOITE = 16  # look do dia: "dia" até as 16h, "noite" depois


def _periodo_agora(c) -> str:
    hora = int(c.execute("SELECT strftime('%H','now','localtime')").fetchone()[0])
    return "dia" if hora < HORA_NOITE else "noite"


def _no_periodo(periodo: str, coluna: str = "criado_em") -> str:
    """Filtro SQL: criado hoje, no período (dia/noite) pedido."""
    hora = f"CAST(strftime('%H',{coluna},'localtime') AS INTEGER)"
    return (f"date({coluna},'localtime')={HOJE} AND "
            + (f"{hora} < {HORA_NOITE}" if periodo == "dia" else f"{hora} >= {HORA_NOITE}"))


def _usar(c, peca_id: int, look_id: int | None = None):
    """Marca a peça como usada hoje (uma vez por dia; se veio de um look, guarda qual)."""
    r = c.execute(f"SELECT id FROM usos WHERE peca_id=? AND data={HOJE}", (peca_id,)).fetchone()
    if r:
        if look_id:
            c.execute("UPDATE usos SET look_id=? WHERE id=?", (look_id, r[0]))
    else:
        c.execute(f"INSERT INTO usos (peca_id, look_id, data) VALUES (?,?,{HOJE})", (peca_id, look_id))


@app.post("/pecas/{peca_id}/usos", dependencies=auth, status_code=201)
def registrar_uso(peca_id: int):
    """Usei hoje. Tocar de novo no mesmo dia não conta duas vezes."""
    with db.conectar() as c:
        buscar_peca(c, peca_id)
        _usar(c, peca_id)
        return buscar_peca(c, peca_id)


@app.delete("/pecas/{peca_id}/usos/hoje", dependencies=auth)
def desfazer_uso(peca_id: int):
    """Desfaz o "Usei hoje" (marcou sem querer)."""
    with db.conectar() as c:
        buscar_peca(c, peca_id)
        c.execute(f"DELETE FROM usos WHERE peca_id=? AND data={HOJE}", (peca_id,))
        return buscar_peca(c, peca_id)


# ---------------- looks ----------------
from . import ia  # noqa: E402


def buscar_look(c, look_id: int) -> dict:
    r = c.execute("SELECT * FROM looks WHERE id=?", (look_id,)).fetchone()
    if r is None:
        raise HTTPException(404, "look não encontrado")
    d = dict(r)
    d["pecas"] = [db.linha_para_dict(p) for p in c.execute(
        SELECT_PECA + " JOIN look_pecas lp ON lp.peca_id=p.id WHERE lp.look_id=? ORDER BY lp.camada, p.id", (look_id,))]
    img = c.execute("SELECT arquivo FROM imagens_look WHERE look_id=? AND aprovada=1 ORDER BY id DESC LIMIT 1",
                    (look_id,)).fetchone()
    d["imagem"] = img[0] if img else None
    u = c.execute(f"SELECT COUNT(DISTINCT data), MAX(data), MAX(data={HOJE}) FROM usos WHERE look_id=?",
                  (look_id,)).fetchone()
    d["usos"], d["ultimo_uso"], d["usado_hoje"] = u[0], u[1], bool(u[2])
    d["versoes"] = [dict(v) for v in c.execute(
        "SELECT id, arquivo, ajuste_texto, aprovada AS atual, criada_em FROM imagens_look WHERE look_id=? ORDER BY id",
        (look_id,))]
    return d


def _gravar_pecas(c, look_id: int, ids: list[int]):
    """Confere que são peças do armário, sem dois do mesmo papel (fora acessórios), e grava na ordem de vestir."""
    if not ids:
        raise HTTPException(422, "o look precisa de pelo menos uma peça")
    pecas = {r["id"]: r["papel"] for r in c.execute(
        f"SELECT id, papel FROM pecas WHERE status='ativa' AND id IN ({','.join('?' * len(ids))})", ids)}
    if len(pecas) != len(set(ids)):
        raise HTTPException(422, "alguma peça não está no armário")
    papeis = [pecas[i] for i in pecas if pecas[i] != "acessorio"]
    if len(papeis) != len(set(papeis)):
        raise HTTPException(422, "duas peças do mesmo tipo de lugar (ex.: duas partes de baixo)")
    c.execute("DELETE FROM look_pecas WHERE look_id=?", (look_id,))
    for i in dict.fromkeys(ids):
        c.execute("INSERT INTO look_pecas (look_id, peca_id, camada) VALUES (?,?,?)",
                  (look_id, i, ia.ORDEM_CAMADA.get(pecas[i], 9)))


class PedidoLook(BaseModel):
    pedido: str | None = None
    ocasiao: str | None = None
    clima: str | None = None
    origem: str = "pedido"  # "do_dia": look do dia da aba Início
    automatico: bool = False  # look do dia pedido sozinho ao abrir o app: só se ainda não há um neste período
    pecas_escolhidas: list[int] = []  # "look com peças que eu escolher": entram nos 2 looks, a IA completa


def _usadas_recentes(c, dias: int = 7) -> list[str]:
    """O que ela usou nos últimos dias, para a estilista não repetir."""
    linhas = []
    for r in c.execute(
            f"""SELECT u.data, group_concat(u.peca_id) FROM usos u
                WHERE u.data >= date('now','localtime','-{dias} days') GROUP BY u.data ORDER BY u.data DESC"""):
        linhas.append(f"{r[0]}: peças {r[1]}")
    return linhas


@app.post("/looks/sugerir", dependencies=auth, status_code=201)
def sugerir_looks(p: PedidoLook):
    """A IA monta 2 looks com as peças do armário. Ainda sem imagem: só gera ao aprovar."""
    periodo = None
    if p.origem == "do_dia":
        with db.conectar() as c:
            periodo = _periodo_agora(c)
            if p.automatico:  # no máximo 1 automático por período (dia/noite); só quando ela abre o app
                ja = [r[0] for r in c.execute(
                    f"SELECT id FROM looks WHERE origem='do_dia' AND {_no_periodo(periodo)} ORDER BY id")]
                if ja:
                    return [buscar_look(c, i) for i in ja
                            if c.execute("SELECT status FROM looks WHERE id=?", (i,)).fetchone()[0]
                            in ("sugerido", "guardado")]
        p.pedido = " ".join(filter(None, [
            p.pedido, "Look para o DIA (até umas 16h)." if periodo == "dia" else
            "Look para a NOITE (a partir das 16h: jantar, encontro, sair)."]))
    with db.conectar() as c:
        armario = [db.linha_para_dict(r) for r in c.execute(
            SELECT_PECA + " WHERE p.status='ativa' AND p.nunca_sugerir=0 ORDER BY p.id")]
        perfil = c.execute("SELECT texto FROM perfil WHERE id=1").fetchone()
        prefs = [f"{r['forca']}: {r['texto']}" + (f" (quando: {r['contexto']})" if r["contexto"] else "")
                 for r in c.execute("SELECT * FROM preferencias WHERE ativa=1")]
        fixas = list(dict.fromkeys(list(p.pecas_escolhidas) + (_fixas(c, p.ocasiao) if p.ocasiao else [])))
        recentes = _usadas_recentes(c)
        ja_sugeridos = None
        if p.origem == "do_dia":  # tudo que já apareceu em looks (do dia ou pedidos) nas últimas 3 semanas
            ja_sugeridos = [[int(x) for x in r[0].split(",")] for r in c.execute(
                """SELECT group_concat(lp.peca_id) FROM looks l JOIN look_pecas lp ON lp.look_id=l.id
                   WHERE l.criado_em >= datetime('now','-21 days') GROUP BY l.id ORDER BY l.id DESC LIMIT 40""")]
    if len(armario) < 2:
        raise HTTPException(409, "confirme algumas peças no armário antes de pedir looks")
    try:
        looks = ia.sugerir_looks(armario, p.pedido, p.ocasiao, p.clima, perfil[0] if perfil else None, prefs,
                                 [i for i in fixas if any(a["id"] == i for a in armario)], recentes, ja_sugeridos)
    except ia.ErroIA as e:
        raise HTTPException(502, f"a IA não conseguiu montar os looks: {e}") from e
    with db.conectar() as c:
        ids = []
        if p.origem == "do_dia":  # o look do dia novo substitui as sugestões de hoje ainda não aprovadas
            c.execute("UPDATE looks SET status='descartado' WHERE origem='do_dia' AND status='sugerido'")
        for l in looks:
            cur = c.execute("INSERT INTO looks (origem, pedido_texto, ocasiao, clima, ia_estilista, nome, dica) "
                            "VALUES (?,?,?,?,?,?,?)",
                            ("do_dia" if p.origem == "do_dia" else "pedido", p.pedido, p.ocasiao, p.clima,
                             "mentira" if config.IA_DE_MENTIRA else "gemini", l["nome"], l["dica"]))
            _gravar_pecas(c, cur.lastrowid, l["pecas"])
            ids.append(cur.lastrowid)
        return [buscar_look(c, i) for i in ids]


@app.get("/looks", dependencies=auth)
def listar_looks(status: str = "guardado"):
    with db.conectar() as c:
        ids = [r[0] for r in c.execute("SELECT id FROM looks WHERE status=? ORDER BY id DESC", (status,))]
        return [buscar_look(c, i) for i in ids]


class LookMontado(BaseModel):
    pecas: list[int]
    nome: str | None = None


@app.post("/looks", dependencies=auth, status_code=201)
def montar_look(m: LookMontado):
    """"Só ver montado": ela escolhe as peças e guarda o look, sem IA (a imagem é opcional, depois)."""
    with db.conectar() as c:
        cur = c.execute("INSERT INTO looks (origem, status, nome) VALUES ('manual','guardado',?)",
                        ((m.nome or "").strip()[:60] or "Meu look",))
        _gravar_pecas(c, cur.lastrowid, m.pecas)
        return buscar_look(c, cur.lastrowid)


@app.get("/looks/hoje", dependencies=auth)
def looks_de_hoje():
    """Aba Início: o look do dia já montado hoje (sugestões ou o aprovado) e o look que ela marcou como usado."""
    with db.conectar() as c:
        periodo = _periodo_agora(c)
        ids = [r[0] for r in c.execute(
            f"SELECT id FROM looks WHERE origem='do_dia' AND status IN ('sugerido','guardado') "
            f"AND {_no_periodo(periodo)} ORDER BY id")]
        ja_teve = c.execute(f"SELECT 1 FROM looks WHERE origem='do_dia' AND {_no_periodo(periodo)} LIMIT 1").fetchone()
        usado = c.execute(f"SELECT look_id FROM usos WHERE data={HOJE} AND look_id IS NOT NULL LIMIT 1").fetchone()
        return {"sugestoes": [buscar_look(c, i) for i in ids],
                "usado": buscar_look(c, usado[0]) if usado else None,
                "periodo": periodo,
                # o app monta sozinho ao abrir, uma vez por período (dia/noite), nunca sem ela abrir o app
                "montar_automatico": ja_teve is None}


@app.post("/looks/{look_id}/usei-hoje", dependencies=auth)
def usei_look_hoje(look_id: int):
    """Usei este look hoje: conta um uso em cada peça (e aprova o look se ainda era sugestão)."""
    with db.conectar() as c:
        look = buscar_look(c, look_id)
        for p in look["pecas"]:
            _usar(c, p["id"], look_id)
        return buscar_look(c, look_id)


@app.delete("/looks/{look_id}/usei-hoje", dependencies=auth)
def desfazer_look_hoje(look_id: int):
    with db.conectar() as c:
        buscar_look(c, look_id)
        c.execute(f"DELETE FROM usos WHERE look_id=? AND data={HOJE}", (look_id,))
        return buscar_look(c, look_id)


@app.get("/clima", dependencies=auth)
def clima_de_hoje(lat: float, lon: float):
    """Previsão de hoje (Open-Meteo, grátis e sem chave). Recebe a posição arredondada (~1 km)."""
    try:
        return ia.clima_de_hoje(round(lat, 2), round(lon, 2))
    except Exception as e:
        raise HTTPException(502, f"não consegui ver a previsão: {e}") from e


@app.get("/looks/{look_id}", dependencies=auth)
def ver_look(look_id: int):
    with db.conectar() as c:
        return buscar_look(c, look_id)


class PecasLook(BaseModel):
    pecas: list[int]


@app.put("/looks/{look_id}/pecas", dependencies=auth)
def trocar_pecas_look(look_id: int, b: PecasLook):
    """A canetinha: troca, tira ou põe peças, antes ou depois da imagem.
    Depois da imagem, ela continua a antiga até você pedir uma nova (que vira mais uma versão)."""
    with db.conectar() as c:
        if buscar_look(c, look_id)["imagem_status"] == "pendente":
            raise HTTPException(409, "a imagem ainda está sendo feita; espere ela ficar pronta para trocar peças")
        _gravar_pecas(c, look_id, b.pecas)
        return buscar_look(c, look_id)


@app.post("/looks/{look_id}/aprovar", dependencies=auth)
def aprovar_look(look_id: int):
    """Guarda o look e manda gerar a imagem no manequim (só aqui gasta crédito de imagem)."""
    with db.conectar() as c:
        look = buscar_look(c, look_id)
        if look["imagem_status"] in ("pendente", "pronta"):
            return look
        c.execute("UPDATE looks SET status='guardado', imagem_status='pendente', imagem_erro=NULL WHERE id=?",
                  (look_id,))
        look = buscar_look(c, look_id)
    fila.avisar()
    return look


@app.post("/looks/{look_id}/descartar", dependencies=auth)
def descartar_look(look_id: int):
    with db.conectar() as c:
        buscar_look(c, look_id)
        c.execute("UPDATE looks SET status='descartado' WHERE id=?", (look_id,))
        return buscar_look(c, look_id)


class Feedback(BaseModel):
    texto: str


@app.post("/looks/{look_id}/nao-gostei", dependencies=auth)
def nao_gostei(look_id: int, f: Feedback):
    """Descarta o look e guarda o motivo como regra para as próximas sugestões."""
    texto = f.texto.strip()
    with db.conectar() as c:
        look = buscar_look(c, look_id)
        c.execute("UPDATE looks SET status='descartado' WHERE id=?", (look_id,))
        if texto:
            pecas = ", ".join(p.get("descricao_curta") or p.get("tipo") or "" for p in look["pecas"])
            cur = c.execute("INSERT INTO feedback (look_id, tipo, texto) VALUES (?, 'nao_gostei', ?)",
                            (look_id, f"{texto} [look: {pecas}]"))
            c.execute("INSERT INTO preferencias (texto, forca, contexto, feedback_id) VALUES (?, 'evitar', ?, ?)",
                      (texto, look["ocasiao"] or look["pedido_texto"], cur.lastrowid))
        return buscar_look(c, look_id)


# ---------------- suas regras ----------------
class Preferencia(BaseModel):
    texto: str
    forca: Literal["nunca", "evitar", "prefiro"] = "evitar"
    contexto: str | None = None


@app.get("/preferencias", dependencies=auth)
def listar_preferencias():
    with db.conectar() as c:
        return [dict(r) for r in c.execute("SELECT * FROM preferencias WHERE ativa=1 ORDER BY id DESC")]


@app.post("/preferencias", dependencies=auth, status_code=201)
def criar_preferencia(p: Preferencia):
    if not p.texto.strip():
        raise HTTPException(422, "escreva a regra")
    with db.conectar() as c:
        cur = c.execute("INSERT INTO preferencias (texto, forca, contexto) VALUES (?,?,?)",
                        (p.texto.strip(), p.forca, (p.contexto or "").strip() or None))
        return dict(c.execute("SELECT * FROM preferencias WHERE id=?", (cur.lastrowid,)).fetchone())


@app.delete("/preferencias/{pref_id}", dependencies=auth, status_code=204)
def apagar_preferencia(pref_id: int):
    with db.conectar() as c:
        c.execute("UPDATE preferencias SET ativa=0 WHERE id=?", (pref_id,))


# ---------------- peças de sempre por ocasião ----------------
def _ocasiao_id(c, codigo: str, criar: bool = False) -> int | None:
    if codigo not in VOCAB["ocasioes"]:
        raise HTTPException(404, "ocasião desconhecida")
    r = c.execute("SELECT id FROM ocasioes WHERE nome=?", (codigo,)).fetchone()
    if r:
        return r[0]
    return c.execute("INSERT INTO ocasioes (nome) VALUES (?)", (codigo,)).lastrowid if criar else None


def _fixas(c, codigo: str) -> list[int]:
    oid = _ocasiao_id(c, codigo)
    return [r[0] for r in c.execute("SELECT peca_id FROM ocasiao_pecas_fixas WHERE ocasiao_id=?", (oid,))] if oid else []


@app.get("/ocasioes/{codigo}/fixas", dependencies=auth)
def ver_fixas(codigo: str):
    with db.conectar() as c:
        return [buscar_peca(c, i) for i in _fixas(c, codigo)]


@app.put("/ocasioes/{codigo}/fixas", dependencies=auth)
def trocar_fixas(codigo: str, b: PecasLook):
    """'Na faculdade eu sempre uso esta bolsa e este tênis': entram em todo look dessa ocasião."""
    with db.conectar() as c:
        oid = _ocasiao_id(c, codigo, criar=True)
        c.execute("DELETE FROM ocasiao_pecas_fixas WHERE ocasiao_id=?", (oid,))
        for i in dict.fromkeys(b.pecas):
            buscar_peca(c, i)
            c.execute("INSERT INTO ocasiao_pecas_fixas (ocasiao_id, peca_id) VALUES (?,?)", (oid, i))
        return [buscar_peca(c, i) for i in _fixas(c, codigo)]


@app.post("/looks/{look_id}/refazer-imagem", dependencies=auth)
def refazer_imagem_look(look_id: int):
    """Gera a imagem de novo (ex.: depois de criar o seu manequim). Gasta crédito de imagem."""
    with db.conectar() as c:
        if buscar_look(c, look_id)["status"] != "guardado":
            raise HTTPException(409, "só looks aprovados têm imagem")
        c.execute("UPDATE looks SET imagem_status='pendente', imagem_erro=NULL, imagem_ajuste=NULL WHERE id=?",
                  (look_id,))
        look = buscar_look(c, look_id)
    fila.avisar()
    return look


class PedidoAjuste(BaseModel):
    texto: str


@app.post("/looks/{look_id}/ajustar", dependencies=auth)
def ajustar_imagem_look(look_id: int, pedido: PedidoAjuste):
    """Muda só o que ela pediu na imagem atual (o resto fica igual). Gasta crédito de imagem; a anterior fica guardada."""
    texto = pedido.texto.strip()
    if not texto:
        raise HTTPException(422, "escreva o que mudar")
    with db.conectar() as c:
        look = buscar_look(c, look_id)
        if look["status"] != "guardado" or not look["imagem"]:
            raise HTTPException(409, "o look ainda não tem imagem para ajustar")
        if look["imagem_status"] == "pendente":
            raise HTTPException(409, "a imagem ainda está sendo feita")
        c.execute("UPDATE looks SET imagem_status='pendente', imagem_erro=NULL, imagem_ajuste=? WHERE id=?",
                  (texto[:500], look_id))
        look = buscar_look(c, look_id)
    fila.avisar()
    return look


@app.post("/looks/{look_id}/versoes/{imagem_id}/usar", dependencies=auth)
def usar_versao_look(look_id: int, imagem_id: int):
    """Volta para uma versão anterior da imagem (não gasta crédito)."""
    with db.conectar() as c:
        if not c.execute("SELECT 1 FROM imagens_look WHERE id=? AND look_id=?", (imagem_id, look_id)).fetchone():
            raise HTTPException(404, "versão não encontrada")
        c.execute("UPDATE imagens_look SET aprovada=(id=?) WHERE look_id=?", (imagem_id, look_id))
        c.execute("UPDATE looks SET imagem_status='pronta', imagem_erro=NULL WHERE id=? AND imagem_status<>'pendente'",
                  (look_id,))
        return buscar_look(c, look_id)


# ---------------- seu manequim ----------------
def _manequim(c):
    r = c.execute("SELECT id, arquivo, criado_em FROM manequim WHERE ativo=1 ORDER BY id DESC LIMIT 1").fetchone()
    return dict(r) if r else None


@app.get("/manequim", dependencies=auth)
def ver_manequim():
    with db.conectar() as c:
        return _manequim(c)


@app.post("/manequim", dependencies=auth, status_code=201)
def criar_manequim(descricao: str = Form(""), foto: UploadFile | None = File(None)):
    """Cria a modelo-base parecida com você (a partir de uma foto e/ou descrição). Usada em todos os looks."""
    descricao = descricao.strip() or None
    with db.conectar() as c:
        trava = orcamento.situacao(c)
    if trava["imagens_look_pausadas"]:
        raise HTTPException(402, f"o crédito de imagens do mês acabou; volta em {trava['retoma_em']}")
    if foto is None and not descricao:
        raise HTTPException(422, "mande uma foto sua de corpo inteiro ou descreva como você é")
    ref = salvar_em(foto.file.read(), "manequim", "referencia") if foto else None
    rel = f"manequim/modelo_{uuid.uuid4().hex[:8]}.jpg"
    try:
        prompt = ia.gerar_manequim(caminho_absoluto(ref) if ref else None, descricao, caminho_absoluto(rel))
        publicar(rel)
    except ia.ErroIA as e:
        raise HTTPException(502, f"a IA não conseguiu criar o manequim: {e}") from e
    with db.conectar() as c:
        c.execute("UPDATE manequim SET ativo=0")
        c.execute("INSERT INTO manequim (arquivo, prompt) VALUES (?,?)", (rel, prompt))
        if descricao:
            c.execute("INSERT INTO perfil (id, texto) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET texto=excluded.texto",
                      (descricao,))
        return _manequim(c)


# ---------------- shop: o que falta no armário ----------------
import json as _json  # noqa: E402


def _ultima_analise(c):
    r = c.execute("SELECT itens, criada_em FROM analises_shop ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        return None
    itens = _json.loads(r[0])
    for i in itens:
        i["pecas"] = [db.linha_para_dict(p) for p in c.execute(
            SELECT_PECA + f" WHERE p.id IN ({','.join('?' * len(i['combina_com']))}) AND p.status='ativa'",
            i["combina_com"])] if i["combina_com"] else []
    return {"itens": itens, "criada_em": r[1]}


@app.get("/shop", dependencies=auth)
def ver_shop():
    with db.conectar() as c:
        return _ultima_analise(c)


@app.post("/shop/analisar", dependencies=auth)
def analisar_shop():
    """A estilista olha o armário e diz o que vale comprar (só texto: centavos de crédito, sem imagem)."""
    with db.conectar() as c:
        armario = [db.linha_para_dict(r) for r in c.execute(SELECT_PECA + " WHERE p.status='ativa' ORDER BY p.id")]
        perfil = c.execute("SELECT texto FROM perfil WHERE id=1").fetchone()
        prefs = [f"{r['forca']}: {r['texto']}" + (f" (quando: {r['contexto']})" if r["contexto"] else "")
                 for r in c.execute("SELECT * FROM preferencias WHERE ativa=1")]
    if len(armario) < 3:
        raise HTTPException(409, "cadastre algumas peças antes")
    try:
        itens = ia.analisar_shop(armario, perfil[0] if perfil else None, prefs)
    except ia.ErroIA as e:
        raise HTTPException(502, f"a IA não conseguiu analisar: {e}") from e
    with db.conectar() as c:
        c.execute("INSERT INTO analises_shop (itens) VALUES (?)", (_json.dumps(itens, ensure_ascii=False),))
        return _ultima_analise(c)
