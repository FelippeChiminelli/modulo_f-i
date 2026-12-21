import pytest
from playwright.sync_api import sync_playwright

from app.robos.carbank.formulario import _digitar_livre


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


def test_nome_com_acento_e_digitado(pagina):
    pagina.set_content('<input id="nome">')
    campo = pagina.locator("#nome")

    _digitar_livre(campo, "José Antônio", "Nome")

    assert campo.input_value() == "José Antônio"
