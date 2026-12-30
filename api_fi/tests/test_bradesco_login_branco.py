import pytest
from playwright.sync_api import sync_playwright

from app.robos.bradesco.robo import _abrir_login
from app.robos.modelos import PortalIndisponivel

LOGIN = """
<input formcontrolname="username">
<input formcontrolname="password">
<button>Entrar</button>
"""
BRANCO = "<html><body></body></html>"


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


def test_login_em_pagina_branca_recarrega_e_acha_o_entrar(pagina):
    visitas = {"n": 0}

    def atender(rota):
        visitas["n"] += 1
        corpo = LOGIN if visitas["n"] > 1 else BRANCO
        rota.fulfill(status=200, content_type="text/html", body=corpo)

    pagina.route("https://turbo.bradesco/**", atender)

    _abrir_login(pagina, espera_ms=1_500, espera_branco_s=0.3)

    assert pagina.get_by_role("button", name="Entrar").is_visible()
    assert visitas["n"] >= 2


def test_login_ainda_branco_depois_do_reload_e_portal_fora(pagina):
    pagina.route(
        "https://turbo.bradesco/**",
        lambda rota: rota.fulfill(status=200, content_type="text/html", body=BRANCO),
    )

    with pytest.raises(PortalIndisponivel, match="não abriu"):
        _abrir_login(pagina, espera_ms=800, espera_branco_s=0.2)
