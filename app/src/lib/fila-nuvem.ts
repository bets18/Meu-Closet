// Na nuvem (Vercel) o servidor não fica ligado esperando: quem faz a fila andar é o app.
// Enquanto o app está aberto, ele pede /fila/trabalhar (fichas, fotos IA, imagens de look) e repete enquanto
// houver tarefa. No notebook o servidor faz isso sozinho e /saude diz "automatica": aqui nada acontece.

type Chamar = (caminho: string, init?: RequestInit) => Promise<any>;

let chamarApi: Chamar | null = null;
let ligada: boolean | null = null; // null: ainda não perguntou ao servidor
let trabalhando = false;
let timer: ReturnType<typeof setInterval> | null = null;

export function configurarFila(chamar: Chamar) {
  chamarApi = chamar;
}

/** Pede para a fila andar agora (depois de cadastrar, ajustar um look...). Sem efeito fora da nuvem. */
export async function cutucarFila() {
  if (!chamarApi || trabalhando) return;
  if (ligada === null) {
    try {
      ligada = (await chamarApi('/saude')).fila === 'sob_demanda';
    } catch {
      return;
    }
  }
  if (!ligada) return;
  if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
  trabalhando = true;
  try {
    for (let i = 0; i < 20; i++) {
      const r = await chamarApi('/fila/trabalhar', { method: 'POST' });
      if (!r.faltam || !r.feitas) break; // acabou, ou o que falta já está com outro pedido
    }
  } catch {
    // sem internet ou o pedido caiu: tenta de novo no próximo ciclo
  } finally {
    trabalhando = false;
  }
  if (!timer) timer = setInterval(cutucarFila, 8000);
}
