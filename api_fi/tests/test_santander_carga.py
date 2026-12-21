import pytest
from playwright.sync_api import sync_playwright

from app.robos.modelos import PortalIndisponivel
from app.robos.santander.formulario import esperar_analise_do_cliente


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


def test_aguarda_a_analise_do_cliente_terminar(pagina):
    pagina.set_content(
        """
        <p id="carga">Por favor, aguarde...<br>Analisando os dados do cliente 2/5</p>
        <script>
          setTimeout(() => { document.querySelector("#carga").hidden = true; }, 800);
        </script>
        """
    )

    esperar_analise_do_cliente(pagina, espera_ms=5_000)

    assert pagina.locator("#carga").is_hidden()


def test_analise_que_nao_termina_continua_instabilidade(pagina):
    pagina.set_content("<p>Por favor, aguarde...<br>Analisando os dados do cliente 2/5</p>")

    with pytest.raises(PortalIndisponivel, match="analisando os dados do cliente"):
        esperar_analise_do_cliente(pagina, espera_ms=800)
