import os
import time

from app import config, db, ia, limpeza


def test_gasto_de_imagem_e_texto_entra_no_contador(cliente):
    ia._anotar_gasto("modelo-img", {"responseModalities": ["IMAGE"]}, {})
    ia._anotar_gasto("modelo-txt", {}, {"usageMetadata": {"promptTokenCount": 1_000_000, "candidatesTokenCount": 0}})
    r = cliente.get("/gastos").json()
    assert r["mes"]["imagens"] == 1 and r["mes"]["chamadas"] == 2
    assert abs(r["mes"]["custo"] - (ia.CUSTO_FOTO_IA + config.PRECO_TEXTO_ENTRADA)) < 1e-6


def test_limpeza_apaga_so_versao_velha_que_nao_esta_em_uso(cliente):
    pasta = config.PASTA_FOTOS / "pecas" / "1"
    pasta.mkdir(parents=True, exist_ok=True)
    velha, atual, nova, original = (pasta / n for n in ("ia_velha.jpg", "ia_atual.jpg", "ia_nova.jpg", "orig_x.jpg"))
    for f in (velha, atual, nova, original):
        f.write_bytes(b"x")
    with db.conectar() as c:  # a linha entra antes de envelhecer o arquivo (a limpeza diária roda em paralelo)
        c.execute("INSERT INTO pecas (id, status) VALUES (1, 'ativa')")
        c.execute("INSERT INTO fotos_ia (peca_id, status, arquivo) VALUES (1, 'pronta', 'pecas/1/ia_atual.jpg')")
    antigo = time.time() - 40 * 86400
    for f in (velha, atual, original):
        os.utime(f, (antigo, antigo))
    limpeza.limpar()  # a limpeza diária do servidor pode ter rodado antes (corrida no Windows): confere os arquivos
    assert not velha.exists()
    assert atual.exists() and nova.exists() and original.exists()
