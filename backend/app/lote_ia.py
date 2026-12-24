"""Fotos IA das peças pelo pedido em lote do Gemini (Batch API): metade do preço, pronto em até 24 h.

Como funciona (combinado em 22/12, para caber as ~500 peças no crédito do mês):
- a foto IA de peça nova fica 'pendente' sem lote; quando a IA termina de ler as fichas, as pendentes vão
  juntas num pedido em lote e a coluna `lote` guarda o nome dele (batches/...);
- de tempos em tempos (com o app aberto, e na chamada diária da Vercel) o servidor pergunta ao Google se o
  lote ficou pronto e salva as fotos, anotando metade do preço no contador;
- "gerar agora mesmo assim" continua na hora, a preço cheio (fila normal, forcar=1);
- imagens de look continuam na hora (a dona está esperando por elas).
Documentação: https://ai.google.dev/gemini-api/docs/batch-api
"""
import json
import logging
import time
import uuid

import httpx

from . import config, db, ia, orcamento
from .fotos import caminho_absoluto, publicar

log = logging.getLogger("lote")
BASE = "https://generativelanguage.googleapis.com/v1beta"
FATOR_LOTE = 0.5
MAX_BYTES = 15_000_000  # o Google aceita até 20 MB por pedido com as fotos dentro; fica uma folga
CONSULTA_A_CADA = 60  # segundos entre perguntas ao Google sobre lotes em andamento
FIM_COM_ERRO = {"JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED",
                "BATCH_STATE_FAILED", "BATCH_STATE_CANCELLED", "BATCH_STATE_EXPIRED"}
SUCESSO = {"JOB_STATE_SUCCEEDED", "BATCH_STATE_SUCCEEDED"}


def ligado() -> bool:
    return config.FOTOS_EM_LOTE and not config.IA_DE_MENTIRA


def _headers() -> dict:
    return {"x-goog-api-key": config.GEMINI_API_KEY}


def _vez(c, chave: str, segundos: float) -> bool:
    """Trava simples no banco: verdadeiro no máximo uma vez a cada `segundos` (vale entre pedidos da Vercel)."""
    c.execute("DELETE FROM fila_trava WHERE tarefa=? AND desde < ?", (chave, time.time() - segundos))
    return c.execute("INSERT OR IGNORE INTO fila_trava (tarefa, desde) VALUES (?,?)",
                     (chave, time.time())).rowcount == 1


# ---------------- enviar ----------------
def enviar(forcar_envio: bool = False) -> str | None:
    """Junta as fotos IA pendentes num pedido em lote. Espera a IA terminar de ler as fichas, para ir tudo junto
    (a chamada diária manda mesmo assim). Devolve o nome do lote, ou None."""
    if not ligado():
        return None
    with db.conectar() as c:
        trava = orcamento.situacao(c)
        if trava["fotos_pecas_pausadas"] or trava["imagens_look_pausadas"]:
            return None
        if not forcar_envio and c.execute("SELECT 1 FROM pecas WHERE status='processando' LIMIT 1").fetchone():
            return None
        ids = [r[0] for r in c.execute(
            "SELECT f.peca_id FROM fotos_ia f JOIN pecas p ON p.id=f.peca_id "
            "WHERE f.status='pendente' AND f.lote IS NULL AND f.forcar=0 AND p.status IN ('em_revisao','ativa') "
            "ORDER BY f.peca_id")]
        if not ids or not _vez(c, "lote:enviar", 120):
            return None
    # não deixa o lote passar da trava: cada foto custa metade do preço de uma imagem
    folga = config.LIMITE_FOTOS_PECAS - trava["gasto_mes"]
    ids = ids[:max(0, int(folga / (ia.CUSTO_FOTO_IA * FATOR_LOTE)))]
    pedidos, usados, tamanho = [], [], 0
    for peca_id in ids:
        with db.conectar() as c:
            peca = c.execute("SELECT * FROM pecas WHERE id=?", (peca_id,)).fetchone()
            foto = c.execute("SELECT arquivo_original FROM fotos_peca WHERE peca_id=? ORDER BY principal DESC, id",
                             (peca_id,)).fetchone()
        if peca is None or foto is None:
            continue
        partes, geracao = ia.pedido_foto_ia(caminho_absoluto(foto[0]), ia.prompt_foto_ia(db.linha_para_dict(peca)))
        item = {"request": {"contents": [{"parts": partes}], "generationConfig": geracao},
                "metadata": {"key": str(peca_id)}}
        t = len(json.dumps(item))
        if pedidos and tamanho + t > MAX_BYTES:
            break  # o resto vai no próximo lote
        pedidos.append(item)
        usados.append(peca_id)
        tamanho += t
    if not pedidos:
        return None
    corpo = {"batch": {"display_name": f"fotos-pecas-{uuid.uuid4().hex[:6]}",
                       "input_config": {"requests": {"requests": pedidos}}}}
    try:
        r = httpx.post(f"{BASE}/models/{config.MODELO_IMAGEM}:batchGenerateContent", headers=_headers(),
                       json=corpo, timeout=120)
    except httpx.HTTPError as e:
        log.warning("lote não foi enviado: %s", e)
        return None
    if r.status_code != 200:
        log.warning("lote recusado (%s): %s", r.status_code, r.text[:300])
        return None
    nome = r.json().get("name")
    if not nome:
        return None
    with db.conectar() as c:
        for peca_id in usados:
            c.execute("UPDATE fotos_ia SET lote=? WHERE peca_id=? AND status='pendente' AND lote IS NULL",
                      (nome, peca_id))
    log.info("lote %s enviado com %s fotos", nome, len(usados))
    return nome


# ---------------- buscar resultados ----------------
def _estado(job: dict) -> str:
    return (job.get("metadata") or {}).get("state") or job.get("state") or ""


def _respostas(job: dict) -> list:
    """Onde o Google põe as respostas muda entre exemplos da documentação: procura nos lugares conhecidos."""
    for fonte in (job.get("response"), job.get("dest"), (job.get("metadata") or {}).get("output"), job.get("output")):
        if not isinstance(fonte, dict):
            continue
        r = fonte.get("inlinedResponses")
        if isinstance(r, dict):
            r = r.get("inlinedResponses")
        if isinstance(r, list):
            return r
    return []


def consultar(forcar_consulta: bool = False) -> int:
    """Pergunta ao Google pelos lotes em andamento e salva as fotos prontas. Devolve quantas fotos salvou."""
    if not ligado():
        return 0
    with db.conectar() as c:
        lotes = [r[0] for r in c.execute(
            "SELECT DISTINCT lote FROM fotos_ia WHERE status='pendente' AND lote IS NOT NULL")]
        if not lotes or (not forcar_consulta and not _vez(c, "lote:consultar", CONSULTA_A_CADA)):
            return 0
    salvas = 0
    for nome in lotes:
        try:
            r = httpx.get(f"{BASE}/{nome}", headers=_headers(), timeout=120)
        except httpx.HTTPError as e:
            log.warning("lote %s: %s", nome, e)
            continue
        if r.status_code != 200:
            log.warning("lote %s: Google respondeu %s", nome, r.status_code)
            continue
        job = r.json()
        estado = _estado(job)
        if estado in FIM_COM_ERRO:
            _desistir(nome, f"o pedido em lote terminou sem foto ({estado}); toque em Refazer foto IA")
        elif estado in SUCESSO or job.get("done"):
            salvas += _salvar_lote(nome, job)
    return salvas


def _desistir(nome: str, msg: str) -> None:
    with db.conectar() as c:
        c.execute("UPDATE fotos_ia SET status='erro', erro=?, lote=NULL WHERE lote=? AND status='pendente'",
                  (msg, nome))


def _salvar_lote(nome: str, job: dict) -> int:
    with db.conectar() as c:
        esperadas = [r[0] for r in c.execute(
            "SELECT peca_id FROM fotos_ia WHERE lote=? AND status='pendente' ORDER BY peca_id", (nome,))]
    respostas = _respostas(job)
    salvas = 0
    for i, item in enumerate(respostas):
        chave = (item.get("metadata") or {}).get("key") or item.get("key")
        try:
            peca_id = int(chave)
        except (TypeError, ValueError):
            continue  # sem a chave não dá para saber de que peça é
        if peca_id not in esperadas:
            continue  # já foi feita na hora, refeita ou apagada
        if item.get("error") or not item.get("response"):
            _erro_peca(peca_id, f"o Google não fez esta foto no lote: {json.dumps(item.get('error'))[:300]}")
            continue
        resposta = item["response"]
        ia._anotar_gasto(config.MODELO_IMAGEM, ia.GERACAO_FOTO_IA, resposta, fator=FATOR_LOTE)
        with db.conectar() as c:
            peca = c.execute("SELECT * FROM pecas WHERE id=?", (peca_id,)).fetchone()
        if peca is None:
            continue
        rel = f"pecas/{peca_id}/ia_{uuid.uuid4().hex[:8]}.jpg"
        try:
            ia.salvar_foto_ia(resposta, db.linha_para_dict(peca), caminho_absoluto(rel))
            publicar(rel)
        except Exception as e:  # noqa: BLE001 - uma foto ruim não derruba as outras
            _erro_peca(peca_id, str(e))
            continue
        with db.conectar() as c:
            c.execute("UPDATE fotos_ia SET status='pronta', arquivo=?, prompt=NULL, custo=?, erro=NULL, lote=NULL "
                      "WHERE peca_id=? AND lote=? AND status='pendente'",
                      (rel, ia.CUSTO_FOTO_IA * FATOR_LOTE, peca_id, nome))
        salvas += 1
    # o lote acabou: o que não voltou vai para o próximo lote
    with db.conectar() as c:
        c.execute("UPDATE fotos_ia SET lote=NULL WHERE lote=? AND status='pendente'", (nome,))
    log.info("lote %s: %s fotos salvas", nome, salvas)
    return salvas


def _erro_peca(peca_id: int, msg: str) -> None:
    with db.conectar() as c:
        c.execute("UPDATE fotos_ia SET status='erro', erro=?, lote=NULL WHERE peca_id=?", (msg[:500], peca_id))


def andar() -> None:
    """Uma volta: busca o que ficou pronto e manda o que está esperando. Nunca derruba quem chamou."""
    try:
        consultar()
        enviar()
    except Exception:  # noqa: BLE001
        log.exception("lote de fotos IA")
