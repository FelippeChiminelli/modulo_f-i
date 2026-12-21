import pytest
from playwright.sync_api import sync_playwright

from app.robos.santander.formulario import abrir_busca_placa


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


def test_repete_a_busca_por_placa_quando_o_campo_nao_abre(pagina):
    pagina.set_content(
        """
        <p id="busca">Busca por placa</p>
        <div id="campo" hidden><input formcontrolname="searchPlate"></div>
        <script>
          let cliques = 0;
          document.querySelector("#busca").onclick = () => {
            cliques += 1;
            if (cliques >= 2) document.querySelector("#campo").hidden = false;
          };
        </script>
        """
    )

    abrir_busca_placa(pagina)

    assert pagina.locator("[formcontrolname='searchPlate']").is_visible()
