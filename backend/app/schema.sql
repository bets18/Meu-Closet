-- Modelo de dados aprovado em 09/12/2026 (Claude Doc "Modelo de dados do app de roupas").
-- Listas (cores, estilos, ocasiões...) ficam como JSON em texto dentro da linha.

CREATE TABLE IF NOT EXISTS pecas (
  id INTEGER PRIMARY KEY,
  -- processando: na fila da IA | em_revisao: espera você conferir | ativa | arquivada | erro
  status TEXT NOT NULL DEFAULT 'processando',
  lote TEXT,                      -- id do cadastro em lote de onde veio
  papel TEXT,                     -- parte_de_cima, parte_de_baixo, peca_unica...
  tipo TEXT,
  descricao_curta TEXT,
  descricao_livre TEXT,           -- o que você escreveu (vale mais que a foto)
  cor_principal TEXT,
  cores_secundarias TEXT DEFAULT '[]',
  estampa TEXT,
  tecido TEXT,
  caimento TEXT,
  comprimento TEXT,
  regras_visuais TEXT DEFAULT '[]',
  sensacao_termica TEXT,
  climas TEXT DEFAULT '[]',
  pode_na_chuva INTEGER,
  formalidade INTEGER,
  estilos TEXT DEFAULT '[]',
  ocasioes TEXT DEFAULT '[]',
  detalhes TEXT DEFAULT '[]',
  nunca_sugerir INTEGER NOT NULL DEFAULT 0,
  confianca TEXT,
  duvidas TEXT DEFAULT '[]',
  erro TEXT,                      -- mensagem quando a IA falhou
  tentativas INTEGER NOT NULL DEFAULT 0,
  criada_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS fotos_peca (
  id INTEGER PRIMARY KEY,
  peca_id INTEGER NOT NULL REFERENCES pecas(id) ON DELETE CASCADE,
  lado TEXT NOT NULL DEFAULT 'frente',   -- frente, costas, detalhe
  arquivo_original TEXT NOT NULL,
  arquivo_sem_fundo TEXT,
  principal INTEGER NOT NULL DEFAULT 0
);

-- Foto de exposição feita por IA (ghost mannequin, fundo #F2F2F2, 3:4). Uma por peça.
CREATE TABLE IF NOT EXISTS fotos_ia (
  peca_id INTEGER PRIMARY KEY REFERENCES pecas(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'pendente',  -- pendente, pronta, erro
  arquivo TEXT,
  prompt TEXT,
  custo REAL,
  erro TEXT,
  criada_em TEXT NOT NULL DEFAULT (datetime('now'))
);
-- (colunas forcar e lote entram pelas MIGRACOES do db.py)

CREATE TABLE IF NOT EXISTS manequim (
  id INTEGER PRIMARY KEY,
  arquivo TEXT NOT NULL,
  prompt TEXT,
  ativo INTEGER NOT NULL DEFAULT 1,
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ocasioes (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  descricao TEXT,
  formalidade INTEGER
);

CREATE TABLE IF NOT EXISTS ocasiao_pecas_fixas (
  ocasiao_id INTEGER NOT NULL REFERENCES ocasioes(id) ON DELETE CASCADE,
  peca_id INTEGER NOT NULL REFERENCES pecas(id) ON DELETE CASCADE,
  PRIMARY KEY (ocasiao_id, peca_id)
);

CREATE TABLE IF NOT EXISTS looks (
  id INTEGER PRIMARY KEY,
  origem TEXT,                -- pedido, peca, ocasiao, pronto
  pedido_texto TEXT,
  ocasiao_id INTEGER REFERENCES ocasioes(id),
  clima TEXT,
  ia_estilista TEXT,          -- claude ou gemini (teste longo)
  dica TEXT,
  status TEXT NOT NULL DEFAULT 'sugerido',  -- sugerido, guardado, descartado
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS look_pecas (
  look_id INTEGER NOT NULL REFERENCES looks(id) ON DELETE CASCADE,
  peca_id INTEGER NOT NULL REFERENCES pecas(id),
  estilizacao TEXT,
  camada INTEGER,
  PRIMARY KEY (look_id, peca_id)
);

CREATE TABLE IF NOT EXISTS imagens_look (
  id INTEGER PRIMARY KEY,
  look_id INTEGER NOT NULL REFERENCES looks(id) ON DELETE CASCADE,
  manequim_id INTEGER REFERENCES manequim(id),
  arquivo TEXT NOT NULL,
  prompt TEXT,
  ajuste_texto TEXT,
  anterior_id INTEGER REFERENCES imagens_look(id),
  aprovada INTEGER NOT NULL DEFAULT 0,
  custo REAL,
  criada_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY,
  look_id INTEGER NOT NULL REFERENCES looks(id) ON DELETE CASCADE,
  tipo TEXT NOT NULL,          -- gostei, nao_gostei
  motivo TEXT,                 -- clima, ocasiao, combinacao, gosto
  texto TEXT,
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS preferencias (
  id INTEGER PRIMARY KEY,
  texto TEXT NOT NULL,
  forca TEXT NOT NULL,         -- nunca, evitar, prefiro
  contexto TEXT,               -- ex.: "em estágio e em alguns dias de faculdade"
  feedback_id INTEGER REFERENCES feedback(id),
  ativa INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS usos (
  id INTEGER PRIMARY KEY,
  peca_id INTEGER NOT NULL REFERENCES pecas(id) ON DELETE CASCADE,
  look_id INTEGER REFERENCES looks(id),
  data TEXT NOT NULL DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS perfil (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  texto TEXT,
  altura_cm INTEGER,
  cidade TEXT,
  limite_frio INTEGER,
  limite_calor INTEGER
);

CREATE INDEX IF NOT EXISTS idx_pecas_status ON pecas(status);
CREATE INDEX IF NOT EXISTS idx_fotos_peca ON fotos_peca(peca_id);
CREATE INDEX IF NOT EXISTS idx_usos_peca ON usos(peca_id);

-- Peças repetidas ou muito parecidas (achadas sem IA). peca_a < peca_b.
-- nivel: mesma (foto quase idêntica) | parecida (mesmo tipo, cor e estampa)
-- decisao: NULL (você ainda não olhou) | parecidas | diferentes. 'mesma' arquiva a repetida.
CREATE TABLE IF NOT EXISTS semelhancas (
  peca_a INTEGER NOT NULL REFERENCES pecas(id) ON DELETE CASCADE,
  peca_b INTEGER NOT NULL REFERENCES pecas(id) ON DELETE CASCADE,
  nivel TEXT NOT NULL,
  decisao TEXT,
  criada_em TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (peca_a, peca_b)
);

-- Shop: a última análise do que falta no armário (a IA só sugere; não compra nada)
CREATE TABLE IF NOT EXISTS analises_shop (
  id INTEGER PRIMARY KEY,
  itens TEXT NOT NULL,        -- JSON: [{peca, por_que, combina_com: [ids], prioridade}]
  criada_em TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Cada chamada paga ao Gemini (estimativa de custo). Para o contador de gastos do app.
CREATE TABLE IF NOT EXISTS gastos_ia (
  id INTEGER PRIMARY KEY,
  tipo TEXT NOT NULL,            -- texto ou imagem
  modelo TEXT NOT NULL,
  tokens_entrada INTEGER,
  tokens_saida INTEGER,
  custo REAL NOT NULL,           -- US$, estimado
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Só na nuvem (Vercel + Turso): as fotos ficam no próprio banco, porque lá não existe disco que dure.
CREATE TABLE IF NOT EXISTS arquivos (
  caminho TEXT PRIMARY KEY,       -- o mesmo caminho relativo da pasta de fotos (ex.: pecas/3/orig_ab12cd34.jpg)
  dados BLOB NOT NULL,
  criado_em REAL NOT NULL         -- segundos desde 1970 (para a limpeza de 30 dias)
);

-- Só na nuvem: quem já está fazendo cada tarefa da fila (evita gerar a mesma imagem duas vezes e pagar dobrado).
CREATE TABLE IF NOT EXISTS fila_trava (
  tarefa TEXT PRIMARY KEY,        -- ex.: look:12
  desde REAL NOT NULL
);
