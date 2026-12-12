# Meu Closet: guarda-roupa com IA

App pessoal para organizar o armário e montar looks com IA. Ele roda como app web instalável
(PWA) na Tela de Início do iPhone e também pelo Expo Go durante o desenvolvimento.

A IA (Gemini) faz quatro coisas:
- lê a foto de cada peça e preenche a ficha;
- gera uma foto padronizada da peça;
- sugere looks, como uma estilista;
- desenha o look vestido num manequim.

## Funcionalidades

**Cadastro**

- **Cadastro em lote:**
  - até 60 fotos de uma vez, com frente e costas juntas numa peça só;
  - observação por peça, que vale mais que a foto;
  - fotos HEIC e deitadas são convertidas para JPEG em pé.
- **Fila da IA:**
  - para cada peça, o Gemini preenche a ficha (tipo, cor, tecido, comprimento, caimento, regras visuais);
  - depois gera a **foto IA** da peça (manequim invisível, fundo rosa padronizado, sombra suave);
  - tenta de novo quando falha;
  - continua de onde parou se o servidor reiniciar.
- **Conferir lote:** mostra as dúvidas da IA, permite corrigir a ficha e confirmar uma a uma ou todas.
- **Peças repetidas ou parecidas:** o app avisa sem gastar IA (`semelhancas.py`).

**Armário**

- Filtros por categoria e cor.
- Ordem por recentes, mais usadas ou esquecidas.
- Troca entre a foto IA e a original.
- Botão "Usei hoje".
- Arquivar.

**Looks**

- **Criar look:**
  - pedido por botões de ocasião e clima mais texto livre;
  - a IA mostra 2 looks com as fotos das peças empilhadas, sem gastar imagem;
  - a canetinha troca uma peça;
  - ao aprovar, gera a imagem no manequim.
- **Imagem do look:**
  - manequim com regras fixas tiradas da ficha de cada peça, mais uma parte livre de pose e styling;
  - fundo por chroma key, trocado depois por um rosa uniforme;
  - se o fundo vier fraco, a IA gera de novo uma única vez.
- **Ajustar look:**
  - pedidos por texto ou ditado, como "muda só o sapato";
  - guarda as versões e permite voltar para a anterior.
- **Look do dia (aba Início):**
  - usa o clima (Open-Meteo) e o compromisso do dia;
  - monta sozinho só quando o app é aberto: no máximo 1 de dia (até 16h) e 1 de noite;
  - evita repetir peças usadas nos últimos dias.
- **Shop:** sugestões do que falta no armário.
- **Regras da estilista:** o perfil de estilo e o "Não gostei" viram regras para as próximas sugestões.

**Controle de gastos**

- **Contador de gastos com IA** no fim da aba Início (estimativa por chamada, tabela `gastos_ia`).
- **Trava de créditos mensal:**
  - fotos IA das peças pausam em US$ 7 (`LIMITE_FOTOS_PECAS`);
  - imagens de look pausam em US$ 9,50 (`LIMITE_IMAGENS_LOOK`);
  - fichas e sugestões em texto nunca pausam;
  - tudo retoma sozinho no dia 1º.
- **Limpeza diária:** versões de imagem não aprovadas são apagadas depois de 30 dias.
- **Senha simples** (cabeçalho `X-Senha`). O app guarda a senha no aparelho.

## Arquitetura

| Parte | Tecnologia |
|---|---|
| App | React Native + Expo SDK 58 + Expo Router (TypeScript), exportado também para web/PWA |
| Servidor | Python, FastAPI |
| Banco | SQLite no notebook; Turso (SQLite na nuvem) em produção |
| Fotos | Pasta local no notebook; dentro do Turso em produção (`armazem.py`) |
| IA | Gemini: `gemini-3.8-flash` (fichas e estilista), `gemini-3.1-flash-image` (imagens) |
| Hospedagem | Vercel (telas + servidor como função Python) + Turso, nos planos grátis |

```
app/        telas (abas Início, Armário, Criar, Looks, Shop; cadastro, lote, peça, look, regras)
backend/    API FastAPI: main.py (rotas), ia.py (Gemini), fila.py, fotos.py (fundos), orcamento.py,
            limpeza.py, semelhancas.py, turso.py/armazem.py (modo nuvem), schema.sql
deploy/     vercel.sh (publicar), vercel/ (config da função e cron), migrar_nuvem.py (copiar dados)
```

Na nuvem, a fila da IA roda sob demanda (o app chama `/fila/trabalhar` enquanto está aberto).
A manutenção diária roda pelo cron da Vercel.

## Rodar no notebook

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows  (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env        # e preencha a senha e, se quiser, a chave do Gemini
uvicorn app.main:app --host 0.0.0.0 --port 8000
pytest                        # testes automáticos (usam a IA de mentira)
```

Sem `GEMINI_API_KEY`, o servidor usa uma **IA de mentira**, que responde fichas e imagens de teste
sem custo.

```bash
cd app
npm install
npx expo start                # iPhone: ler o QR code com o Expo Go
npx expo start --web          # navegador (com CORS_ORIGENS=http://localhost:8081 no .env)
```

## Publicar na nuvem

```bash
bash deploy/vercel.sh --prod
```

O script monta as telas web e o servidor e publica no projeto da Vercel. As variáveis ficam no
projeto da Vercel, nunca no Git:
- `APP_SENHA`
- `GEMINI_API_KEY`
- `TURSO_DATABASE_URL`
- `TURSO_AUTH_TOKEN`
- `CRON_SECRET`

Para copiar os dados do notebook para a nuvem, rode a partir da pasta `backend`:
`python ../deploy/migrar_nuvem.py https://SITE/api`.

No iPhone, para instalar: abrir o site no Safari, tocar em Compartilhar e depois em "Adicionar à
Tela de Início". O app se chama **Meu Closet**.

## Segurança

- O `.env` (senha e chave do Gemini) e a pasta `dados/` ficam só no notebook e não vão para o Git.
- Na nuvem, as chaves ficam nas variáveis de ambiente da Vercel. A do Turso é marcada como "Sensitive".

## Autoria

Projeto de Rafaela Bessa, desenvolvido com o Claude (Anthropic) como par de programação: planejamento,
pesquisa de ferramentas, código e testes.
