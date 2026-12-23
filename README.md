# Meu Closet

Eu sempre quis um app que guardasse todas as minhas roupas e montasse looks do meu gosto. Os que já existem não me serviram: cadastrar peça por peça dá muito trabalho, quase todos cobram pelas funções principais e os looks não têm a minha cara. Então fiz o meu.

Ele roda no meu iPhone, salvo na Tela de Início, e usa o Gemini para reconhecer as peças, sugerir looks e desenhar o resultado num manequim. É um projeto pessoal, feito para uma pessoa só, mas o código está aqui para quem quiser olhar ou adaptar.

## Como funciona

Eu tiro fotos das roupas e mando várias de uma vez. A IA preenche a ficha de cada uma (tipo, cor, tecido, comprimento, em que ocasião usar) e avisa quando ficou em dúvida. Eu só confiro e corrijo. Ela também refaz a foto como se fosse de loja, com a peça num manequim invisível e fundo rosa. A foto original continua guardada.

Com o armário cadastrado, dá para pedir um look escrevendo o que eu quero, tipo "barzinho hoje à noite, mas está frio", ou escolher as peças na mão. Na tela inicial aparece o look do dia, que leva em conta a previsão do tempo e o que eu usei nos últimos dias. Quando não gosto de alguma coisa, explico o motivo e isso vira uma regra para os próximos.

Se eu gostar da sugestão, peço para ver no manequim. Essa imagem é a parte mais cara, por isso só é gerada quando eu peço.

Tem ainda uma aba que olha o armário inteiro e diz o que valeria a pena comprar para render mais combinações.

## Quanto custa

A hospedagem sai de graça, nos planos gratuitos da Vercel e do Turso. O que custa é o Gemini, principalmente as imagens. Para não levar susto, o app estima o gasto do mês e pausa sozinho: as fotos das peças param em US$ 6 e as imagens de look em US$ 8,50. As fichas e as sugestões em texto continuam funcionando. Os limites são configuráveis, e o valor exato é sempre o do painel do Google.

## O que tem no código

O app fica em `app/` e foi feito com React Native, Expo e TypeScript. A API fica em `backend/`, em Python com FastAPI, e é ela que fala com o Gemini. Em `deploy/` estão os scripts de publicação.

No computador, os dados ficam num SQLite e as fotos numa pasta. Na nuvem, vai tudo para o Turso, inclusive as fotos, porque a Vercel não guarda arquivos entre um pedido e outro. Pelo mesmo motivo não existe um processo rodando o tempo todo: a fila da IA anda enquanto o app está aberto e continua de onde parou na próxima vez.

## Rodando no seu computador

Você não precisa de chave do Gemini para testar. Sem ela, o backend usa uma IA de mentira, com respostas prontas e sem custo.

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

Pode rodar mais de uma vez sem medo de duplicar. Os arquivos `enviar.sh` e `instalar.sh` sobraram de quando eu tentei usar um servidor próprio, e hoje não uso mais.

## Quem fez

Rafaela Bessa, com o Claude, da Anthropic, como par de programação no planejamento, na pesquisa, no código e nos testes.
