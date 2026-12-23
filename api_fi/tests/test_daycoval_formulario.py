import pytest
from playwright.sync_api import sync_playwright

from app.robos.daycoval.formulario import _chips

TELA = """
<button type="button" id="abrir">Operação</button>
<div id="chips" hidden>
  <div class="el-chips-item-content">Pessoa Física</div>
  <div class="el-chips-item-content">Financiamento</div>
  <div class="el-chips-item-content">Leves</div>
</div>
<script>
  document.querySelector("#abrir").onclick = () => {
    document.querySelector("#chips").hidden = false;
  };
  for (const chip of document.querySelectorAll(".el-chips-item-content")) {
    chip.onclick = () => { chip.dataset.marcado = "1"; };
  }
</script>
"""


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(1_500)
        yield pagina
        navegador.close()


def test_abre_operacao_antes_de_marcar_os_chips(pagina):
    pagina.set_content(TELA)

    _chips(pagina)

    marcados = pagina.locator(".el-chips-item-content[data-marcado='1']")
    assert marcados.count() == 3
