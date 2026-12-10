# Guarda-roupa com IA

App pessoal de iPhone para organizar o armário e montar looks com IA.

- `backend/`: API em Python (FastAPI + SQLite). Guarda as peças, as fotos e chama o Gemini.
- `app/`: app do iPhone em React Native + Expo (TypeScript), com Expo Router.

## O que já funciona (Fase B, entrega 1: cadastro de peças)

- **Cadastro em lote:** escolher várias fotos de uma vez (até 60). Cada foto vira uma peça. Dá para
  **juntar** frente e costas numa peça só e escrever uma **observação** (vale mais que a foto).
- Lotes grandes são enviados em partes de 8 fotos.
- **Fila da IA no servidor:** para cada peça, o Gemini preenche a ficha (tipo, cor, comprimento,
  regras visuais...) e depois gera a **foto IA** (manequim invisível, fundo #F2F2F2, 3:4).
  Se o Gemini falhar, tenta 3 vezes; depois marca "erro" e mostra "Tentar de novo".
  Se o servidor reiniciar, a fila continua de onde parou.
- **Conferir peças:** acompanha o progresso, mostra as dúvidas da IA, permite corrigir a ficha e
  confirmar uma a uma ou todas de uma vez.
- **Armário:** filtros por categoria e cor, ordem (recentes, mais usadas, esquecidas), contador de uso
  em cada peça, alternar entre foto IA e original, botão "Usei hoje", arquivar.
- Fotos HEIC do iPhone e fotos deitadas são convertidas para JPEG em pé.
- **IA de mentira:** sem chave do Gemini, o backend responde fichas e fotos de teste, sem custo.

## Rodar o backend (no PC)

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows  (no Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env        # e edite: senha e, quando quiser, a chave do Gemini
uvicorn app.main:app --host 0.0.0.0 --port 8000
pytest                        # testes (usam a IA de mentira)
```

A chave do Gemini fica **só no `.env`**, que não vai para o Git.

## Rodar o app (no iPhone, com Expo Go)

```bash
cd app
npm install
npx expo start
```

Abra a câmera do iPhone, leia o QR code e o app abre no Expo Go. Na primeira tela, coloque o endereço
do PC na rede de casa (ex.: `http://192.168.0.10:8000`) e a senha do `.env`.
O iPhone e o PC precisam estar no mesmo Wi-Fi.

Também dá para testar no navegador: `npx expo start --web` (e `CORS_ORIGENS=http://localhost:8081` no `.env`).

## Próximos passos

1. Rodar com a chave paga do Gemini em algumas peças reais.
2. Pedir look (estilista Claude x Gemini sorteado) e imagem do look no manequim.
3. Subir o backend na Oracle (grátis) quando for para o uso diário.
