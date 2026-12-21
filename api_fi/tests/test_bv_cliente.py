import pytest
from playwright.sync_api import sync_playwright

from app.robos.bv.cliente import ESPERA_PRE_ANALISE_S, aguardar_pre_analise
from app.robos.bv.leitura import recusa_na_tela
from app.robos.modelos import ErroRobo, PortalIndisponivel

FICHA_RECUSADA = """
Cliente
CPF recusado
Crédito não aprovado, tente com outro documento.
CPF/CNPJ
"""

FICHA_NORMAL = """
Cliente
CPF/CNPJ
Veículo
Placa
Valor do veículo
Simular
"""


def test_le_a_recusa_escrita_na_ficha():
    assert recusa_na_tela(FICHA_RECUSADA) == "CPF recusado. Crédito não aprovado, tente com outro documento."


def test_ficha_sem_recusa_nao_inventa_motivo():
    assert recusa_na_tela(FICHA_NORMAL) is None


def test_pre_analise_espera_pelo_menos_um_minuto_e_meio():
    assert ESPERA_PRE_ANALISE_S >= 90


def _digitar(campo, texto):
    campo.fill(texto)


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


def test_preenche_nascimento_quando_o_campo_aparece_depois(pagina):
    pagina.set_content(
        """
        <label>CPF/CNPJ <input formcontrolname="documentNumber" value="000"></label>
        <div id="nascimento"></div>
        <input formcontrolname="licensePlate" disabled>
        <script>
          setTimeout(() => {
            document.querySelector("#nascimento").innerHTML =
              '<mat-form-field>Data de nascimento <input></mat-form-field>';
            document.querySelector("#nascimento input").addEventListener("input", (evento) => {
              if (evento.target.value.replace(/\\D/g, "").length === 8) {
                document.querySelector("[formcontrolname=licensePlate]").disabled = false;
              }
            });
          }, 400);
        </script>
        """
    )

    assert aguardar_pre_analise(pagina, "1990-01-31", _digitar, espera_s=3) is None
    assert pagina.locator("[formcontrolname=licensePlate]").is_enabled()
    assert pagina.locator("#nascimento input").input_value() == "31011990"


def test_recusa_na_ficha_nao_espera_a_placa(pagina):
    pagina.set_content(
        """
        <p>CPF recusado</p>
        <p>Crédito não aprovado, tente com outro documento.</p>
        <input formcontrolname="licensePlate" disabled>
        """
    )

    recusa = aguardar_pre_analise(pagina, "1990-01-31", _digitar, espera_s=3)
    assert recusa == "CPF recusado. Crédito não aprovado, tente com outro documento."


def test_placa_bloqueada_sem_motivo_continua_instabilidade(pagina):
    pagina.set_content('<input formcontrolname="licensePlate" disabled>')

    with pytest.raises(PortalIndisponivel, match="não liberou o veículo"):
        aguardar_pre_analise(pagina, "1990-01-31", _digitar, espera_s=1)


def test_reconsulta_o_cpf_quando_a_placa_continua_bloqueada(pagina):
    pagina.set_content(
        """
        <input formcontrolname="documentNumber" value="39053344705">
        <input formcontrolname="licensePlate" disabled>
        <script>
          const cpf = document.querySelector("[formcontrolname=documentNumber]");
          cpf.addEventListener("blur", () => {
            document.querySelector("[formcontrolname=licensePlate]").disabled = false;
          });
        </script>
        """
    )

    assert aguardar_pre_analise(pagina, "1990-01-31", _digitar, espera_s=3) is None
    assert pagina.locator("[formcontrolname=licensePlate]").is_enabled()


def test_nascimento_em_branco_continua_erro_de_dado(pagina):
    pagina.set_content(
        """
        <mat-form-field>Data de nascimento <input></mat-form-field>
        <input formcontrolname="licensePlate" disabled>
        """
    )

    with pytest.raises(ErroRobo, match="data de nascimento"):
        aguardar_pre_analise(pagina, None, _digitar, espera_s=1)
