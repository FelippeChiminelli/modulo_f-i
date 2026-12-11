from types import SimpleNamespace

import pytest

from app.robos import estaticos


class RotaFalsa:
    def __init__(self, url: str, tipo: str = "script", status: int = 200, corpo: bytes = b"js"):
        self.request = SimpleNamespace(url=url, resource_type=tipo, method="GET", headers={"accept": "*/*"})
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


@pytest.mark.parametrize(
    "url",
    [
        "https://www.google.com/recaptcha/enterprise.js?render=abc",
        "https://www.gstatic.com/recaptcha/releases/xyz/recaptcha__pt_br.js",
    ],
)
def test_script_do_captcha_nao_passa_pelo_cache(url):
    rota = RotaFalsa(url)
    assert not estaticos.servir(rota)
    assert rota.buscas == 0


class ClienteDireto:
    def __init__(self, status: int = 200, falha: bool = False):
        self.status, self.falha, self.pedidos = status, falha, []

    def get(self, url, **kwargs):
        self.pedidos.append(url)
        if self.falha:
            raise estaticos.ErroPlaywright("net::ERR_CONNECTION_RESET")
        return SimpleNamespace(status=self.status, headers={"content-type": "text/javascript"}, body=lambda: b"direto")


def test_arquivo_fixo_vem_direto_sem_passar_pelo_tunel():
    rota, direto = RotaFalsa("https://portal/main.js"), ClienteDireto()
    assert estaticos.servir(rota, direto)
    assert (rota.buscas, direto.pedidos, rota.entregue["body"]) == (0, ["https://portal/main.js"], b"direto")


@pytest.mark.parametrize("direto", [ClienteDireto(status=403), ClienteDireto(falha=True)])
def test_portal_que_recusa_o_servidor_entrega_pelo_tunel(direto):
    rota = RotaFalsa("https://portal/main.js")
    assert estaticos.servir(rota, direto)
    assert (rota.buscas, rota.entregue["body"]) == (1, b"js")


def test_erro_do_portal_nao_fica_guardado():
    estaticos.servir(RotaFalsa("https://portal/main.js", status=500))
    nova = RotaFalsa("https://portal/main.js")
    estaticos.servir(nova)
    assert nova.buscas == 1
