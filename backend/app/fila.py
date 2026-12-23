"""Fila do cadastro em lote.

O próprio banco é a fila (como decidido no modelo de dados):
- peça com status 'processando'  -> falta a ficha da IA
- fotos_ia com status 'pendente' -> falta a foto de exposição
Se o servidor reiniciar no meio, a fila continua de onde parou.
"""
import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from . import config, db, ia, lote_ia, orcamento, semelhancas
from .fotos import caminho_absoluto, publicar

log = logging.getLogger("fila")
MAX_TENTATIVAS = 3


class Fila:
    def __init__(self, paralelo: int = config.IA_PARALELO):
        self._pool = ThreadPoolExecutor(max_workers=paralelo, thread_name_prefix="ia")
        self._em_andamento: set[tuple[str, int]] = set()
        self._trava = threading.Lock()
        self._acordar = threading.Event()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    # ---------- controle ----------
    def iniciar(self):
        self._thread = threading.Thread(target=self._laco, name="fila", daemon=True)
        self._thread.start()

    def parar(self):
        self._parar.set()
        self._acordar.set()
        self._pool.shutdown(wait=True, cancel_futures=True)

    def avisar(self):
        """Chamado quando chega peça nova, para não esperar o próximo ciclo."""
        self._acordar.set()

    def ocupada(self) -> bool:
        with self._trava:
            return bool(self._em_andamento)

    # ---------- laço ----------
    def _laco(self):
        while not self._parar.is_set():
            try:
                self._distribuir()
            except Exception:  # nunca deixa a fila morrer
                log.exception("erro na fila")
            self._acordar.wait(timeout=5)
            self._acordar.clear()

    def _distribuir(self):
        lote_ia.andar()  # fotos IA das peças pelo pedido em lote (pergunta ao Google no máximo 1 vez por minuto)
        for tarefa in pendentes():
            with self._trava:
                if tarefa in self._em_andamento:
                    continue
                self._em_andamento.add(tarefa)
            self._pool.submit(self._executar, tarefa)

    def _executar(self, tarefa):
        tipo, peca_id = tarefa
        try:
            {"ficha": self._ficha, "foto_ia": self._foto_ia, "look": self._imagem_look}[tipo](peca_id)
        except Exception:
            log.exception("tarefa %s falhou", tarefa)
        finally:
            with self._trava:
                self._em_andamento.discard(tarefa)
            self._acordar.set()

    # ---------- trabalhos ----------
    def _ficha(self, peca_id: int):
        with db.conectar() as c:
            peca = c.execute("SELECT descricao_livre, tentativas FROM pecas WHERE id=?", (peca_id,)).fetchone()
            fotos = [caminho_absoluto(r[0]) for r in c.execute(
                "SELECT arquivo_original FROM fotos_peca WHERE peca_id=? ORDER BY principal DESC, id", (peca_id,))]
        if peca is None:
            return
        try:
            ficha = ia.gerar_ficha(fotos, peca["descricao_livre"])
        except Exception as e:
            self._falhou(peca_id, peca["tentativas"] + 1, str(e))
            return
        colunas = list(ficha.keys())
        valores = [json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v for v in ficha.values()]
        with db.conectar() as c:
            c.execute(
                f"UPDATE pecas SET {', '.join(k + '=?' for k in colunas)}, status='em_revisao', erro=NULL "
                "WHERE id=? AND status='processando'", (*valores, peca_id))
            c.execute("INSERT OR IGNORE INTO fotos_ia (peca_id) VALUES (?)", (peca_id,))
            semelhancas.detectar(c, peca_id)
        log.info("ficha pronta: peça %s", peca_id)

    def _imagem_look(self, look_id: int):
        """Look aprovado: veste as peças no manequim (usa a foto IA de cada peça quando existe)."""
        with db.conectar() as c:
            linhas = c.execute(
                """SELECT p.*, fi.arquivo AS foto_ia, fi.status AS foto_ia_status,
                     (SELECT arquivo_original FROM fotos_peca f WHERE f.peca_id=p.id ORDER BY principal DESC, id LIMIT 1)
                       AS foto_original
                   FROM look_pecas lp JOIN pecas p ON p.id=lp.peca_id LEFT JOIN fotos_ia fi ON fi.peca_id=p.id
                   WHERE lp.look_id=? ORDER BY lp.camada, p.id""", (look_id,)).fetchall()
        pecas = [db.linha_para_dict(r) for r in linhas]
        fotos = [caminho_absoluto(p["foto_ia"] if p["foto_ia_status"] == "pronta" and p["foto_ia"] else p["foto_original"])
                 for p in pecas if p["foto_ia"] or p["foto_original"]]
        rel = f"looks/{look_id}/look_{uuid.uuid4().hex[:8]}.jpg"
        try:
            if not fotos:
                raise ia.ErroIA("o look não tem peças com foto")
            with db.conectar() as c:
                m = c.execute("SELECT arquivo FROM manequim WHERE ativo=1 ORDER BY id DESC LIMIT 1").fetchone()
                pedido = c.execute("SELECT imagem_ajuste FROM looks WHERE id=?", (look_id,)).fetchone()[0]
                atual = c.execute("SELECT id, arquivo FROM imagens_look WHERE look_id=? AND aprovada=1 "
                                  "ORDER BY id DESC LIMIT 1", (look_id,)).fetchone()
            ajuste, anterior_id = None, atual[0] if atual else None
            if pedido:
                if not atual:
                    raise ia.ErroIA("o look ainda não tem imagem para ajustar")
                img = caminho_absoluto(atual[1])
                # a IA mantém o fundo chroma, que vira rosa depois
                chroma = caminho_absoluto(atual[1].rsplit(".", 1)[0] + "_chroma.png")
                ajuste = (chroma if chroma.exists() else img, pedido)
            prompt = ia.gerar_imagem_look(fotos, pecas, caminho_absoluto(rel), caminho_absoluto(m[0]) if m else None, ajuste)
            publicar(rel)
        except Exception as e:
            log.warning("imagem do look %s: %s", look_id, e)
            with db.conectar() as c:
                c.execute("UPDATE looks SET imagem_status='erro', imagem_erro=?, imagem_ajuste=NULL WHERE id=?",
                          (str(e)[:500], look_id))
            return
        with db.conectar() as c:
            c.execute("UPDATE imagens_look SET aprovada=0 WHERE look_id=?", (look_id,))
            c.execute("INSERT INTO imagens_look (look_id, arquivo, prompt, ajuste_texto, anterior_id, aprovada, custo) "
                      "VALUES (?,?,?,?,?,1,?)",
                      (look_id, rel, prompt, pedido, anterior_id, 0 if config.IA_DE_MENTIRA else ia.CUSTO_FOTO_IA))
            c.execute("UPDATE looks SET imagem_status='pronta', imagem_erro=NULL, imagem_ajuste=NULL WHERE id=?",
                      (look_id,))
        log.info("imagem do look pronta: %s", look_id)

    def _falhou(self, peca_id: int, tentativas: int, msg: str):
        log.warning("peça %s, tentativa %s: %s", peca_id, tentativas, msg)
        with db.conectar() as c:
            if tentativas >= MAX_TENTATIVAS:
                c.execute("UPDATE pecas SET status='erro', erro=?, tentativas=? WHERE id=?", (msg, tentativas, peca_id))
            else:
                c.execute("UPDATE pecas SET erro=?, tentativas=? WHERE id=?", (msg, tentativas, peca_id))
        if tentativas < MAX_TENTATIVAS and not self._parar.is_set() and not config.NUVEM:
            time.sleep(0 if config.IA_DE_MENTIRA else 20 * tentativas)  # espera mais a cada falha

    def _foto_ia(self, peca_id: int):
        with db.conectar() as c:
            peca = c.execute("SELECT * FROM pecas WHERE id=?", (peca_id,)).fetchone()
            foto = c.execute("SELECT arquivo_original FROM fotos_peca WHERE peca_id=? ORDER BY principal DESC, id",
                             (peca_id,)).fetchone()
        if peca is None or foto is None:
            return
        rel = f"pecas/{peca_id}/ia_{uuid.uuid4().hex[:8]}.jpg"  # nome novo a cada versão (o celular não mostra a antiga do cache)
        try:
            prompt = ia.gerar_foto_ia(caminho_absoluto(foto[0]), db.linha_para_dict(peca), caminho_absoluto(rel))
            publicar(rel)
        except Exception as e:
            with db.conectar() as c:
                c.execute("UPDATE fotos_ia SET status='erro', erro=? WHERE peca_id=?", (str(e)[:500], peca_id))
            return
        with db.conectar() as c:
            c.execute("UPDATE fotos_ia SET status='pronta', arquivo=?, prompt=?, custo=?, erro=NULL, forcar=0, lote=NULL "
                      "WHERE peca_id=?",
                      (rel, prompt, 0 if config.IA_DE_MENTIRA else ia.CUSTO_FOTO_IA, peca_id))
        log.info("foto IA pronta: peça %s", peca_id)


def pendentes() -> list[tuple[str, int]]:
    """O que falta fazer, em ordem: fichas, imagens de look, fotos IA das peças."""
    with db.conectar() as c:
        trava = orcamento.situacao(c)  # crédito do mês: fotos das peças pausam antes, imagens de look depois
        fichas = [r[0] for r in c.execute("SELECT id FROM pecas WHERE status='processando' ORDER BY id")]
        fotos = [] if trava["imagens_look_pausadas"] else [r[0] for r in c.execute(
            "SELECT f.peca_id FROM fotos_ia f JOIN pecas p ON p.id=f.peca_id "
            "WHERE f.status='pendente' AND p.status IN ('em_revisao','ativa') AND (f.forcar=1 OR ?=0) "
            "ORDER BY f.forcar DESC, f.peca_id",
            # com o pedido em lote ligado, só "gerar agora mesmo assim" passa pela fila normal
            (int(trava["fotos_pecas_pausadas"] or lote_ia.ligado()),))]
        looks = [] if trava["imagens_look_pausadas"] else [r[0] for r in c.execute(
            "SELECT id FROM looks WHERE imagem_status='pendente' AND status='guardado' ORDER BY id")]
    return [("ficha", i) for i in fichas] + [("look", i) for i in looks] + [("foto_ia", i) for i in fotos]


# ---------- nuvem: sem processo ligado o tempo todo, o app chama /fila/trabalhar ----------
TRAVA_SEGUNDOS = 330  # uma tarefa presa há mais que isso (o pedido na Vercel morre em 300 s) pode ser retomada


def _pegar(tarefa) -> bool:
    """Marca a tarefa como "estou fazendo" no banco; falso se outro pedido já pegou."""
    chave = f"{tarefa[0]}:{tarefa[1]}"
    with db.conectar() as c:
        c.execute("DELETE FROM fila_trava WHERE desde < ?", (time.time() - TRAVA_SEGUNDOS,))
        return c.execute("INSERT OR IGNORE INTO fila_trava (tarefa, desde) VALUES (?,?)",
                         (chave, time.time())).rowcount == 1


def _soltar(tarefa):
    with db.conectar() as c:
        c.execute("DELETE FROM fila_trava WHERE tarefa=?", (f"{tarefa[0]}:{tarefa[1]}",))


def trabalhar_agora(maximo: int = config.IA_PARALELO) -> dict:
    """Faz até `maximo` tarefas da fila ao mesmo tempo e espera terminarem (cabe nos 5 min da Vercel)."""
    fila = Fila.__new__(Fila)  # só os métodos de trabalho; sem thread
    fila._parar = threading.Event()
    lote_ia.andar()
    pegas = []
    for tarefa in pendentes():
        if len(pegas) >= maximo:
            break
        if _pegar(tarefa):
            pegas.append(tarefa)

    def fazer(tarefa):
        tipo, ident = tarefa
        try:
            {"ficha": fila._ficha, "foto_ia": fila._foto_ia, "look": fila._imagem_look}[tipo](ident)
        except Exception:
            log.exception("tarefa %s falhou", tarefa)
        finally:
            _soltar(tarefa)

    if pegas:
        with ThreadPoolExecutor(max_workers=maximo) as pool:
            list(pool.map(fazer, pegas))
    return {"feitas": len(pegas), "faltam": len(pendentes())}
