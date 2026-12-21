import pytest
from playwright.sync_api import sync_playwright

from app.robos.modelos import ErroRobo
from app.robos.omni.formulario import _informar_telefone

TELA_CONTATO = """
<input formcontrolname="telephone">
<input placeholder="Data de nascimento">
<button disabled>Continuar</button>
<script>
  const telefone = document.querySelector("[formcontrolname=telephone]");
  const nascimento = document.querySelector("[placeholder='Data de nascimento']");
  const botao = document.querySelector("button");
  const atualizar = () => {
    const tel = telefone.value.replace(/\\D/g, "");
    const nasc = nascimento.value.replace(/\\D/g, "");
    botao.disabled = !(tel.length === 11 && nasc.length === 8);
  };
  telefone.addEventListener("input", atualizar);
  nascimento.addEventListener("input", atualizar);
  botao.addEventListener("click", () => { location.href = "/dados-veiculo"; });
</script>
"""


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(10_000)
        pagina.route(
            "https://omni.local/**",
            lambda rota: rota.fulfill(
                status=200,
                content_type="text/html",
                body="<p>veiculo</p>" if "dados-veiculo" in rota.request.url else TELA_CONTATO,
            ),
        )
        yield pagina
        navegador.close()


def test_preenche_nascimento_antes_de_continuar(pagina):
    pagina.goto("https://omni.local/telefone")

    _informar_telefone(pagina, "47999999999", "1990-01-31")

    assert "dados-veiculo" in pagina.url


def test_sem_campo_de_nascimento_segue_so_com_o_celular(pagina):
    pagina.unroute("https://omni.local/**")
    pagina.route(
        "https://omni.local/**",
        lambda rota: rota.fulfill(
            status=200,
            content_type="text/html",
            body="<p>veiculo</p>"
            if "dados-veiculo" in rota.request.url
            else """
            <input formcontrolname="telephone">
            <button disabled>Continuar</button>
            <script>
              const telefone = document.querySelector("[formcontrolname=telephone]");
              const botao = document.querySelector("button");
              telefone.addEventListener("input", () => {
                botao.disabled = telefone.value.replace(/\\D/g, "").length !== 11;
              });
              botao.addEventListener("click", () => { location.href = "/dados-veiculo"; });
            </script>
            """,
        ),
    )
    pagina.goto("https://omni.local/telefone")

    _informar_telefone(pagina, "47999999999")

    assert "dados-veiculo" in pagina.url


def test_nascimento_obrigatorio_sem_data_e_erro_de_dado(pagina):
    pagina.goto("https://omni.local/telefone")

    with pytest.raises(ErroRobo, match="data de nascimento"):
        _informar_telefone(pagina, "47999999999")
