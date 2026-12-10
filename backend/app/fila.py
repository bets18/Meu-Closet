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

from . import config, db, ia
from .fotos import caminho_absoluto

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
        with db.conectar() as c:
            fichas = [r[0] for r in c.execute("SELECT id FROM pecas WHERE status='processando' ORDER BY id")]
            fotos = [r[0] for r in c.execute(
                "SELECT f.peca_id FROM fotos_ia f JOIN pecas p ON p.id=f.peca_id "
                "WHERE f.status='pendente' AND p.status IN ('em_revisao','ativa') ORDER BY f.peca_id")]
        # Fichas primeiro: as fotos IA (mais lentas) só começam quando não há ficha esperando,
        # assim você já confere e usa as peças enquanto as fotos são geradas em segundo plano.
        tarefas = [("ficha", i) for i in fichas] if fichas else [("foto_ia", i) for i in fotos]
        for tarefa in tarefas:
            with self._trava:
                if tarefa in self._em_andamento:
                    continue
                self._em_andamento.add(tarefa)
            self._pool.submit(self._executar, tarefa)

    def _executar(self, tarefa):
        tipo, peca_id = tarefa
        try:
            (self._ficha if tipo == "ficha" else self._foto_ia)(peca_id)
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
            # ficha nova = foto IA nova (a ficha e a observação dela entram no pedido da imagem)
            c.execute("INSERT INTO fotos_ia (peca_id) VALUES (?) ON CONFLICT(peca_id) DO UPDATE "
                      "SET status='pendente', erro=NULL", (peca_id,))
        log.info("ficha pronta: peça %s", peca_id)

    def _falhou(self, peca_id: int, tentativas: int, msg: str):
        log.warning("peça %s, tentativa %s: %s", peca_id, tentativas, msg)
        with db.conectar() as c:
            if tentativas >= MAX_TENTATIVAS:
                c.execute("UPDATE pecas SET status='erro', erro=?, tentativas=? WHERE id=?", (msg, tentativas, peca_id))
            else:
                c.execute("UPDATE pecas SET erro=?, tentativas=? WHERE id=?", (msg, tentativas, peca_id))
        if tentativas < MAX_TENTATIVAS and not self._parar.is_set():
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
        except Exception as e:
            with db.conectar() as c:
                c.execute("UPDATE fotos_ia SET status='erro', erro=? WHERE peca_id=?", (str(e)[:500], peca_id))
            return
        with db.conectar() as c:
            c.execute("UPDATE fotos_ia SET status='pronta', arquivo=?, prompt=?, custo=?, erro=NULL WHERE peca_id=?",
                      (rel, prompt, 0 if config.IA_DE_MENTIRA else ia.CUSTO_FOTO_IA, peca_id))
        log.info("foto IA pronta: peça %s", peca_id)
