import pytest
from playwright.sync_api import sync_playwright

from app.robos.bradesco.formulario import abrir_nova_proposta
from app.robos.modelos import PortalIndisponivel


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


def test_espera_nova_proposta_habilitar(pagina):
    pagina.set_content(
        """
        <button id="nova" disabled>Nova proposta</button>
        <input formcontrolname="numeroDocumento" hidden>
        <script>
          setTimeout(() => {
            const botao = document.querySelector("#nova");
            botao.disabled = false;
            botao.onclick = () => {
              document.querySelector("[formcontrolname=numeroDocumento]").hidden = false;
            };
          }, 2500);
        </script>
        """
    )

    abrir_nova_proposta(pagina, espera_s=3)

    pagina.locator("[formcontrolname=numeroDocumento]").wait_for(state="visible")


def test_nova_proposta_cinza_nao_vira_timeout_de_clique(pagina):
    pagina.set_content('<button disabled>Nova proposta</button>')

    with pytest.raises(PortalIndisponivel, match="Nova proposta"):
        abrir_nova_proposta(pagina, espera_s=0.8)
