from decimal import Decimal

import pytest
from playwright.sync_api import sync_playwright

from app.robos.creditas.formulario import _condicoes
from app.robos.modelos import PedidoSimulacao

TELA_RECUSA = """
<h1>Não é possível continuar.</h1>
<p>CPF não alcançou os requisitos para o financiamento.</p>
"""


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


def test_recusa_na_simulacao_nao_espera_o_campo_de_entrada(pagina):
    pagina.set_content(TELA_RECUSA)
    pedido = PedidoSimulacao(cpf="39053344705", placa="ABC1D23", valor_veiculo=Decimal("80900"))

    texto = _condicoes(pagina, pedido, "BMW 320i")

    assert "não alcançou os requisitos" in texto.casefold()
