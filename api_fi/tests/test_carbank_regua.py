import json
from decimal import Decimal

import pytest
from playwright.sync_api import sync_playwright

from app.robos.carbank.ajuste import ajustar_para_laranja
from app.robos.carbank.regua import entrada_da_faixa_laranja, faixa_da_regua, percentual_da_faixa_laranja

CINZA = {
    "FlagPreAprovado": False,
    "Regua": {"ValorBaixaProbabilidade": 50, "ValorSujeitoAprovacao": 50, "ValorCreditoPreAprovado": 0},
    "ValorPrincipal": 110000,
    "ValorEntrada": 33000,
    "PercentualEntrada": 30,
}
LARANJA = {**CINZA, "ValorEntrada": 66000, "PercentualEntrada": 60}
AZUL = {
    **CINZA,
    "ValorEntrada": 66000,
    "PercentualEntrada": 60,
    "Regua": {"ValorBaixaProbabilidade": 20, "ValorSujeitoAprovacao": 30, "ValorCreditoPreAprovado": 50},
}


def test_faixa_cinza_pede_o_primeiro_ponto_da_laranja():
    assert faixa_da_regua(CINZA) == "baixa"
    assert percentual_da_faixa_laranja(CINZA) == Decimal("51")
    assert entrada_da_faixa_laranja(CINZA) == Decimal("56100.00")


def test_faixa_laranja_ou_azul_nao_pede_ajuste():
    assert faixa_da_regua(LARANJA) == "sujeito"
    assert percentual_da_faixa_laranja(LARANJA) is None
    assert faixa_da_regua(AZUL) == "pre_aprovado"
    assert percentual_da_faixa_laranja(AZUL) is None
    assert percentual_da_faixa_laranja({**LARANJA, "FlagPreAprovado": True}) is None


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


# No portal, mexer na régua só atualiza a entrada. O recálculo sai no Calcular e
# não devolve de novo o POST /api/v1/simulacao.
TELA_REGUA = """
<input id="PercentualEntrada" value="30,00%">
<input id="ValorEntrada" value="33.000,00">
<app-regua-pre-analise>
  <input class="custom-range" type="range" min="0" max="100" value="30">
</app-regua-pre-analise>
<button type="submit">Calcular</button>
<div class="oferta-box"><span id="parcela">48x R$ 3.000,00</span> <span>+ prazos</span></div>
<script>
  const slider = document.querySelector("input.custom-range");
  const percentual = document.querySelector("#PercentualEntrada");
  const entrada = document.querySelector("#ValorEntrada");
  const oferta = document.querySelector(".oferta-box");
  slider.addEventListener("input", () => {
    percentual.value = slider.value + ",00%";
    entrada.value = (110000 * Number(slider.value) / 100).toLocaleString("pt-BR", {minimumFractionDigits: 2});
    oferta.hidden = true;
    window.__recalculou = null;
  });
  document.querySelector("button").addEventListener("click", async () => {
    window.__recalculou = slider.value;
    document.querySelector("#parcela").textContent = "48x R$ 2.100,00";
    oferta.hidden = false;
    await fetch("https://digital.bancovw.com.br/WsFrontEndSystemApi/api/calculo/novo/pmt", { method: "POST" });
  });
</script>
"""


def test_regua_cinza_move_o_slider_para_a_laranja(pagina):
    pagina.route(
        "**/api/calculo/novo/pmt",
        lambda rota: rota.fulfill(status=200, content_type="application/json", body=json.dumps([{"ValorPMT": 2100}])),
    )
    pagina.set_content(TELA_REGUA)
    dados = ajustar_para_laranja(pagina, CINZA, espera_ms=3_000)
    assert pagina.locator("input.custom-range").input_value() == "51"
    assert pagina.evaluate("window.__recalculou") == "51"
    assert dados["ValorEntrada"] == 56100
    assert dados["PercentualEntrada"] == 51
    assert faixa_da_regua(dados) == "sujeito"


def test_regua_laranja_nao_mexe_no_slider(pagina):
    pagina.set_content(TELA_REGUA.replace('value="30"', 'value="60"'))
    dados = ajustar_para_laranja(pagina, LARANJA, espera_ms=500)
    assert pagina.locator("input.custom-range").input_value() == "60"
    assert pagina.evaluate("window.__recalculou || null") is None
    assert dados is LARANJA
