import pytest
from playwright.sync_api import sync_playwright

from app.robos.carbank.formulario import _digitar_livre, _sem_acento


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


def test_nome_com_acento_e_digitado(pagina):
    pagina.set_content('<input id="nome">')
    campo = pagina.locator("#nome")

    _digitar_livre(campo, "José Antônio", "Nome")

    assert campo.input_value() == "José Antônio"


def test_sem_acento_troca_cedilha_e_til_pela_letra_base():
    assert _sem_acento("José Gonçalves") == "Jose Goncalves"
    assert _sem_acento("João Antônio") == "Joao Antonio"
    assert len(_sem_acento("José Gonçalves")) == len("José Gonçalves")


def test_nome_normalizado_passa_quando_o_portal_descarta_cedilha(pagina):
    pagina.set_content(
        """
        <input id="nome">
        <script>
          const campo = document.querySelector("#nome");
          campo.addEventListener("input", () => {
            campo.value = campo.value.replace(/[çÇ]/g, "");
          });
        </script>
        """
    )
    campo = pagina.locator("#nome")

    _digitar_livre(campo, _sem_acento("Ana Gonçalves"), "Nome")

    assert campo.input_value() == "Ana Goncalves"


def test_nome_completa_pelo_campo_quando_a_tecla_perde_um_caractere(pagina):
    pagina.set_content(
        """
        <input id="nome">
        <script>
          const campo = document.querySelector("#nome");
          campo.addEventListener("keydown", (evento) => {
            if (campo.value.length >= 6) evento.preventDefault();
          });
        </script>
        """
    )
    campo = pagina.locator("#nome")

    _digitar_livre(campo, "NOME TESTE 123", "Nome")

    assert campo.input_value() == "NOME TESTE 123"
