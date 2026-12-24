<div align="center">
  <img width="120" src="docs/icone.png" alt="ícone do Meu Closet: um armário aberto com um vestido rosa" />
  <h1>Meu Closet</h1>
</div>

Um app que guarda as minhas roupas e monta looks com elas. Fiz porque os que já existem dão muito trabalho para cadastrar as peças, e os looks não ficam do meu gosto.

Ele roda no iPhone, salvo na Tela de Início, e usa o Gemini para reconhecer as peças, sugerir looks e mostrar o resultado num manequim.

## O que ele faz

- cadastro de várias peças de uma vez: a IA preenche a ficha de cada foto (tipo, cor, tecido, comprimento, ocasião) e avisa quando ficou em dúvida
- foto refeita num manequim invisível, com fundo rosa; a original continua guardada
- look por pedido escrito, tipo "barzinho hoje à noite, mas está frio", ou escolhendo as peças
- look do dia na tela inicial, pela previsão do tempo e sem repetir o que foi usado há pouco
- regras de estilo: o que não agrada num look vira regra para os próximos
- imagem do look no manequim, só quando pedida, porque é a parte mais cara
- sugestão do que comprar para render mais combinações

Feito em React Native com Expo e TypeScript no app, e Python com FastAPI na API.

## Quanto custa

A hospedagem fica nos planos gratuitos da Vercel e do Turso. O que custa é o Gemini, principalmente as imagens. O app estima o gasto do mês e pausa sozinho: as fotos das peças param em US$ 6 e as imagens de look em US$ 8,50. Fichas e sugestões em texto continuam.

## Como rodar

Precisa de Python 3 e Node.js. Dá para testar sem chave do Gemini: nesse caso, o backend usa uma IA de mentira, com respostas prontas e sem custo.

Primeiro o backend:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # no Mac ou Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # no Mac ou Linux: cp
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Antes de ligar, abra o `.env` e troque a senha, que o app pede no primeiro acesso. Para usar pelo navegador, coloque também `CORS_ORIGENS=http://localhost:8081`. O gosto da dona do armário vai em `PERFIL_PADRAO`.

Depois o app, em outro terminal:

```bash
cd app
npm install
npx expo start --web
```

Para abrir no iPhone pelo Expo Go, use `npx expo start` com o celular no mesmo Wi-Fi e informe o endereço do computador na tela de entrada.

Os testes rodam com `pytest`, dentro de `backend/`, e não gastam crédito.

## Como publicar

```bash
bash deploy/vercel.sh --prod --yes
```

O script gera a versão web e publica pela Vercel CLI, que precisa estar logada. No painel da Vercel, configure `APP_SENHA`, `GEMINI_API_KEY` e `CRON_SECRET`, além de `PERFIL_PADRAO` e `MANEQUIM_DESCRICAO` se for usar. O endereço e o token do banco são criados pela integração do Turso.

Para levar os dados do computador para a nuvem, rode na pasta `backend` (pode repetir, sem duplicar nada):

```bash
.venv\Scripts\python ..\deploy\migrar_nuvem.py https://ENDERECO-DO-SITE/api
```

## Pastas principais

- `app/`: as telas
- `backend/`: a API, que guarda as peças e conversa com o Gemini
- `deploy/`: scripts de publicação (`enviar.sh` e `instalar.sh` são de uma tentativa com servidor próprio e não são mais usados)

No computador, os dados ficam num SQLite e as fotos numa pasta. Na nuvem, vai tudo para o Turso, porque a Vercel não guarda arquivos entre um pedido e outro. A fila da IA anda enquanto o app está aberto e continua de onde parou na próxima vez.

## Autoria

Rafaela Bessa, com o Claude, da Anthropic, como par de programação no planejamento, na pesquisa, no código e nos testes.
