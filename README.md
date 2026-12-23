# Meu Closet

App pessoal que guarda as minhas roupas e monta looks com elas. Fiz porque os que já existem dão muito trabalho para cadastrar as peças, e os looks não ficam do meu gosto.

Ele roda no iPhone, salvo na Tela de Início, e usa o Gemini para reconhecer as peças, sugerir looks e mostrar o resultado num manequim.

## Como funciona

As fotos das roupas entram várias de uma vez. A IA preenche a ficha de cada peça (tipo, cor, tecido, comprimento, ocasião), avisa quando ficou em dúvida e refaz a foto num manequim invisível, com fundo rosa. Depois é só conferir e corrigir. A foto original continua guardada.

O look pode ser pedido por escrito, tipo "barzinho hoje à noite, mas está frio", ou montado escolhendo as peças. A tela inicial mostra o look do dia, que considera a previsão do tempo e o que foi usado nos últimos dias. O que não agrada vira regra para os próximos.

A imagem no manequim só é gerada quando pedida, porque é a parte mais cara. Tem também uma aba que analisa o armário e sugere o que comprar para render mais combinações.

## Quanto custa

A hospedagem fica nos planos gratuitos da Vercel e do Turso. O que custa é o Gemini, principalmente as imagens. O app estima o gasto do mês e pausa sozinho: as fotos das peças param em US$ 6 e as imagens de look em US$ 8,50. Fichas e sugestões em texto continuam. Os limites são configuráveis, e o valor exato é o do painel do Google.

## O que tem no código

O app fica em `app/` e foi feito com React Native, Expo e TypeScript. A API fica em `backend/`, em Python com FastAPI, e é ela que fala com o Gemini. Em `deploy/` estão os scripts de publicação.

No computador, os dados ficam num SQLite e as fotos numa pasta. Na nuvem, vai tudo para o Turso, inclusive as fotos, porque a Vercel não guarda arquivos entre um pedido e outro. Pelo mesmo motivo não existe um processo rodando o tempo todo: a fila da IA anda enquanto o app está aberto e continua de onde parou na próxima vez.

## Rodando no seu computador

Dá para testar sem chave do Gemini. Nesse caso, o backend usa uma IA de mentira, com respostas prontas e sem custo.

Primeiro o backend:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # no Mac ou Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # no Mac ou Linux: cp
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Abra o `.env` e troque a senha, que o app vai pedir no primeiro acesso. Para usar pelo navegador, coloque também `CORS_ORIGENS=http://localhost:8081`. Se quiser que a estilista conheça o seu gosto, descreva em `PERFIL_PADRAO`.

Depois o app, em outro terminal:

```bash
cd app
npm install
npx expo start --web
```

Para abrir no iPhone pelo Expo Go, use `npx expo start` com o celular no mesmo Wi-Fi e informe o endereço do computador na tela de entrada.

Os testes rodam com `pytest`, dentro de `backend/`, e não gastam crédito.

## Publicando

```bash
bash deploy/vercel.sh --prod --yes
```

O script gera a versão web e publica pela Vercel CLI, que precisa estar logada. No painel da Vercel, configure `APP_SENHA`, `GEMINI_API_KEY` e `CRON_SECRET`, além de `PERFIL_PADRAO` e `MANEQUIM_DESCRICAO` se for usar. O endereço e o token do banco são criados pela integração do Turso.

Para levar os dados do computador para a nuvem, rode na pasta `backend`:

```bash
.venv\Scripts\python ..\deploy\migrar_nuvem.py https://ENDERECO-DO-SITE/api
```

Pode rodar mais de uma vez, sem duplicar nada. Os arquivos `enviar.sh` e `instalar.sh` são de uma tentativa com servidor próprio e não são mais usados.

## Quem fez

Rafaela Bessa, com o Claude, da Anthropic, como par de programação no planejamento, na pesquisa, no código e nos testes.
