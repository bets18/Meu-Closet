# Meu Closet (guarda-roupa com IA)

App pessoal para organizar o armário e montar looks com IA. Usado no iPhone como app web na Tela de Início
(Safari, depois Compartilhar e "Adicionar à Tela de Início"). Ele fica na nuvem e funciona com o notebook desligado.

- `backend/`: API em Python (FastAPI). Guarda as peças, as fotos e os looks e chama o Gemini.
- `app/`: o app em React Native + Expo (TypeScript, Expo Router). Roda no navegador (versão publicada) e no Expo Go.
- `deploy/`: scripts para publicar na nuvem (Vercel + Turso) e copiar os dados do notebook.

## O que o app faz

**Peças**
- **Cadastro em lote:** várias fotos de uma vez. Cada foto vira uma peça. Dá para juntar frente e costas numa peça
  só e escrever uma observação, que vale mais que a foto. No navegador, as fotos são reduzidas antes do envio.
- **Ficha pela IA:** o Gemini preenche tipo, cor, comprimento e regras visuais, e mostra as dúvidas. Você confere,
  corrige e confirma uma a uma ou todas.
- **Foto IA:** a peça em manequim invisível, gerada com fundo chroma key e trocada depois pelo rosa do app (#EBCBD0).
- **Armário:** filtros por categoria e cor, ordem (recentes, mais usadas, esquecidas), contador de uso, "Usei hoje",
  alternar entre foto IA e original, girar a foto, arquivar e avisar peças parecidas.
- Fotos HEIC do iPhone e fotos deitadas viram JPEG em pé.

**Looks**
- **Look do dia (aba Início):** usa a previsão do tempo e o compromisso do dia.
  - Sai sozinho só quando o app é aberto: no máximo 1 de dia (até 16h) e 1 à noite.
  - Sem abrir o app, nada é gerado.
  - O botão "Montar outro" pede mais opções.
- **Pedir look** com texto livre, **montar look** escolhendo as peças e **regras** pessoais que a estilista respeita.
- **Imagem no manequim:** só quando você toca em "Guardar e ver no manequim".
  - Dá para pedir ajustes na imagem ("tire a bolsa").
  - As versões antigas ficam guardadas.
  - Opcional: um manequim próprio em "Meu manequim".
  - Se o fundo chroma vier escuro ou fraco, o recorte se ajusta. Se não der para recortar, tenta uma segunda vez.
- **Shop:** o que vale comprar para aumentar as combinações do armário.

**Créditos da IA (trava)**
- Orçamento de US$ 10 por mês, que renova todo mês.
- As fotos IA das peças pausam em US$ 7 e as imagens de look em US$ 9,50.
- Fichas e sugestões de look nunca pausam. Tudo retoma sozinho no mês seguinte.
- O Início mostra o gasto do mês e o aviso de pausa. Na peça há um botão para gerar a foto IA mesmo assim.
- Os valores são estimativas. O valor exato fica no AI Studio.

## Na nuvem (uso diário): Vercel + Turso, planos grátis

- **Vercel:** serve as telas (export web do Expo) e a API (função Python em `/api`).
- **Turso:** banco SQLite na nuvem. As fotos ficam no próprio banco (tabela `arquivos`), porque a Vercel não guarda
  arquivos entre um pedido e outro.
- **Fila da IA:** não roda o tempo todo. O app pede `POST /api/fila/trabalhar` enquanto está aberto. Se fechar, as
  fotos IA continuam na próxima abertura.
- **Manutenção:** a Vercel chama `/api/manutencao` uma vez por dia, para a limpeza de versões antigas.
- **Variáveis na Vercel (Production):**
  - `APP_SENHA`, `GEMINI_API_KEY`, `MODELO_FICHA`, `MODELO_IMAGEM`, `CRON_SECRET`;
  - `TURSO_DATABASE_URL` e `TURSO_AUTH_TOKEN`, criadas pela integração do Turso.
  - Nenhuma chave vai para o Git.
- **Senha:** o app pede uma vez por aparelho.
- **Fotos no navegador:** entram com um cookie só para fotos, que nunca contém a senha, e ficam guardadas no aparelho.

### Publicar uma versão nova

```bash
bash deploy/vercel.sh --prod --yes
```

O script monta o site em `/tmp/guarda-roupa-vercel`, fora do repositório, e publica com a Vercel CLI
(`npx vercel@latest`, conta já logada). Ele também acrescenta o ícone e o nome "Meu Closet" para a Tela de Início
do iPhone, e o `viewport-fit=cover` (abas acima da barrinha do iPhone).

### Copiar os dados do notebook para a nuvem

Copia banco e fotos pela própria API, com a senha do `backend/.env`. Pode rodar de novo, porque linhas que já
existem ficam como estão. Rode na pasta `backend`:

```bash
.venv\Scripts\python ..\deploy\migrar_nuvem.py https://ENDERECO-DO-SITE/api
```

## Rodar no notebook (desenvolvimento)

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows  (no Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env        # e edite: senha e, quando quiser, a chave do Gemini
uvicorn app.main:app --host 0.0.0.0 --port 8000
pytest                        # testes (usam a IA de mentira e um Turso falso)
```

- Sem `GEMINI_API_KEY`, o backend usa a **IA de mentira**: fichas, looks e imagens de teste, sem custo.
- Sem `TURSO_*`, usa SQLite e fotos em `backend/dados/`. Essa pasta não vai para o Git.

```bash
cd app
npm install
npx expo start --web          # no navegador (CORS_ORIGENS=http://localhost:8081 no .env)
npx expo start                # no iPhone com Expo Go (mesmo Wi-Fi; endereço do PC na tela de entrar)
```

Os scripts `deploy/enviar.sh` e `deploy/instalar.sh` são de uma tentativa com máquina própria (Caddy). Hoje não
são usados.

## Segurança

- A senha do app e a chave do Gemini ficam só no `backend/.env` (local) e nas variáveis da Vercel.
- O `.env` e a pasta `dados/` nunca vão para o Git.
- Toda chamada da API exige a senha (cabeçalho `X-Senha`). As fotos aceitam também o cookie da sessão web.

## Autoria

Projeto de Rafaela Bessa, desenvolvido com o Claude (Anthropic) como par de programação: planejamento,
pesquisa de ferramentas, código e testes.
