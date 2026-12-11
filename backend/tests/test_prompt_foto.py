from app import ia


def test_prompt_da_foto_ia_usa_a_observacao_da_dona():
    ficha = {"cor_principal": "preto", "descricao_curta": "short jeans", "comprimento": "coxa",
             "regras_visuais": ["barra desfiada"], "descricao_livre": "fica bem enrolado na coxa"}
    p = ia.prompt_foto_ia(ficha)
    assert "fica bem enrolado na coxa" in p
    assert "barra desfiada" in p


def test_tenis_aparece_em_par_como_em_loja_e_roupa_com_manequim():
    tenis = ia.prompt_foto_ia({"cor_principal": "branco", "papel": "calcado", "regras_visuais": []})
    assert "PAR completo" in tenis and "ghost mannequin" not in tenis
    blusa = ia.prompt_foto_ia({"cor_principal": "branco", "papel": "parte_de_cima", "regras_visuais": []})
    assert "ghost mannequin" in blusa


def test_foto_da_peca_sai_em_chroma_e_peca_rosa_usa_verde():
    branca = ia.prompt_foto_ia({"cor_principal": "branco", "regras_visuais": []})
    rosa = ia.prompt_foto_ia({"cor_principal": "rosa", "regras_visuais": []})
    assert "#FF00FF" in branca and "#00B140" in rosa


def test_prompt_sem_observacao_nao_tem_linha_vazia():
    p = ia.prompt_foto_ia({"cor_principal": "preto", "regras_visuais": [], "descricao_livre": "  "})
    assert "Observação da dona" not in p


def test_blusa_nao_vira_body():
    blusa = ia.prompt_foto_ia({"tipo": "blusa", "papel": "parte_de_cima", "cor_principal": "preto", "regras_visuais": []})
    assert "Não é um body" in blusa and "vão entre as pernas" not in blusa
    body = ia.prompt_foto_ia({"tipo": "body", "papel": "parte_de_cima", "cor_principal": "preto", "regras_visuais": []})
    assert "É um body" in body
    short = ia.prompt_foto_ia({"tipo": "short", "papel": "parte_de_baixo", "cor_principal": "azul", "regras_visuais": []})
    assert "não mostre o vão" in short
    saia = ia.prompt_foto_ia({"tipo": "saia", "papel": "parte_de_baixo", "cor_principal": "branco", "regras_visuais": []})
    assert "É saia" in saia
