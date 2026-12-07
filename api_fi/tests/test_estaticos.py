from types import SimpleNamespace

import pytest

from app.robos import estaticos


class RotaFalsa:
    def __init__(self, url: str, tipo: str = "script", status: int = 200, corpo: bytes = b"js"):
        self.request = SimpleNamespace(url=url, resource_type=tipo, method="GET")
        self._resposta = SimpleNamespace(
            status=status, headers={"content-type": "text/javascript", "content-encoding": "gzip"}, body=lambda: corpo
        )
        self.buscas = 0
        self.entregue: dict = {}

    def fetch(self):
        self.buscas += 1
        return self._resposta

    def fulfill(self, **kwargs):
        self.entregue = kwargs


@pytest.fixture(autouse=True)
def cache_limpo():
    estaticos.limpar()
    yield
    estaticos.limpar()


def test_segunda_vez_sai_do_cache_sem_buscar():
    primeira = RotaFalsa("https://portal/main.js")
    assert estaticos.servir(primeira)
    assert primeira.buscas == 1

    segunda = RotaFalsa("https://portal/main.js")
    assert estaticos.servir(segunda)
    assert segunda.buscas == 0
    assert segunda.entregue["body"] == b"js"
    assert "content-encoding" not in segunda.entregue["headers"]


def test_chamada_de_dados_nao_passa_pelo_cache():
    assert not estaticos.servir(RotaFalsa("https://portal/api/calcular", tipo="xhr"))


def test_erro_do_portal_nao_fica_guardado():
    estaticos.servir(RotaFalsa("https://portal/main.js", status=500))
    nova = RotaFalsa("https://portal/main.js")
    estaticos.servir(nova)
    assert nova.buscas == 1
