import pytest
from playwright.sync_api import sync_playwright

from app.robos.pan.robo import _esperar_tela_inicial


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


def test_tela_inicial_fecha_os_cookies_e_espera_o_cpf(pagina):
    pagina.set_content(
        """
        <button id="onetrust-reject-all-handler">Rejeitar cookies não necessários</button>
        <div id="cpf" hidden><input placeholder="000.000.000-00"></div>
        <script>
          document.querySelector("#onetrust-reject-all-handler").onclick = () => {
            document.querySelector("#onetrust-reject-all-handler").remove();
            document.querySelector("#cpf").hidden = false;
          };
        </script>
        """
    )

    _esperar_tela_inicial(pagina, espera_s=3)

    assert pagina.locator("input[placeholder='000.000.000-00']").is_visible()
