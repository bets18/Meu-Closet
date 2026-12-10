import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import config, ia

SENHA = "teste123"


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PASTA_DADOS", tmp_path)
    monkeypatch.setattr(config, "PASTA_FOTOS", tmp_path / "fotos")
    monkeypatch.setattr(config, "ARQUIVO_BANCO", tmp_path / "teste.db")
    monkeypatch.setattr(config, "APP_SENHA", SENHA)
    monkeypatch.setattr(config, "IA_DE_MENTIRA", True)
    monkeypatch.setattr(ia, "ATRASO_MENTIRA", 0)
    from app.main import app
    with TestClient(app, headers={"X-Senha": SENHA}) as c:
        yield c


def foto(cor="red", formato="JPEG", tamanho=(400, 600)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", tamanho, cor).save(b, formato)
    return b.getvalue()


def esperar(cond, segundos=15):
    fim = time.time() + segundos
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.1)
    raise AssertionError("tempo esgotado")
