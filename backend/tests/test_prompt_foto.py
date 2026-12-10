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


def test_peca_clara_ganha_reforco_de_sombra_mas_mesmo_fundo():
    branca = ia.prompt_foto_ia({"cor_principal": "branco", "regras_visuais": []})
    preta = ia.prompt_foto_ia({"cor_principal": "preto", "regras_visuais": []})
    assert "A peça é clara" in branca and "A peça é clara" not in preta
    assert "#F2F2F2" in branca and "#F2F2F2" in preta


def test_prompt_sem_observacao_nao_tem_linha_vazia():
    p = ia.prompt_foto_ia({"cor_principal": "preto", "regras_visuais": [], "descricao_livre": "  "})
    assert "Observação da dona" not in p
