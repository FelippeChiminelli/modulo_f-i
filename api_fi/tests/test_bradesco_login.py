import pytest
from playwright.sync_api import sync_playwright

from app.robos.bradesco.robo import _clicar_entrar, cpf_do_parceiro
from app.robos.modelos import CadastroLoja, PortalIndisponivel


def test_cpf_do_parceiro_aceita_mascara_e_completa_zero_a_esquerda():
    assert cpf_do_parceiro("390.533.447-05") == "39053344705"
    assert cpf_do_parceiro("9053344705") == "09053344705"


def test_usuario_que_nao_e_cpf_pede_correcao_da_credencial():
    with pytest.raises(CadastroLoja, match="não é um CPF"):
        cpf_do_parceiro("v12345.67890")


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


def test_entrar_espera_o_botao_habilitar(pagina):
    pagina.set_content(
        """
        <button disabled>Entrar</button>
        <script>
          setTimeout(() => {
            const botao = document.querySelector("button");
            botao.disabled = false;
            botao.onclick = () => { window.__entrou = true; };
          }, 400);
        </script>
        """
    )
    _clicar_entrar(pagina)
    assert pagina.evaluate("window.__entrou") is True


def test_entrar_desabilitado_nao_vira_timeout_de_clique(pagina):
    pagina.set_content("<button disabled>Entrar</button>")
    with pytest.raises(PortalIndisponivel, match="Entrar"):
        _clicar_entrar(pagina, espera_ms=800)
