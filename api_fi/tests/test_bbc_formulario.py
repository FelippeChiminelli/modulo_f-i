import pytest
from playwright.sync_api import sync_playwright

from app.robos.bbc.formulario import recusa_na_simulacao

TELA_SEM_CONDICAO = """
<div class="MuiSnackbarContent-message">Rascunho da proposta criado com sucesso!</div>
<h2>Não há condições comerciais para essa proposta</h2>
<p>Não conseguimos oferecer condições para a sua oferta.</p>
"""

TELA_COM_PARCELAS = """
<div class="MuiSnackbarContent-message">Rascunho da proposta criado com sucesso!</div>
<h2>Condições comerciais</h2>
<p>48x de R$ 1.200,00</p>
"""


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


def test_sem_condicoes_comerciais_e_recusa_mesmo_com_toast_de_rascunho(pagina):
    pagina.set_content(TELA_SEM_CONDICAO)

    assert recusa_na_simulacao(pagina) == "Não há condições comerciais para essa proposta"


def test_toast_de_rascunho_sozinho_nao_e_recusa(pagina):
    pagina.set_content(TELA_COM_PARCELAS)

    assert recusa_na_simulacao(pagina) is None
