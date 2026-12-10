import io

from PIL import Image

from .conftest import esperar, foto


def _tamanho(cliente, caminho):
    return Image.open(io.BytesIO(cliente.get(f"/fotos/{caminho}").content)).size


def _cadastrar(cliente):
    r = cliente.post("/pecas/lote", files=[("fotos", ("f.jpg", foto(tamanho=(600, 400)), "image/jpeg"))])
    assert r.status_code == 201, r.text
    pid = r.json()["pecas"][0]
    esperar(lambda: cliente.get(f"/pecas/{pid}").json()["foto_ia_status"] == "pronta")
    return pid


def test_girar_foto_original_para_a_direita_e_esquerda(cliente):
    pid = _cadastrar(cliente)
    antes = cliente.get(f"/pecas/{pid}").json()
    assert _tamanho(cliente, antes["foto_original"]) == (600, 400)

    r = cliente.post(f"/pecas/{pid}/girar", json={"qual": "original", "sentido": "direita"})
    assert r.status_code == 200, r.text
    depois = r.json()
    # nome novo: o celular não mostra a versão antiga guardada em cache
    assert depois["foto_original"] != antes["foto_original"]
    assert _tamanho(cliente, depois["foto_original"]) == (400, 600)
    assert cliente.get(f"/fotos/{antes['foto_original']}").status_code == 404

    r = cliente.post(f"/pecas/{pid}/girar", json={"qual": "original", "sentido": "esquerda"})
    assert _tamanho(cliente, r.json()["foto_original"]) == (600, 400)


def test_girar_foto_ia(cliente):
    pid = _cadastrar(cliente)
    antes = cliente.get(f"/pecas/{pid}").json()
    r = cliente.post(f"/pecas/{pid}/girar", json={"qual": "ia", "sentido": "direita"})
    assert r.status_code == 200, r.text
    assert r.json()["foto_ia"] != antes["foto_ia"]
    assert _tamanho(cliente, r.json()["foto_ia"]) == (1200, 900)


def test_girar_valores_invalidos(cliente):
    pid = _cadastrar(cliente)
    assert cliente.post(f"/pecas/{pid}/girar", json={"qual": "original", "sentido": "cima"}).status_code == 422
    assert cliente.post(f"/pecas/999/girar", json={"qual": "original", "sentido": "direita"}).status_code == 404
