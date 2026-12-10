"""Chamadas ao Gemini: ficha da peça (texto) e foto de exposição (imagem).

Sem GEMINI_API_KEY no .env, usa a "IA de mentira": respostas fixas e sem custo,
para testar o app inteiro sem gastar crédito.
"""
import base64
import io
import json
import time
from pathlib import Path

import httpx
from PIL import Image

from . import config
from .fotos import padronizar_fundo

VOCAB = json.loads((Path(__file__).parent / "vocabulario.json").read_text(encoding="utf-8"))
URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
CUSTO_FOTO_IA = 0.04  # US$ aproximado por imagem (teste de 10/12)
ATRASO_MENTIRA = 1.0  # segundos; os testes deixam em 0


class ErroIA(Exception):
    """Falha que vale a pena tentar de novo (rede, limite, resposta estranha)."""


def _lista(nome: str) -> str:
    v = VOCAB[nome]
    return " | ".join(v.keys() if isinstance(v, dict) else v)


def prompt_ficha(observacao: str | None) -> str:
    return f"""Você é um assistente de catalogação de roupas para um app pessoal de guarda-roupa.
Vou mandar 1 a 3 fotos de UMA MESMA PEÇA (frente, costas ou detalhe) e, às vezes, uma observação da dona.
A observação dela vale mais que a foto quando as duas discordarem.

Responda SOMENTE com um JSON válido neste formato:
{{
  "descricao_curta": "uma frase em português descrevendo a peça como uma pessoa descreveria",
  "tipo": "uma de: {_lista('tipo')}",
  "cor_principal": "uma de: {_lista('cor')}",
  "cores_secundarias": ["mesma lista de cores, pode ser vazia"],
  "estampa": "uma de: {_lista('estampa')}",
  "tecido": "uma de: {_lista('tecido')}",
  "sensacao_termica": "uma de: {_lista('sensacao_termica')}",
  "caimento": "uma de: {_lista('caimento')}",
  "comprimento": "onde a peça termina no corpo, uma de: {_lista('comprimento')}",
  "regras_visuais": ["2 a 4 frases curtas que uma imagem dessa peça NUNCA pode quebrar: comprimento, amarração, cor, caimento do tecido. Ex.: 'a barra cobre o tornozelo', 'amarra no pescoço como um choker, nó atrás'"],
  "formalidade": "número de 1 (bem casual) a 5 (bem formal)",
  "estilos": ["1 ou 2 de: {_lista('estilos')}"],
  "ocasioes": ["1 ou mais de: {_lista('ocasioes')}"],
  "climas": ["1 ou mais de: {_lista('climas')}"],
  "pode_na_chuva": true ou false,
  "detalhes": ["detalhes visíveis importantes, ex.: costas abertas, botões dourados, amarração, fenda"],
  "confianca": "alta | media | baixa",
  "duvidas": ["o que você não conseguiu ver ou não tem certeza"]
}}

Regras:
- Use SOMENTE os valores das listas. Se nada servir, use "outro" (tipo) ou "outra" (estampa).
- Não invente marca nem detalhes que não aparecem.
- Se a foto estiver dobrada ou de lado e o tipo for ambíguo, diga em "duvidas" e use confiança media ou baixa.

Observação da dona: {observacao or '(nenhuma)'}"""


def validar_ficha(f: dict) -> dict:
    """Mantém só valores do vocabulário. O que vier fora vira dúvida para ela revisar."""
    duvidas = [d for d in f.get("duvidas", []) if isinstance(d, str)]
    out: dict = {}

    def um(campo, vocab_nome, padrao):
        v = f.get(campo)
        validos = VOCAB[vocab_nome]
        if v in validos:
            return v
        if v:
            duvidas.append(f"{campo}: a IA respondeu '{v}', que não está na lista")
        return padrao

    def varios(campo, vocab_nome):
        return [x for x in f.get(campo, []) if x in VOCAB[vocab_nome]]

    out["tipo"] = um("tipo", "tipo", "outro")
    out["papel"] = VOCAB["tipo"][out["tipo"]]
    out["cor_principal"] = um("cor_principal", "cor", None)
    out["cores_secundarias"] = varios("cores_secundarias", "cor")
    out["estampa"] = um("estampa", "estampa", "outra")
    out["tecido"] = um("tecido", "tecido", "nao_sei")
    out["sensacao_termica"] = um("sensacao_termica", "sensacao_termica", None)
    out["caimento"] = um("caimento", "caimento", None)
    out["comprimento"] = um("comprimento", "comprimento", None)
    out["estilos"] = varios("estilos", "estilos")[:2]
    out["ocasioes"] = varios("ocasioes", "ocasioes")
    out["climas"] = varios("climas", "climas")
    out["confianca"] = um("confianca", "confianca", "baixa")
    try:
        out["formalidade"] = min(5, max(1, int(f.get("formalidade", 2))))
    except (TypeError, ValueError):
        out["formalidade"] = 2
    out["pode_na_chuva"] = bool(f.get("pode_na_chuva", False))
    out["descricao_curta"] = str(f.get("descricao_curta", ""))[:200]
    out["regras_visuais"] = [str(x)[:150] for x in f.get("regras_visuais", [])][:5]
    out["detalhes"] = [str(x)[:120] for x in f.get("detalhes", [])][:8]
    out["duvidas"] = duvidas
    return out


def _chamar(modelo: str, partes: list, geracao: dict, timeout: float) -> dict:
    try:
        r = httpx.post(
            URL.format(modelo=modelo),
            headers={"x-goog-api-key": config.GEMINI_API_KEY},
            json={"contents": [{"parts": partes}], "generationConfig": geracao},
            timeout=timeout,
        )
    except httpx.HTTPError as e:
        raise ErroIA(f"rede: {e}") from e
    if r.status_code != 200:
        raise ErroIA(f"Gemini respondeu {r.status_code}: {r.text[:300]}")
    return r.json()


def _imagem(caminho: Path) -> dict:
    return {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(caminho.read_bytes()).decode()}}


def gerar_ficha(fotos: list[Path], observacao: str | None) -> dict:
    if config.IA_DE_MENTIRA:
        time.sleep(ATRASO_MENTIRA)
        return validar_ficha({
            "descricao_curta": "peça de teste (IA de mentira)", "tipo": "blusa", "cor_principal": "preto",
            "estampa": "lisa", "tecido": "malha", "sensacao_termica": "fresca", "caimento": "regular",
            "comprimento": "cintura", "regras_visuais": ["modo teste: confira a ficha"], "formalidade": 2,
            "estilos": ["casual"], "ocasioes": ["dia_a_dia"], "climas": ["calor"], "confianca": "baixa",
            "duvidas": ["ficha de teste: o app está sem chave do Gemini"],
        })
    partes = [_imagem(p) for p in fotos[:3]] + [{"text": prompt_ficha(observacao)}]
    r = _chamar(config.MODELO_FICHA, partes,
                {"responseMimeType": "application/json", "thinkingConfig": {"thinkingLevel": "low"}}, 180)
    try:
        texto = r["candidates"][0]["content"]["parts"][-1]["text"]
        return validar_ficha(json.loads(texto))
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        raise ErroIA(f"resposta sem JSON válido: {e}") from e


# Como cada tipo de peça aparece em loja online. Roupa usa manequim invisível; o resto, foto de produto.
ENQUADRAMENTO = {
    "calcado": "Foto de produto de loja online: o PAR completo (os dois pés), mesmo que a foto mostre só um. "
               "Um pé de perfil, mostrando a lateral de fora, e o outro logo atrás, um pouco deslocado e virado em 3/4, "
               "mostrando a frente. Apoiados sobre o próprio fundo liso, sem linha de chão ou parede, só uma sombra suave embaixo. "
               "Sem pés, pernas ou manequim.",
    "bolsa": "Foto de produto de loja online: bolsa em pé, de frente com leve ângulo 3/4, alça arrumada de forma "
             "natural, mostrando o formato e o volume. Sem pessoa ou manequim.",
    "acessorio": "Foto de produto de loja online: peça centralizada, no ângulo que melhor mostra o formato "
                 "(em pé ou flat lay). Sem pessoa ou manequim.",
}
CORES_CLARAS = {"branco", "off_white", "bege", "rosa_claro", "azul_claro", "prateado"}
ENQUADRAMENTO_ROUPA ="Estilo manequim invisível (ghost mannequin), peça de frente, inteira no quadro."


def prompt_foto_ia(ficha: dict) -> str:
    regras = [f"Mesma cor ({ficha.get('cor_principal')}), mesma estampa e mesmos detalhes da foto."]
    obs = (ficha.get("descricao_livre") or "").strip()
    if obs:
        # a dona conhece a peça: o que ela escreve vale mais que a foto e que a ficha
        regras.append(f"Observação da dona da peça (prioridade máxima, corrige a foto se preciso): {obs}")
    regras += ficha.get("regras_visuais") or []
    if ficha.get("comprimento") and ficha["comprimento"] != "nao_se_aplica":
        regras.append(f"Comprimento: {ficha['comprimento'].replace('_', ' ')}.")
    if ficha.get("cor_principal") in CORES_CLARAS:
        # peça clara some no fundo claro: reforça borda e sombra (o fundo continua o mesmo para todas)
        regras.append("A peça é clara: destaque-a do fundo só com contorno nítido e uma sombra projetada um pouco "
                      "mais marcada atrás dela. Não acrescente dobras, drapeados ou volume por causa disso. "
                      "Não mude a cor da peça nem a do fundo.")
    # sem isso a IA "embeleza" a peça (mais volume, mais drapeado, barra dramática)
    regras.append("Fidelidade acima de tudo: mesmo formato, proporções, comprimento e volume da peça real da foto, "
                  "tecido assentado de forma natural. Não invente drapeados, babados, movimento ou detalhes que não "
                  "existem; é foto de catálogo realista, não ilustração de moda.")
    numeradas = "\n".join(f"{i}. {r}" for i, r in enumerate(regras, 1))
    return f"""Gere uma imagem: foto de catálogo da peça da foto anexada ({ficha.get('descricao_curta')}).

REGRAS FIXAS (não quebre nenhuma):
{numeradas}
{len(regras)+1}. {ENQUADRAMENTO.get(ficha.get("papel"), ENQUADRAMENTO_ROUPA)}
{len(regras)+2}. Fundo liso e uniforme cinza muito claro #F2F2F2 de ponta a ponta (sem degradê, sem chão, parede ou cenário), luz de estúdio difusa e frontal, só uma sombra suave e difusa logo atrás/embaixo da peça (nunca sombra dura ou comprida projetada para o lado), formato 3:4.
{len(regras)+3}. Nada de pessoa, cabide, etiqueta ou texto."""


def gerar_foto_ia(foto: Path, ficha: dict, destino: Path) -> str:
    """Gera a foto de exposição e salva em `destino`. Devolve o prompt usado."""
    prompt = prompt_foto_ia(ficha)
    if config.IA_DE_MENTIRA:
        time.sleep(ATRASO_MENTIRA)
        fundo = Image.new("RGB", (900, 1200), "#F2F2F2")
        img = Image.open(foto).convert("RGB")
        img.thumbnail((760, 1060))
        fundo.paste(img, ((900 - img.width) // 2, (1200 - img.height) // 2))
        fundo.save(destino, "JPEG", quality=88)
        return prompt
    r = _chamar(config.MODELO_IMAGEM, [_imagem(foto), {"text": prompt}],
                {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "3:4"}}, 300)
    for p in r.get("candidates", [{}])[0].get("content", {}).get("parts", []):
        dados = p.get("inlineData") or p.get("inline_data")
        if dados:
            img = Image.open(io.BytesIO(base64.b64decode(dados["data"])))
            padronizar_fundo(img).save(destino, "JPEG", quality=90)
            return prompt
    raise ErroIA("o Gemini não devolveu imagem")
