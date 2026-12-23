import pytest
from playwright.sync_api import sync_playwright

from app.robos.bradesco.formulario import _dialogo_de_versoes, _escolher_versao
from app.robos.modelos import VersaoAmbigua

VERSAO = "FIAT - SIENA COM EL 1.0 8V A/G. 4P (IMP) - 2015"
OUTRA = "FIAT - SIENA EL 1.0 8V A/G. 4P (IMP) - 2015"


def _dialogo(ident: str, z: int) -> str:
    return f"""
    <mat-dialog-container id="{ident}" style="position:fixed;inset:80px;z-index:{z};background:#fff;">
      <mat-radio-button><label><input type="radio" name="{ident}">{VERSAO}</label></mat-radio-button>
      <mat-radio-button><label><input type="radio" name="{ident}">{OUTRA}</label></mat-radio-button>
      <button type="button" onclick="this.closest('mat-dialog-container').remove()">Confirmar</button>
    </mat-dialog-container>
    """


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


def test_escolhe_a_versao_no_dialogo_de_cima(pagina):
    pagina.set_content(_dialogo("fundo", 1) + _dialogo("topo", 2))
    _escolher_versao(pagina, VERSAO)
    assert pagina.locator("mat-dialog-container").count() == 0


def test_sem_versao_pede_escolha_quando_ha_mais_de_uma(pagina):
    pagina.set_content(_dialogo("unico", 1))
    with pytest.raises(VersaoAmbigua):
        _escolher_versao(pagina, None)


DIALOGO_SEM_MAT_RADIO = f"""
<div role="dialog" style="position:fixed;inset:80px;background:#fff;">
  <p>Foram encontradas diferentes versões para a placa que você digitou.</p>
  <p>Por favor, selecione a versão que deseja utilizar para essa simulação.</p>
  <label><input type="radio" name="versao">{VERSAO}</label>
  <label><input type="radio" name="versao">{OUTRA}</label>
  <button type="button" onclick="this.closest('[role=dialog]').remove()">Confirmar</button>
</div>
"""


def test_reconhece_o_pedido_de_versao_pelo_texto_do_modal(pagina):
    pagina.set_content(DIALOGO_SEM_MAT_RADIO)

    assert _dialogo_de_versoes(pagina) is not None
    _escolher_versao(pagina, VERSAO)
    assert pagina.locator("[role=dialog]").count() == 0

