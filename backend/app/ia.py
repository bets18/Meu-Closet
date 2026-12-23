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
from .fotos import COR_FUNDO_LOOK, COR_FUNDO_PECA, chroma_ok, padronizar_fundo, trocar_fundo_chroma

VOCAB = json.loads((Path(__file__).parent / "vocabulario.json").read_text(encoding="utf-8"))
URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
CUSTO_FOTO_IA = config.PRECO_IMAGEM_SAIDA  # US$ por imagem gerada (tabela do Google, 19/12)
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
    resposta = r.json()
    _anotar_gasto(modelo, geracao, resposta)
    return resposta


def _anotar_gasto(modelo: str, geracao: dict, resposta: dict, fator: float = 1.0) -> None:
    """Guarda a estimativa de custo da chamada (para o contador de gastos). Nunca derruba o pedido.
    `fator` 0.5 no pedido em lote (o Google cobra metade)."""
    try:
        uso = resposta.get("usageMetadata") or {}
        entrada = uso.get("promptTokenCount") or 0
        saida = (uso.get("candidatesTokenCount") or 0) + (uso.get("thoughtsTokenCount") or 0)
        if "IMAGE" in (geracao.get("responseModalities") or []):
            tipo = "imagem"
            custo = CUSTO_FOTO_IA + entrada * config.PRECO_IMAGEM_ENTRADA / 1_000_000
        else:
            tipo = "texto"
            custo = (entrada * config.PRECO_TEXTO_ENTRADA + saida * config.PRECO_TEXTO_SAIDA) / 1_000_000
        from . import db
        with db.conectar() as c:
            c.execute("INSERT INTO gastos_ia (tipo, modelo, tokens_entrada, tokens_saida, custo) VALUES (?,?,?,?,?)",
                      (tipo, modelo, entrada, saida, custo * fator))
    except Exception:  # o contador é só informativo
        pass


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
ENQUADRAMENTO_ROUPA = ("Estilo manequim invisível (ghost mannequin): a peça VESTIDA num manequim invisível, com volume "
                       "de corpo, de frente, inteira no quadro. Fotografe a peça de novo: não recorte nem reaproveite a "
                       "foto anexada, e nunca a mostre dobrada, deitada ou chapada.")
# o que o manequim invisível preenche depende da peça (sem isso a IA "completa" blusas virando body)
VOLUME_POR_PAPEL = {
    "parte_de_cima": "Só o tronco preenchido (ombros, busto, cintura). A peça termina onde a barra dela termina: "
                     "não acrescente calcinha, fundo de body, short ou qualquer parte de baixo. Não é um body.",
    "camada_externa": "Tronco e mangas preenchidos, a peça aberta ou fechada como na foto. Nada embaixo dela.",
    "parte_de_baixo": "Cintura e quadril preenchidos, vista de frente como foto de loja. A barra fica fechada e "
                      "assentada: não mostre o vão entre as pernas, o avesso, o forro ou buraco escuro dentro da "
                      "peça. Nada em cima (sem blusa).",
    "peca_unica": "Corpo preenchido do ombro até onde a peça termina, no comprimento real.",
}
VOLUME_BODY = "É um body: tronco preenchido e o fundo do body fechado entre as pernas, como na foto."
VOLUME_SAIA = ("É saia (ou short-saia): de frente, a parte da frente lisa e reta como saia, caindo natural. "
               "Não mostre as pernas do short de dentro, o vão entre as pernas, o avesso ou buraco escuro.")


def _enquadramento(ficha: dict) -> str:
    papel = ficha.get("papel")
    if papel in ENQUADRAMENTO:
        return ENQUADRAMENTO[papel]
    tipo = ficha.get("tipo")
    volume = (VOLUME_BODY if tipo == "body" else VOLUME_SAIA if tipo in ("saia", "short_saia")
              or "saia" in (ficha.get("descricao_curta") or "").lower()
              else VOLUME_POR_PAPEL.get(papel, ""))
    return f"{ENQUADRAMENTO_ROUPA} {volume}".strip()


def prompt_foto_ia(ficha: dict) -> str:
    chave = chave_do_look([ficha])
    regras = [f"Mesma cor ({ficha.get('cor_principal')}), mesma estampa e mesmos detalhes da foto."]
    obs = (ficha.get("descricao_livre") or "").strip()
    if obs:
        # a dona conhece a peça: o que ela escreve vale mais que a foto e que a ficha
        regras.append(f"Observação da dona da peça (prioridade máxima, corrige a foto se preciso): {obs}")
    regras += ficha.get("regras_visuais") or []
    if ficha.get("comprimento") and ficha["comprimento"] != "nao_se_aplica":
        regras.append(f"Comprimento: {ficha['comprimento'].replace('_', ' ')}.")
    # sem isso a IA "embeleza" a peça (mais volume, mais drapeado, barra dramática)
    regras.append("Fidelidade acima de tudo: mesmo formato, proporções, comprimento e volume da peça real da foto, "
                  "tecido assentado de forma natural. Não invente drapeados, babados, movimento ou detalhes que não "
                  "existem; é foto de catálogo realista, não ilustração de moda.")
    numeradas = "\n".join(f"{i}. {r}" for i, r in enumerate(regras, 1))
    return f"""Gere uma imagem: foto de catálogo da peça da foto anexada ({ficha.get('descricao_curta')}).

REGRAS FIXAS (não quebre nenhuma):
{numeradas}
{len(regras)+1}. {_enquadramento(ficha)}
{len(regras)+2}. Fundo CHROMA KEY {NOME_CHAVE[chave]} puro e chapado ({HEX_CHAVE[chave]}) de ponta a ponta, sem degradê, sem sombra, sem chão, parede ou cenário (o fundo é trocado depois). Luz de estúdio difusa e frontal na peça, sem reflexo da cor do fundo nela. Formato 3:4.
{len(regras)+3}. Nada de pessoa, cabide, etiqueta ou texto."""


def gerar_foto_ia(foto: Path, ficha: dict, destino: Path) -> str:
    """Gera a foto de exposição e salva em `destino`. Devolve o prompt usado."""
    prompt = prompt_foto_ia(ficha)
    if config.IA_DE_MENTIRA:
        time.sleep(ATRASO_MENTIRA)
        fundo = Image.new("RGB", (900, 1200), COR_FUNDO_PECA)
        img = Image.open(foto).convert("RGB")
        img.thumbnail((760, 1060))
        fundo.paste(img, ((900 - img.width) // 2, (1200 - img.height) // 2))
        fundo.save(destino, "JPEG", quality=88)
        return prompt
    r = _chamar(config.MODELO_IMAGEM, *pedido_foto_ia(foto, prompt), 300)
    salvar_foto_ia(r, ficha, destino)
    return prompt


GERACAO_FOTO_IA = {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "3:4"}}


def pedido_foto_ia(foto: Path, prompt: str) -> tuple[list, dict]:
    """Partes e configuração do pedido da foto IA (o mesmo na hora e no pedido em lote)."""
    return [_imagem(foto), {"text": prompt}], GERACAO_FOTO_IA


def salvar_foto_ia(resposta: dict, ficha: dict, destino: Path) -> None:
    """Pega a imagem da resposta do Gemini, troca o fundo chroma pelo rosa e salva em `destino`."""
    for p in (resposta.get("candidates") or [{}])[0].get("content", {}).get("parts", []):
        dados = p.get("inlineData") or p.get("inline_data")
        if dados:
            img = Image.open(io.BytesIO(base64.b64decode(dados["data"])))
            img.convert("RGB").save(destino.with_name(destino.stem + "_chroma.png"))
            trocar_fundo_chroma(img, chave_do_look([ficha]), COR_FUNDO_PECA, sombra="atras").save(destino, "JPEG", quality=92)
            return
    raise ErroIA("o Gemini não devolveu imagem")


# ---------------- looks ----------------
ORDEM_CAMADA = {"acessorio": 0, "camada_externa": 1, "parte_de_cima": 2, "peca_unica": 2, "roupa_de_banho": 2,
                "parte_de_baixo": 3, "calcado": 4, "bolsa": 5}
CAMPOS_ARMARIO = ("id", "papel", "tipo", "descricao_curta", "descricao_livre", "cor_principal", "cores_secundarias",
                  "estampa", "tecido", "caimento", "comprimento", "sensacao_termica", "formalidade", "estilos",
                  "ocasioes", "climas", "pode_na_chuva", "usos", "ultimo_uso")


# Perfil de estilo que ela deu nos testes (09/12) e as correções dela. Vale enquanto ela não escrever o dela no app.
PERFIL_PADRAO = (
    "Tem 21 anos, 1,47 m, corpo curvilíneo com busto médio-grande. Gosta de roupa confortável e moderna, "
    "com cara da idade dela: descolada ou fofa; nada com cara de adulta ou de mãe. Ama decote (inclusive o "
    "babydoll de decote V fundo), mas evita decote grande no estágio e na faculdade. Usa muita blusa preta. "
    "Esconde os braços: blusa que mostra o braço vai com casaco ou jaqueta para levar. Mostra a barriga só "
    "numa faixa abaixo do umbigo, nunca a barriga toda. Blusa sempre por fora, nunca por dentro. Calças "
    "compridas e largas, caindo por cima do tênis; salto só com vestido ou saia, nunca com calça. "
    "Na faculdade usa sempre a mesma bolsa e o mesmo tênis."
)


def prompt_looks(armario: list[dict], pedido: str | None, ocasiao: str | None, clima: str | None,
                 perfil: str | None, preferencias: list[str], fixas: list[int] = (),
                 recentes: list[str] = (), ja_sugeridos: list[list[int]] | None = None) -> str:
    """ja_sugeridos != None: modo look do dia (inovar e não repetir combinações já mostradas)."""
    pecas = [{k: p.get(k) for k in CAMPOS_ARMARIO if p.get(k) not in (None, "", [])} for p in armario]
    linhas = []
    if pedido:
        linhas.append(f"Pedido dela (o mais importante): {pedido}")
    if ocasiao:
        linhas.append(f"Ocasião: {ocasiao}")
    if clima:
        linhas.append(f"Clima: {clima}")
    linhas.append(f"Sobre ela: {perfil or PERFIL_PADRAO}")
    if preferencias:
        linhas.append("REGRAS DELA (nunca quebre; valem mais que qualquer outra coisa):\n"
                      + "\n".join(f"- {p}" for p in preferencias))
    if fixas:
        linhas.append(f"Nesta ocasião ela SEMPRE usa as peças {list(fixas)}: coloque todas elas nos 2 looks "
                      "e monte o resto em volta delas.")
    if recentes:
        linhas.append("O QUE ELA USOU NOS ÚLTIMOS DIAS (não repita): não use de novo a parte de cima, a parte de baixo "
                      "ou a peça única usadas nos últimos 3 dias, e nunca repita um look inteiro da semana. Calçado, "
                      "bolsa e as peças de sempre podem repetir. Se não houver opção, repita a peça usada há mais "
                      "tempo e diga na dica.\n" + "\n".join(f"- {r}" for r in recentes))
    if ja_sugeridos is not None:
        linhas.append(
            "MODO LOOK DO DIA: aqui ela quer ser surpreendida, não o óbvio. Seja criativa e inovadora: "
            "combinações inesperadas que ela não montaria sozinha, mistura de estilos (ex.: peça esportiva com "
            "peça delicada), contraste de cores ou texturas, sobreposições, a peça esquecida no armário como "
            "protagonista (poucos usos ou uso antigo) e um truque de styling na dica (amarrar, dobrar, "
            "abrir, usar ao contrário). Os 2 looks devem ser bem diferentes entre si e das combinações abaixo. "
            "Continue respeitando as regras dela, a ocasião e o clima."
            + ("\nCOMBINAÇÕES JÁ MOSTRADAS NAS ÚLTIMAS SEMANAS (não repita nenhuma, nem com uma peça só trocada; "
               "mude pelo menos a parte de cima e a de baixo):\n" + "\n".join(f"- {s}" for s in ja_sugeridos)
               if ja_sugeridos else ""))
    return f"""Você é a estilista pessoal dela e monta looks SÓ com as peças do armário abaixo.

{chr(10).join(linhas) or "Sem pedido específico: sugira looks bonitos para o dia a dia."}

ARMÁRIO (JSON; use apenas estes ids):
{json.dumps(pecas, ensure_ascii=False)}

Monte exatamente 2 looks DIFERENTES entre si (estilos ou peças principais diferentes), cada um completo:
- parte_de_cima + parte_de_baixo, OU uma peca_unica;
- calçado se houver algum que combine;
- camada_externa, bolsa e acessórios só se fizerem sentido para o pedido/clima;
- nunca duas peças do mesmo papel, exceto acessórios;
- só use peças cujo campo ocasioes combine com a ocasião pedida (ex.: nada de vestido longo ou decote grande para faculdade/estágio);
- combine cores, formalidade, clima e ocasião; prefira peças pouco usadas (campo usos) quando empatar;
- se o armário não tiver peças boas para isso, monte o melhor possível e diga na dica o que está faltando.

Responda só JSON: {{"looks": [{{"pecas": [ids], "nome": "nome curto e simpático", "dica": "1 ou 2 frases: por que funciona e como usar (ex.: dobrar a manga, amarrar a camisa)"}}, ...]}}"""


def _look_de_mentira(armario: list[dict], deslocamento: int) -> list[int]:
    escolhidas, usados = [], set()
    for p in armario[deslocamento:] + armario[:deslocamento]:
        if p["papel"] in ("parte_de_cima", "parte_de_baixo", "calcado") and p["papel"] not in usados:
            usados.add(p["papel"])
            escolhidas.append(p["id"])
    return escolhidas


def validar_looks(bruto: dict, armario: list[dict], fixas: list[int] = ()) -> list[dict]:
    por_id = {p["id"]: p for p in armario}
    fixas = [i for i in fixas if i in por_id]
    looks = []
    for l in (bruto.get("looks") or [])[:2]:
        ids, papeis = [], set()
        for i in fixas:  # as peças de sempre entram primeiro e ganham do que a IA escolheu no mesmo lugar
            ids.append(i)
            papeis.add(por_id[i]["papel"])
        for i in l.get("pecas") or []:
            p = por_id.get(i if isinstance(i, int) else int(i) if str(i).isdigit() else -1)
            if p is None or p["id"] in ids or (p["papel"] != "acessorio" and p["papel"] in papeis):
                continue  # peça inventada, repetida ou dois do mesmo papel
            ids.append(p["id"])
            papeis.add(p["papel"])
        if ids:
            looks.append({"pecas": ids, "nome": str(l.get("nome") or "Look")[:60],
                          "dica": str(l.get("dica") or "")[:400]})
    if not looks:
        raise ErroIA("a IA não montou nenhum look com as suas peças")
    return looks


def sugerir_looks(armario: list[dict], pedido: str | None = None, ocasiao: str | None = None,
                  clima: str | None = None, perfil: str | None = None, preferencias: list[str] = (),
                  fixas: list[int] = (), recentes: list[str] = (),
                  ja_sugeridos: list[list[int]] | None = None) -> list[dict]:
    if config.IA_DE_MENTIRA:
        time.sleep(ATRASO_MENTIRA)
        return validar_looks({"looks": [
            {"pecas": _look_de_mentira(armario, 0), "nome": "Look de teste 1", "dica": "IA de mentira."},
            {"pecas": _look_de_mentira(armario, 1), "nome": "Look de teste 2", "dica": "IA de mentira."},
        ]}, armario, fixas)
    prompt = prompt_looks(armario, pedido, ocasiao, clima, perfil, list(preferencias), list(fixas), list(recentes),
                          ja_sugeridos)
    r = _chamar(config.MODELO_FICHA, [{"text": prompt}],
                {"responseMimeType": "application/json", "thinkingConfig": {"thinkingLevel": "medium"}}, 180)
    try:
        return validar_looks(json.loads(r["candidates"][0]["content"]["parts"][-1]["text"]), armario, fixas)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        raise ErroIA(f"resposta sem JSON válido: {e}") from e


def prompt_manequim(descricao: str | None, com_foto: bool) -> str:
    base = ("Use a foto anexa SÓ como referência de corpo: mesma altura aparente, proporções, formato do corpo, "
            "tom de pele e cabelo. " if com_foto else "")
    return f"""Crie a imagem-base de uma modelo de catálogo que represente a dona do guarda-roupa.
{base}{f"Como ela se descreve: {descricao}" if descricao else ""}

REGRAS FIXAS:
1. Corpo inteiro, da cabeça aos pés, em pé, de frente, braços relaxados ao lado do corpo, pés levemente afastados.
2. Vestindo só um body/collant liso cinza-claro justo e meia-calça nude, descalça (as roupas vão por cima depois).
3. Proporções reais e naturais, nada de corpo idealizado ou alongado.
4. Rosto neutro e simples, sem maquiagem marcante; não precisa ser um retrato fiel.
5. Fundo liso cinza muito claro #F2F2F2, sem chão, parede ou cenário; luz de estúdio difusa e frontal. Formato 3:4.
6. Nada de texto, logo ou acessório."""


def gerar_manequim(foto: Path | None, descricao: str | None, destino: Path) -> str:
    prompt = prompt_manequim(descricao, foto is not None)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if config.IA_DE_MENTIRA:
        time.sleep(ATRASO_MENTIRA)
        Image.new("RGB", (900, 1200), "#F2F2F2").save(destino, "JPEG", quality=88)
        return prompt
    partes = ([_imagem(foto)] if foto else []) + [{"text": prompt}]
    r = _chamar(config.MODELO_IMAGEM, partes,
                {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "3:4"}}, 300)
    for p in r.get("candidates", [{}])[0].get("content", {}).get("parts", []):
        dados = p.get("inlineData") or p.get("inline_data")
        if dados:
            img = Image.open(io.BytesIO(base64.b64decode(dados["data"])))
            padronizar_fundo(img).save(destino, "JPEG", quality=90)
            return prompt
    raise ErroIA("o Gemini não devolveu imagem")


MANEQUIM = Path(__file__).parent / "assets" / "manequim_v2.jpg"  # o manequim que ela aprovou (09/12)

# Jeito de vestir dela: vale para todo look (perfil e correções de 09/12).
REGRAS_DELA = [
    "Calças sempre compridas e por cima do tênis: a barra cobre a parte de cima do calçado, incluindo os cadarços (só a ponta aparece). "
    "A barra NÃO fica reta nem certinha: o tecido sobra e fica amassadinho e empilhado em cima do tênis, com dobras "
    "naturais, quase encostando no chão atrás do calcanhar.",
    "Blusa sempre por fora da calça ou da saia, nunca por dentro.",
    "Salto só com vestido ou saia, nunca com calça.",
]


def _regras_da_peca(p: dict) -> str:
    nome = p.get("descricao_curta") or p.get("tipo")
    det = []
    if p.get("comprimento") and p["comprimento"] != "nao_se_aplica":
        det.append(f"comprimento {p['comprimento'].replace('_', ' ')}")
    if p.get("caimento") and p["caimento"] != "nao_se_aplica":
        det.append(f"caimento {p['caimento']}")
    det += p.get("regras_visuais") or []
    if p.get("descricao_livre"):
        det.append(f"a dona avisou: {p['descricao_livre']}")
    return f"{nome}" + (f" ({'; '.join(det)})" if det else "")


NOME_CHAVE = {"verde": "verde chroma", "magenta": "magenta"}
HEX_CHAVE = {"verde": "#00B140", "magenta": "#FF00FF"}
CORES_ROSADAS = {"vermelho", "vinho", "rosa", "rosa_claro", "lilas", "roxo", "multicolorido"}


def chave_do_look(pecas: list[dict]) -> str:
    """Cor do fundo chroma key. Magenta por padrão: o reflexo dele nas roupas puxa para o rosa, que some no fundo
    rosado (o verde deixava o jeans esverdeado). Verde quando alguma peça é rosa/vermelha/roxa (senão ela sumiria)."""
    for p in pecas:
        if {p.get("cor_principal"), *(p.get("cores_secundarias") or [])} & CORES_ROSADAS:
            return "verde"
    return "magenta"


def prompt_imagem_look(pecas: list[dict], manequim_proprio: bool = False) -> str:
    """manequim_proprio: a modelo-base criada no app (Meu manequim) no lugar do manequim v2 aprovado."""
    chave = chave_do_look(pecas)
    itens = "\n".join(f"{n}. {_regras_da_peca(p)}" for n, p in enumerate(pecas, 2))
    corpo = (
        "A PRIMEIRA imagem é o manequim: use exatamente esse corpo, tom de pele, cabelo e rosto (é a modelo-base dela). "
        "Mesmas proporções. Não deixe mais magro nem mais alto. O body cinza e a meia-calça dela não aparecem."
        if manequim_proprio else
        "A PRIMEIRA imagem é o manequim: use exatamente esse corpo (petite, 1,47 m, curvilíneo, busto médio-grande, "
        "quadril largo, coxas cheias). Mesmas proporções, sem rosto e sem cabelo. Não deixe mais magro nem mais alto.")
    regras = [
        corpo,
        "As outras imagens são as peças, na ordem da lista abaixo. Vista TODAS elas e mais nada. Cada peça igual à foto: "
        "mesma cor, estampa, tecido, comprimento, amarração e detalhes. Não invente nem troque nada.",
        *_regras_de_sempre(chave),
    ]
    fixas = "\n".join(f"{n}. {r}" for n, r in enumerate(regras, 1))
    return f"""Foto de moda do look abaixo, vestido no manequim da primeira imagem.

REGRAS FIXAS (não quebre nenhuma):
{fixas}

PEÇAS (imagem 2 em diante):
{itens}

PARTE LIVRE (aqui você pode criar):
Pose estilosa e descolada de editorial de moda jovem, sempre de frente: peso numa perna com o quadril levemente jogado, uma mão no bolso ou na cintura, a outra solta ou segurando a alça da bolsa, cabeça levemente inclinada, um pé um pouco à frente do outro. Varie a pose de um look para outro. Detalhes de styling são bem-vindos, como a manga dobrada ou a jaqueta aberta, desde que não mudem as peças."""


def prompt_ajuste_look(pecas: list[dict], pedido: str) -> str:
    """Ajuste pontual: a IA recebe a imagem atual do look e muda SÓ o que ela pediu."""
    chave = chave_do_look(pecas)
    itens = "\n".join(f"{n}. {_regras_da_peca(p)}" for n, p in enumerate(pecas, 2))
    regras = [
        "A PRIMEIRA imagem é a foto atual do look. Mantenha tudo igual: o mesmo manequim (corpo, proporções, cor), "
        "as mesmas peças, a mesma pose, o mesmo enquadramento e a mesma luz, a não ser o que o pedido mandar mudar.",
        "As outras imagens são as fotos das peças do look, só para conferir cor, estampa e detalhes. Não acrescente "
        "nem tire peças, a não ser que o pedido mande.",
        *_regras_de_sempre(chave),
    ]
    fixas = "\n".join(f"{n}. {r}" for n, r in enumerate(regras, 1))
    return f"""Edite a foto do look (primeira imagem).

PEDIDO DELA: {pedido.strip()}
Mude SÓ isso. Mantenha todo o resto exatamente igual.

REGRAS FIXAS (não quebre nenhuma, nem por causa do pedido):
{fixas}

PEÇAS (imagem 2 em diante):
{itens}"""


def _regras_de_sempre(chave: str) -> list[str]:
    return [
        *REGRAS_DELA,
        "Manequim DE FRENTE para a câmera: peito e quadril virados para a frente (nada de corpo de lado, de costas "
        "ou andando). Câmera na altura do peito, sem ângulo. Corpo inteiro da cabeça aos pés, centralizado. Formato 3:4.",
        f"Fundo CHROMA KEY: {NOME_CHAVE[chave]} puro e chapado ({'#00B140' if chave == 'verde' else '#FF00FF'}) de ponta a "
        "ponta, BEM vivo e claro (nada de magenta escuro, acinzentado, amarronzado ou com textura), igual nos cantos e no "
        "meio, sem vinheta, sem degradê, sem sombra, sem chão, sem parede e sem cenário (o fundo é trocado depois). Luz de estúdio "
        "frontal e suave nas roupas, sem reflexo da cor do fundo nas roupas nem no manequim. O manequim mantém a cor da "
        "primeira imagem.",
    ]


def gerar_imagem_look(fotos: list[Path], pecas: list[dict], destino: Path, manequim: Path | None = None,
                      ajuste: tuple[Path, str] | None = None) -> str:
    """Gera o look vestido no manequim e salva em `destino`. Devolve o prompt usado.
    `manequim`: a modelo-base criada no app; sem ela, usa o manequim v2 aprovado (assets/manequim_v2.jpg).
    `ajuste`: (imagem atual do look, pedido dela): edita a imagem atual em vez de gerar do zero."""
    if ajuste:
        prompt, primeira = prompt_ajuste_look(pecas, ajuste[1]), ajuste[0]
    else:
        prompt, primeira = prompt_imagem_look(pecas, manequim is not None), manequim or MANEQUIM
    destino.parent.mkdir(parents=True, exist_ok=True)
    if config.IA_DE_MENTIRA:
        time.sleep(ATRASO_MENTIRA)
        fundo = Image.new("RGB", (900, 1200), COR_FUNDO_LOOK)
        altura = 1200 // max(1, len(fotos))
        for n, f in enumerate(fotos):
            img = Image.open(f).convert("RGB")
            img.thumbnail((700, altura - 10))
            fundo.paste(img, ((900 - img.width) // 2, n * altura + 5))
        fundo.save(destino, "JPEG", quality=88)
        return prompt
    chave = chave_do_look(pecas)
    img = None
    for tentativa in range(2):  # fundo chroma apagado/escuro demais para recortar: tenta de novo uma vez só
        r = _chamar(config.MODELO_IMAGEM, [_imagem(primeira)] + [_imagem(f) for f in fotos] + [{"text": prompt}],
                    {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "3:4"}}, 300)
        nova = _primeira_imagem(r)
        if nova is not None:
            img = nova
            if chroma_ok(img, chave):
                break
    if img is None:
        raise ErroIA("o Gemini não devolveu imagem")
    # guarda a original (fundo chroma): dá para trocar a cor do fundo depois sem gastar crédito
    img.convert("RGB").save(destino.with_name(destino.stem + "_chroma.png"))
    trocar_fundo_chroma(img, chave, COR_FUNDO_LOOK).save(destino, "JPEG", quality=92)
    return prompt


def _primeira_imagem(r: dict) -> Image.Image | None:
    for p in r.get("candidates", [{}])[0].get("content", {}).get("parts", []):
        dados = p.get("inlineData") or p.get("inline_data")
        if dados:
            return Image.open(io.BytesIO(base64.b64decode(dados["data"])))
    return None


# ---------------- clima (Open-Meteo: grátis, sem chave) ----------------
DESCRICAO_TEMPO = {0: "céu limpo", 1: "quase sem nuvens", 2: "parcialmente nublado", 3: "nublado", 45: "neblina",
                   48: "neblina", 51: "garoa", 53: "garoa", 55: "garoa", 61: "chuva fraca", 63: "chuva", 65: "chuva forte",
                   80: "pancadas de chuva", 81: "pancadas de chuva", 82: "temporal", 95: "trovoadas", 96: "trovoadas",
                   99: "trovoadas"}


def resumir_clima(maxima: float, minima: float, chuva: int, codigo: int) -> dict:
    """Transforma a previsão no vocabulário do app (calor/ameno/frio) e num texto para a estilista."""
    clima = "calor" if maxima >= 27 else "frio" if maxima < 19 else "ameno"
    descricao = DESCRICAO_TEMPO.get(codigo, "tempo variado")
    texto = f"máx {round(maxima)}°C, mín {round(minima)}°C, {descricao}, {chuva}% de chance de chuva"
    return {"clima": clima, "maxima": round(maxima), "minima": round(minima), "chuva": chuva,
            "descricao": descricao, "texto": texto, "vai_chover": chuva >= 50}


def clima_de_hoje(lat: float, lon: float) -> dict:
    if config.IA_DE_MENTIRA:
        return resumir_clima(29, 20, 10, 1)
    r = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=15, params={
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 1,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"})
    r.raise_for_status()
    d = r.json()["daily"]
    return resumir_clima(d["temperature_2m_max"][0], d["temperature_2m_min"][0],
                         int(d["precipitation_probability_max"][0] or 0), int(d["weather_code"][0] or 0))


# ---------------- shop: o que falta no armário ----------------
def prompt_shop(armario: list[dict], perfil: str | None, preferencias: list[str]) -> str:
    pecas = [{k: p.get(k) for k in CAMPOS_ARMARIO if p.get(k) not in (None, "", [])} for p in armario]
    regras = ("\nREGRAS DELA (respeite):\n" + "\n".join(f"- {p}" for p in preferencias)) if preferencias else ""
    return f"""Você é a estilista pessoal dela. Olhe o armário abaixo e diga o que vale a pena comprar.

Sobre ela: {perfil or PERFIL_PADRAO}{regras}

ARMÁRIO (JSON):
{json.dumps(pecas, ensure_ascii=False)}

Sugira de 3 a 6 peças que MAIS aumentariam as combinações possíveis com o que ela já tem (peças-coringa,
básicos que faltam, algo para uma ocasião sem opção). Nada parecido com o que ela já tem. Seja específica
(tipo, cor, modelagem), sem marca e sem preço.

Responda só JSON: {{"itens": [{{"peca": "nome curto e específico", "por_que": "1 frase: que buraco do armário
resolve", "combina_com": [ids de peças do armário que combinam], "prioridade": "alta" | "media" | "baixa"}}]}}"""


def validar_shop(bruto: dict, armario: list[dict]) -> list[dict]:
    ids = {p["id"] for p in armario}
    itens = []
    for i in (bruto.get("itens") or [])[:6]:
        if not i.get("peca"):
            continue
        combina = [int(x) for x in i.get("combina_com") or [] if str(x).isdigit() and int(x) in ids][:6]
        itens.append({"peca": str(i["peca"])[:80], "por_que": str(i.get("por_que") or "")[:300],
                      "combina_com": combina,
                      "prioridade": i.get("prioridade") if i.get("prioridade") in ("alta", "media", "baixa") else "media"})
    if not itens:
        raise ErroIA("a IA não sugeriu nenhuma peça")
    return itens


def analisar_shop(armario: list[dict], perfil: str | None = None, preferencias: list[str] = ()) -> list[dict]:
    if config.IA_DE_MENTIRA:
        time.sleep(ATRASO_MENTIRA)
        return validar_shop({"itens": [{"peca": "camiseta básica preta", "por_que": "IA de mentira.",
                                        "combina_com": [p["id"] for p in armario[:2]], "prioridade": "alta"}]}, armario)
    r = _chamar(config.MODELO_FICHA, [{"text": prompt_shop(armario, perfil, list(preferencias))}],
                {"responseMimeType": "application/json", "thinkingConfig": {"thinkingLevel": "medium"}}, 180)
    try:
        return validar_shop(json.loads(r["candidates"][0]["content"]["parts"][-1]["text"]), armario)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        raise ErroIA(f"resposta sem JSON válido: {e}") from e
