// Conversa com o backend (FastAPI). O endereço e a senha ficam guardados no iPhone (SecureStore).
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

import { configurarFila, cutucarFila } from './fila-nuvem';

// No iPhone usa o cofre do sistema; no navegador (só para testes) usa o localStorage.
const guardar = {
  ler: (k: string) => (Platform.OS === 'web' ? Promise.resolve(localStorage.getItem(k)) : SecureStore.getItemAsync(k)),
  gravar: (k: string, v: string) =>
    Platform.OS === 'web' ? Promise.resolve(localStorage.setItem(k, v)) : SecureStore.setItemAsync(k, v),
  apagar: (k: string) =>
    Platform.OS === 'web' ? Promise.resolve(localStorage.removeItem(k)) : SecureStore.deleteItemAsync(k),
};

export type Status = 'salvando' | 'processando' | 'em_revisao' | 'ativa' | 'arquivada' | 'erro';

export type Peca = {
  id: number;
  status: Status;
  lote: string | null;
  papel: string | null;
  tipo: string | null;
  descricao_curta: string | null;
  descricao_livre: string | null;
  cor_principal: string | null;
  cores_secundarias: string[];
  estampa: string | null;
  tecido: string | null;
  caimento: string | null;
  comprimento: string | null;
  regras_visuais: string[];
  sensacao_termica: string | null;
  climas: string[];
  pode_na_chuva: boolean | null;
  formalidade: number | null;
  estilos: string[];
  ocasioes: string[];
  detalhes: string[];
  confianca: string | null;
  duvidas: string[];
  erro: string | null;
  foto_original: string | null;
  foto_ia: string | null;
  foto_ia_status: 'pendente' | 'pronta' | 'erro' | null;
  /** a foto IA foi no pedido em lote do Gemini (metade do preço, chega em até 24 h) */
  foto_ia_no_lote?: number;
  usos: number;
  ultimo_uso: string | null;
  usado_hoje: number;
  fotos?: { id: number; lado: string; arquivo_original: string; principal: number }[];
  /** quantas peças parecidas ainda esperam você dizer o que são */
  semelhantes_a_conferir: number;
  /** só vem ao abrir uma peça */
  semelhantes?: Semelhante[];
};

/** Outra peça que parece com esta. 'mesma' = foto quase idêntica (provável repetida). */
export type Semelhante = Pick<Peca, 'id' | 'tipo' | 'status' | 'descricao_curta' | 'foto_ia' | 'foto_ia_status' | 'foto_original'> & {
  nivel: 'mesma' | 'parecida';
  decisao: 'parecidas' | null;
};

export type Look = {
  id: number;
  nome: string | null;
  dica: string | null;
  pedido_texto: string | null;
  ocasiao: string | null;
  clima: string | null;
  status: 'sugerido' | 'guardado' | 'descartado';
  /** null: imagem ainda não pedida (só ao aprovar) */
  imagem_status: 'pendente' | 'pronta' | 'erro' | null;
  imagem_erro: string | null;
  imagem: string | null;
  usos: number;
  ultimo_uso: string | null;
  usado_hoje: boolean;
  /** todas as imagens já feitas do look (a `atual` é a que aparece) */
  versoes: { id: number; arquivo: string; ajuste_texto: string | null; atual: number; criada_em: string }[];
  /** na ordem de vestir: acessório, casaco, cima, baixo, pés, bolsa */
  pecas: Peca[];
};

export type Clima = {
  clima: 'calor' | 'ameno' | 'frio';
  maxima: number;
  minima: number;
  chuva: number;
  descricao: string;
  texto: string;
  vai_chover: boolean;
};

export type AnaliseShop = {
  criada_em: string;
  itens: { peca: string; por_que: string; prioridade: 'alta' | 'media' | 'baixa'; combina_com: number[]; pecas: Peca[] }[];
};

export type Preferencia = { id: number; texto: string; forca: 'nunca' | 'evitar' | 'prefiro'; contexto: string | null };

export type Lote = {
  lote: string;
  total: number;
  fichas_prontas: number;
  fotos_ia_prontas: number;
  por_status: Partial<Record<Status, number>>;
  pecas: Peca[];
};

export type Vocabulario = {
  papel: Record<string, string>;
  tipo: Record<string, string>;
  cor: string[];
  estampa: string[];
  tecido: string[];
  sensacao_termica: string[];
  caimento: string[];
  comprimento: string[];
  estilos: string[];
  ocasioes: string[];
  climas: string[];
};

const CHAVE_URL = 'api_url';
const CHAVE_SENHA = 'api_senha';
let cache: { url: string; senha: string } | null = null;

/** Versão web publicada (Vercel): o servidor fica no mesmo endereço, em /api. */
function servidorDoSite() {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return '';
  const { hostname, origin } = window.location;
  return hostname === 'localhost' || hostname === '127.0.0.1' ? '' : `${origin}/api`;
}

export async function credenciais() {
  if (cache) return cache;
  const url = (await guardar.ler(CHAVE_URL)) ?? process.env.EXPO_PUBLIC_API_URL ?? servidorDoSite();
  const senha = (await guardar.ler(CHAVE_SENHA)) ?? '';
  if (url && senha) {
    cache = { url, senha };
    await abrirSessaoFotos(url, senha);
  }
  return { url, senha };
}

/** Site publicado: as fotos vêm do mesmo endereço e entram com um cookie (o navegador guarda em cache). */
function fotosPorCookie() {
  return !!servidorDoSite() && !!cache && cache.url === servidorDoSite();
}

let sessaoAberta = false;
async function abrirSessaoFotos(url: string, senha: string) {
  if (sessaoAberta || url !== servidorDoSite() || !url) return;
  try {
    const r = await fetch(`${url}/sessao`, { method: 'POST', headers: { 'X-Senha': senha } });
    sessaoAberta = r.ok;
  } catch {}
}

export async function salvarCredenciais(url: string, senha: string) {
  const limpa = url.trim().replace(/\/+$/, '');
  let r: Response;
  try {
    r = await fetch(`${limpa}/vocabulario`, { headers: { 'X-Senha': senha } });
  } catch {
    throw new Error('Não achei o app nesse endereço. Confira o endereço e a internet.');
  }
  if (r.status === 401) throw new Error('Senha errada');
  if (!r.ok) throw new Error(mensagemAmigavel(r.status));
  await guardar.gravar(CHAVE_URL, limpa);
  await guardar.gravar(CHAVE_SENHA, senha);
  cache = { url: limpa, senha };
  sessaoAberta = false;
  await abrirSessaoFotos(limpa, senha);
}

export async function sair() {
  await guardar.apagar(CHAVE_SENHA);
  cache = null;
}

export const SEM_CONEXAO = 'Sem conexão com o servidor. Confira a internet e tente de novo.';

/**
 * Erro do servidor em linguagem simples, dizendo o que fazer (heurística 9 de Nielsen).
 * O detalhe técnico da IA ("...: 503 UNAVAILABLE") fica de fora; o resto das mensagens do servidor já é em português.
 */
export function mensagemAmigavel(status: number, detalhe?: unknown): string {
  let texto = typeof detalhe === 'string' ? detalhe : '';
  if (status === 401) return 'Senha errada. Confira em "Endereço e senha do app", no fim do Início.';
  if (status === 402) return texto ? maiuscula(texto) + '.' : 'O crédito de imagens do mês acabou.';
  if (status === 502 || status === 503 || status === 504) {
    if (texto.includes(':')) texto = texto.slice(0, texto.indexOf(':'));
    return `${maiuscula(texto || 'o servidor não respondeu')}. Pode ser que a IA esteja ocupada: tente de novo em instantes.`;
  }
  if (status >= 500) return 'O servidor teve um problema. Tente de novo em instantes.';
  const status409 = texto.match(/^a peça está '(\w+)'$/);
  if (status409) return `Não dá para fazer isso com a peça agora (ela está: ${status409[1].replace('_', ' ')}). Volte e abra de novo.`;
  return texto ? maiuscula(texto) : `Algo deu errado (erro ${status}). Tente de novo.`;
}

const maiuscula = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

async function chamar<T>(caminho: string, init: RequestInit = {}): Promise<T> {
  const { url, senha } = await credenciais();
  const headers: Record<string, string> = { 'X-Senha': senha, ...(init.headers as Record<string, string>) };
  if (init.body && !(init.body instanceof FormData)) headers['Content-Type'] = 'application/json';
  let r: Response;
  try {
    r = await fetch(`${url}${caminho}`, { ...init, headers });
  } catch {
    throw new Error(SEM_CONEXAO);
  }
  if (!r.ok) {
    let detalhe: unknown;
    try {
      detalhe = (await r.json()).detail;
    } catch {}
    throw new Error(mensagemAmigavel(r.status, detalhe));
  }
  if (init.method && init.method !== 'GET' && caminho !== '/fila/trabalhar') cutucarFila();
  if (r.status === 204) return undefined as T;
  return r.json() as Promise<T>;
}

configurarFila(chamar);

/** No navegador: diminui a foto antes de mandar (a Vercel aceita até 4,5 MB por envio). */
async function fotoParaEnvio(uri: string): Promise<Blob> {
  const original = await (await fetch(uri)).blob();
  try {
    const bmp = await createImageBitmap(original, { imageOrientation: 'from-image' });
    const escala = Math.min(1, 1600 / Math.max(bmp.width, bmp.height));
    const tela = document.createElement('canvas');
    tela.width = Math.round(bmp.width * escala);
    tela.height = Math.round(bmp.height * escala);
    tela.getContext('2d')!.drawImage(bmp, 0, 0, tela.width, tela.height);
    const menor = await new Promise<Blob | null>((ok) => tela.toBlob(ok, 'image/jpeg', 0.85));
    return menor ?? original;
  } catch {
    return original; // formato que o navegador não abre: o servidor tenta
  }
}

/**
 * Envia um FormData com arquivos { uri, name, type } do React Native.
 * O fetch do Expo (SDK 58) não aceita esse formato ("Unsupported FormDataPart implementation"),
 * mas o XMLHttpRequest do React Native aceita e lê o arquivo direto do aparelho.
 */
async function enviarFormulario<T>(caminho: string, form: FormData): Promise<T> {
  const { url, senha } = await credenciais();
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${url}${caminho}`);
    xhr.setRequestHeader('X-Senha', senha);
    xhr.onload = () => {
      let corpo: any = null;
      try {
        corpo = JSON.parse(xhr.responseText);
      } catch {}
      if (xhr.status >= 200 && xhr.status < 300) resolve(corpo as T);
      else reject(new Error(mensagemAmigavel(xhr.status, corpo?.detail)));
    };
    xhr.onerror = () => reject(new Error(SEM_CONEXAO));
    xhr.ontimeout = () => reject(new Error('O servidor demorou demais para responder'));
    xhr.send(form);
  });
}

const fontes = new Map<string, { uri: string; headers: Record<string, string> }>();

/** Fonte de imagem do backend (precisa mandar a senha no cabeçalho). */
export function fonteFoto(caminho: string | null | undefined) {
  if (!caminho || !cache) return undefined;
  const uri = `${cache.url}/fotos/${caminho}`;
  if (fotosPorCookie() && sessaoAberta) return uri; // imagem comum: o navegador guarda e não pisca
  // sempre o MESMO objeto para a mesma foto: um objeto novo a cada tela redesenhada fazia a imagem ser
  // baixada de novo sem parar (piscava e demorava)
  let fonte = fontes.get(uri);
  if (!fonte || fonte.headers['X-Senha'] !== cache.senha) {
    fonte = { uri, headers: { 'X-Senha': cache.senha } };
    fontes.set(uri, fonte);
  }
  return fonte;
}

type GastoPeriodo = { custo: number; chamadas: number; imagens: number };
export type Orcamento = {
  gasto_mes: number;
  limite_fotos_pecas: number;
  limite_imagens_look: number;
  fotos_pecas_pausadas: boolean;
  imagens_look_pausadas: boolean;
  retoma_em: string; // AAAA-MM-DD
};
export type Gastos = {
  hoje: GastoPeriodo;
  mes: GastoPeriodo;
  total: GastoPeriodo;
  desde: string | null;
  orcamento: Orcamento;
};

export const api = {
  vocabulario: () => chamar<Vocabulario>('/vocabulario'),
  listar: (filtros: Record<string, string | undefined> = {}) => {
    const q = Object.entries(filtros)
      .filter(([, v]) => v)
      .map(([k, v]) => `${k}=${encodeURIComponent(v!)}`)
      .join('&');
    return chamar<Peca[]>(`/pecas${q ? `?${q}` : ''}`);
  },
  peca: (id: number) => chamar<Peca>(`/pecas/${id}`),
  editar: (id: number, mudancas: Partial<Peca>) =>
    chamar<Peca>(`/pecas/${id}`, { method: 'PATCH', body: JSON.stringify(mudancas) }),
  confirmar: (id: number) => chamar<Peca>(`/pecas/${id}/confirmar`, { method: 'POST' }),
  confirmarTodas: (lote?: string) =>
    chamar<{ confirmadas: number }>(`/pecas/confirmar-todas${lote ? `?lote=${lote}` : ''}`, { method: 'POST' }),
  tentarDeNovo: (id: number) => chamar<Peca>(`/pecas/${id}/tentar-de-novo`, { method: 'POST' }),
  refazerFotoIA: (id: number) => chamar(`/pecas/${id}/foto-ia/gerar-de-novo`, { method: 'POST' }),
  /** fura a pausa do crédito (US$ 7) para esta peça */
  fotoIAAgora: (id: number) => chamar(`/pecas/${id}/foto-ia/agora`, { method: 'POST' }),
  /** Gira 90° a foto original (principal) ou a foto IA. 'direita' = sentido horário. */
  girar: (id: number, qual: 'original' | 'ia', sentido: 'direita' | 'esquerda') =>
    chamar<Peca>(`/pecas/${id}/girar`, { method: 'POST', body: JSON.stringify({ qual, sentido }) }),
  sugerirLooks: (pedido: { pedido?: string; ocasiao?: string; clima?: string; origem?: 'pedido' | 'do_dia'; pecas_escolhidas?: number[]; automatico?: boolean }) =>
    chamar<Look[]>('/looks/sugerir', { method: 'POST', body: JSON.stringify(pedido) }),
  looks: () => chamar<Look[]>('/looks'),
  shop: () => chamar<AnaliseShop | null>('/shop'),
  analisarShop: () => chamar<AnaliseShop>('/shop/analisar', { method: 'POST' }),
  /** look que ela montou sozinha (sem IA); a imagem no manequim é opcional, depois */
  montarLook: (pecas: number[], nome?: string) =>
    chamar<Look>('/looks', { method: 'POST', body: JSON.stringify({ pecas, nome }) }),
  look: (id: number) => chamar<Look>(`/looks/${id}`),
  trocarPecasLook: (id: number, pecas: number[]) =>
    chamar<Look>(`/looks/${id}/pecas`, { method: 'PUT', body: JSON.stringify({ pecas }) }),
  aprovarLook: (id: number) => chamar<Look>(`/looks/${id}/aprovar`, { method: 'POST' }),
  naoGostei: (id: number, texto: string) =>
    chamar<Look>(`/looks/${id}/nao-gostei`, { method: 'POST', body: JSON.stringify({ texto }) }),
  preferencias: () => chamar<Preferencia[]>('/preferencias'),
  criarPreferencia: (p: Omit<Preferencia, 'id'>) =>
    chamar<Preferencia>('/preferencias', { method: 'POST', body: JSON.stringify(p) }),
  apagarPreferencia: (id: number) => chamar<void>(`/preferencias/${id}`, { method: 'DELETE' }),
  /** peças que entram em todo look dessa ocasião (ex.: bolsa e tênis da faculdade) */
  fixas: (ocasiao: string) => chamar<Peca[]>(`/ocasioes/${ocasiao}/fixas`),
  trocarFixas: (ocasiao: string, pecas: number[]) =>
    chamar<Peca[]>(`/ocasioes/${ocasiao}/fixas`, { method: 'PUT', body: JSON.stringify({ pecas }) }),
  refazerImagemLook: (id: number) => chamar<Look>(`/looks/${id}/refazer-imagem`, { method: 'POST' }),
  /** muda só o que ela pediu na imagem atual */
  ajustarLook: (id: number, texto: string) =>
    chamar<Look>(`/looks/${id}/ajustar`, { method: 'POST', body: JSON.stringify({ texto }) }),
  usarVersaoLook: (id: number, imagem: number) =>
    chamar<Look>(`/looks/${id}/versoes/${imagem}/usar`, { method: 'POST' }),
  manequim: () => chamar<{ id: number; arquivo: string } | null>('/manequim'),
  /** foto de corpo inteiro (opcional) + descrição; a IA cria a modelo-base usada nos looks */
  criarManequim: async (descricao: string, foto?: { uri: string; nome: string; tipo: string }) => {
    const form = new FormData();
    form.append('descricao', descricao);
    if (foto) {
      if (Platform.OS === 'web') form.append('foto', await fotoParaEnvio(foto.uri), 'foto.jpg');
      else form.append('foto', { uri: foto.uri, name: foto.nome, type: foto.tipo } as unknown as Blob);
    }
    type M = { id: number; arquivo: string };
    if (Platform.OS === 'web') return chamar<M>('/manequim', { method: 'POST', body: form });
    return enviarFormulario<M>('/manequim', form);
  },
  descartarLook: (id: number) => chamar<Look>(`/looks/${id}/descartar`, { method: 'POST' }),
  /** 'mesma' arquiva a peça `id` (a repetida). */
  decidirSemelhanca: (id: number, outra: number, decisao: 'mesma' | 'parecidas' | 'diferentes') =>
    chamar<Peca>(`/pecas/${id}/semelhantes/${outra}`, { method: 'POST', body: JSON.stringify({ decisao }) }),
  arquivar: (id: number) => chamar<Peca>(`/pecas/${id}`, { method: 'DELETE' }),
  restaurar: (id: number) => chamar<Peca>(`/pecas/${id}/restaurar`, { method: 'POST' }),
  usei: (id: number) => chamar<Peca>(`/pecas/${id}/usos`, { method: 'POST' }),
  desfazerUsei: (id: number) => chamar<Peca>(`/pecas/${id}/usos/hoje`, { method: 'DELETE' }),
  useiLook: (id: number) => chamar<Look>(`/looks/${id}/usei-hoje`, { method: 'POST' }),
  desfazerUseiLook: (id: number) => chamar<Look>(`/looks/${id}/usei-hoje`, { method: 'DELETE' }),
  /** look do dia já montado hoje + o look que ela marcou como usado */
  hoje: () =>
    chamar<{ sugestoes: Look[]; usado: Look | null; periodo: 'dia' | 'noite'; montar_automatico: boolean }>('/looks/hoje'),
  gastos: () => chamar<Gastos>('/gastos'),
  /** previsão de hoje para a posição (arredondada a ~1 km) */
  clima: (lat: number, lon: number) =>
    chamar<Clima>(`/clima?lat=${lat.toFixed(2)}&lon=${lon.toFixed(2)}`),
  lote: (id: string) => chamar<Lote>(`/lotes/${id}`),

  /** Manda um pedaço do lote. Cada grupo é uma peça (1ª foto = frente, as outras = costas/detalhe). */
  enviarParte: async (grupos: { fotos: { uri: string; nome: string; tipo: string }[]; obs: string }[], lote?: string) => {
    const form = new FormData();
    const indices: number[][] = [];
    let i = 0;
    for (const g of grupos) {
      indices.push(g.fotos.map(() => i++));
      for (const f of g.fotos) {
        if (Platform.OS === 'web') {
          form.append('fotos', await fotoParaEnvio(f.uri), f.nome.replace(/\.\w+$/, '') + '.jpg'); // navegador: Blob menor
        } else {
          // formato de arquivo do React Native: { uri, name, type }
          form.append('fotos', { uri: f.uri, name: f.nome, type: f.tipo } as unknown as Blob);
        }
      }
    }
    form.append('grupos', JSON.stringify(indices));
    form.append('observacoes', JSON.stringify(grupos.map((g) => g.obs.trim() || null)));
    if (lote) form.append('lote', lote);
    if (Platform.OS === 'web') {
      return chamar<{ lote: string; pecas: number[] }>('/pecas/lote', { method: 'POST', body: form });
    }
    return enviarFormulario<{ lote: string; pecas: number[] }>('/pecas/lote', form);
  },
};
