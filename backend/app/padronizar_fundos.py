"""Põe o fundo padrão (o rosa das peças) em todas as fotos IA já feitas. Não chama a IA (custo zero).

Uso, na pasta backend:  python -m app.padronizar_fundos
"""
import uuid

from PIL import Image

from . import db, fotos


def main() -> int:
    feitas = 0
    with db.conectar() as c:
        linhas = c.execute("SELECT peca_id, arquivo FROM fotos_ia WHERE status='pronta' AND arquivo IS NOT NULL").fetchall()
        for peca_id, arquivo in linhas:
            origem = fotos.caminho_absoluto(arquivo)
            if not origem.exists():
                continue
            novo = f"pecas/{peca_id}/ia_{uuid.uuid4().hex[:8]}.jpg"  # nome novo: o celular não usa a do cache
            fotos.padronizar_fundo(Image.open(origem), pintar=fotos.COR_FUNDO_PECA).save(fotos.caminho_absoluto(novo), "JPEG", quality=88)
            c.execute("UPDATE fotos_ia SET arquivo=? WHERE peca_id=?", (novo, peca_id))
            feitas += 1
    print(f"{feitas} fotos com o fundo padronizado (as antigas continuam na pasta).")
    return feitas


if __name__ == "__main__":
    main()
