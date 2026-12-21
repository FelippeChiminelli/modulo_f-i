import pytest
from playwright.sync_api import sync_playwright

from app.robos.santander.modal import abrir_financiamento


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


MODAL = """
<div id="showcase-modal">
  <app-showcase-card>
    <mat-card-title>Financiamento</mat-card-title>
  </app-showcase-card>
  <button class="action-button">Continuar</button>
</div>
<script>
  let cliques = 0;
  document.querySelector("app-showcase-card").onclick = () => {
    document.querySelector("app-showcase-card").dataset.ok = "1";
  };
  document.querySelector(".action-button").onclick = () => {
    cliques += 1;
    if (cliques >= 2 && document.querySelector("app-showcase-card").dataset.ok) {
      location.href = "/proposal/step-personal";
    }
  };
</script>
"""


def test_repete_continuar_quando_o_modal_de_tipo_permanece(pagina):
    pagina.route(
        "https://santander.test/**",
        lambda rota: rota.fulfill(
            status=200,
            content_type="text/html",
            body="<p>Financiamento</p>" if "step-personal" in rota.request.url else MODAL,
        ),
    )
    pagina.goto("https://santander.test/showcase")

    abrir_financiamento(pagina)

    assert "proposal/step-personal" in pagina.url
    assert pagina.locator("#showcase-modal").count() == 0
