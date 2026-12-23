import pytest
from playwright.sync_api import sync_playwright

from app.robos.bv.robo import _digitar_e_sair


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


def test_limpa_a_placa_antes_de_digitar(pagina):
    pagina.set_content('<input formcontrolname="licensePlate" value="XXX0000">')
    campo = pagina.locator("[formcontrolname=licensePlate]")

    _digitar_e_sair(campo, "ABC1D23")

    assert campo.input_value().replace("-", "").upper() == "ABC1D23"
