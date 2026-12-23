import pytest
from playwright.sync_api import sync_playwright

from app.robos.pan.proposta import ler_detalhes_da_proposta

TELA = """
<button type="button" id="abrir">Visualizar proposta</button>
<button type="button" id="prosseguir" hidden>Prosseguir</button>
<section id="proposta" hidden>
  <p>Vencimento da 1º parcela: 21/01/2027</p>
  <a href="#" id="despesas">Despesas e tarifas</a>
  <div id="custos" hidden>
    <p>Juros a.m. 2,15%</p>
    <p>CET a.m. 2,59%</p>
    <p>IOF R$ 1.116,48</p>
    <p>Retorno R$ 1.286,15</p>
    <p>Total financiado R$ 38.947,79</p>
  </div>
  <p>Retorno PAN</p>
  <p>R0</p>
  <p>R1</p>
  <p>R2</p>
  <p>R3</p>
  <p>Tabela</p>
  <p>Carência</p>
  <input type="range" name="range-input" min="0" max="3" value="3">
  <input id="table-value" value="LOJAS PREMIUM|PADRAO LEVES">
  <button type="button" id="voltar">Voltar</button>
</section>
<script>
  document.querySelector("#abrir").addEventListener("click", () => {
    document.querySelector("#proposta").hidden = false;
    document.querySelector("#prosseguir").hidden = false;
  });
  document.querySelector("#despesas").addEventListener("click", (e) => {
    e.preventDefault();
    document.querySelector("#custos").hidden = false;
  });
  document.querySelector("#prosseguir").addEventListener("click", () => {
    window.__contratou = true;
  });
</script>
"""


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


def test_abre_a_proposta_e_le_as_despesas_sem_contratar(pagina):
    pagina.set_content(TELA)

    texto = ler_detalhes_da_proposta(pagina)

    assert "Juros a.m. 2,15%" in texto
    assert "IOF R$ 1.116,48" in texto
    assert "Retorno PAN R3" in texto
    assert "Tabela LOJAS PREMIUM|PADRAO LEVES" in texto
    assert pagina.evaluate("window.__contratou || false") is False


def test_espera_o_esqueleto_e_abre_os_detalhes(pagina):
    pagina.set_content(
        """
        <button type="button" id="abrir">Visualizar proposta</button>
        <div id="esqueleto">carregando</div>
        <section id="proposta" hidden>
          <a href="#" id="despesas">Despesas e tarifas</a>
          <div id="custos" hidden><p>Juros a.m. 2,15%</p></div>
        </section>
        <script>
          document.querySelector("#abrir").addEventListener("click", () => {
            if (document.querySelector("#esqueleto")) return;
            document.querySelector("#proposta").hidden = false;
          });
          setTimeout(() => document.querySelector("#esqueleto")?.remove(), 600);
          document.querySelector("#despesas").addEventListener("click", (e) => {
            e.preventDefault();
            document.querySelector("#custos").hidden = false;
          });
        </script>
        """
    )

    texto = ler_detalhes_da_proposta(pagina)

    assert "Juros a.m. 2,15%" in texto


DETALHES_OK = """
<p>Detalhes da proposta</p>
<a href="#" id="despesas">Despesas e tarifas</a>
<div id="custos" hidden><p>Juros a.m. 2,15%</p></div>
<script>
  document.querySelector("#despesas").addEventListener("click", (e) => {
    e.preventDefault();
    document.querySelector("#custos").hidden = false;
  });
</script>
"""

ESQUELETO = """
<p>Detalhes da proposta</p>
<div id="esqueleto">carregando</div>
"""

OFERTAS = """
<button type="button" id="abrir">Visualizar proposta</button>
<script>
  document.querySelector("#abrir").onclick = () => { location.href = "/proposta"; };
</script>
"""


def test_recarrega_quando_os_detalhes_ficam_no_esqueleto(pagina, monkeypatch):
    monkeypatch.setattr("app.robos.pan.proposta.ESPERA_PROPOSTA_MS", 5_000)
    visitas = {"proposta": 0}

    def atender(rota):
        url = rota.request.url
        if url.rstrip("/").endswith("/proposta"):
            visitas["proposta"] += 1
            corpo = DETALHES_OK if visitas["proposta"] > 1 else ESQUELETO
        else:
            corpo = OFERTAS
        rota.fulfill(status=200, content_type="text/html", body=corpo)

    pagina.route("https://pan.test/**", atender)
    pagina.goto("https://pan.test/ofertas")

    texto = ler_detalhes_da_proposta(pagina)

    assert visitas["proposta"] >= 2
    assert "Juros a.m. 2,15%" in texto
    assert "Detalhes da proposta" in pagina.locator("body").inner_text()


def test_fecha_o_modal_premiada_antes_de_abrir_a_proposta(pagina):
    pagina.set_default_timeout(3_000)
    pagina.set_content(
        """
        <button type="button" id="continuar-card">Continuar</button>
        <button type="button" id="abrir">Visualizar proposta</button>
        <app-modal-pre-analysis id="promo" style="position:fixed;inset:0;z-index:10;background:#0008">
          <button type="button" class="pan-mahoe-modal__close">Fechar</button>
          <p>SUPER Premiada</p>
          <p>Entrada acima de 20% vale 290 pontos</p>
          <button type="button" class="pan-mahoe-button--continue">Continuar</button>
        </app-modal-pre-analysis>
        <section id="proposta" hidden>
          <a href="#" id="despesas">Despesas e tarifas</a>
          <div id="custos" hidden><p>Juros a.m. 2,15%</p></div>
        </section>
        <script>
          document.querySelector(".pan-mahoe-modal__close").onclick = () => {
            document.querySelector("#promo").remove();
          };
          document.querySelector(".pan-mahoe-button--continue").onclick = () => {
            document.querySelector("#promo").remove();
          };
          document.querySelector("#abrir").onclick = () => {
            if (document.querySelector("#promo")) return;
            document.querySelector("#proposta").hidden = false;
          };
          document.querySelector("#despesas").onclick = (e) => {
            e.preventDefault();
            document.querySelector("#custos").hidden = false;
          };
        </script>
        """
    )

    texto = ler_detalhes_da_proposta(pagina)

    assert pagina.locator("#promo").count() == 0
    assert "Juros a.m. 2,15%" in texto
