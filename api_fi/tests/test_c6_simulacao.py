from decimal import Decimal

import pytest
from playwright.sync_api import sync_playwright

from app.robos.c6 import formulario
from app.robos.modelos import PedidoSimulacao

TELA = """
<input formcontrolname="valorDoVeiculo" value="R$ 50.000,00">
<input formcontrolname="valorDeEntrada" value="">
<button type="button" id="simular">SIMULAR</button>
<div id="modal" hidden>
  <p>Confirmar UF de Licenciamento</p>
  <p>Tem certeza de que a UF de licenciamento selecionada está correta?</p>
  <button type="button" id="voltar">Voltar e corrigir</button>
  <button type="button" id="confirmar">Confirmar</button>
</div>
<button type="button" id="parcela" hidden>48x de R$ 1.200,00</button>
<script>
  document.querySelector("#simular").onclick = () => {
    document.querySelector("#modal").hidden = false;
  };
  document.querySelector("#confirmar").onclick = () => {
    document.querySelector("#modal").hidden = true;
    document.querySelector("#parcela").hidden = false;
    window.__confirmou_uf = true;
  };
  document.querySelector("#voltar").onclick = () => { window.__voltou_uf = true; };
</script>
"""


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


def test_confirma_a_uf_quando_o_c6_pede_depois_de_simular(pagina, monkeypatch):
    monkeypatch.setattr(formulario, "ESPERA_SIMULACAO_S", 3)
    pagina.set_content(TELA)
    pedido = PedidoSimulacao(cpf="00000000000", placa="ABC1D23", valor_veiculo=Decimal("50000"))

    assert formulario._simular(pagina, pedido) is None
    assert pagina.evaluate("window.__confirmou_uf") is True
    assert pagina.locator("#parcela").is_visible()
    assert pagina.evaluate("window.__voltou_uf") is None
