import json

import pytest
from playwright.sync_api import sync_playwright

from app.robos.safra.ajuste import ajustar_para_verde
from app.robos.safra.regua import cor_da_regua

CINZA = {
    "condicoesFarol": [
        {
            "prazo": 60,
            "condicoes": [
                {"farol": 1, "entradaMinima": 13690.0, "entradaMaxima": 42387.34},
                {"farol": 3, "entradaMinima": 42387.35, "entradaMaxima": 89643.67},
                {"farol": 4, "entradaMinima": 89643.68, "entradaMaxima": 131900.0},
            ],
        }
    ],
    "executarCalculoPricingResponse": [{"prazo": 60, "fluxo": [{"valor": 4195.31}]}],
    "simulacaoFinanciamento": {"detalhes": {"valores": {"valorEntrada": 15000.0, "valorParcela": 4195.31}}},
}
VERDE = {
    **CINZA,
    "executarCalculoPricingResponse": [{"prazo": 60, "fluxo": [{"valor": 3135.00}]}],
    "simulacaoFinanciamento": {"detalhes": {"valores": {"valorEntrada": 42387.35, "valorParcela": 3135.00}}},
}

def _tela(entrada_inicial: str = "1500000") -> str:
    return f"""
<input id="valor-entrada">
<button type="button" id="acao">AVANÇAR</button>
<p id="parcela">PARCELAS DE: R$ 4.195,31</p>
<script>
  const entrada = document.querySelector("#valor-entrada");
  const acao = document.querySelector("#acao");
  const parcela = document.querySelector("#parcela");
  const inicial = {entrada_inicial};
  let cents = inicial;
  const formatar = () => "R$ " + (cents / 100).toLocaleString("pt-BR", {{minimumFractionDigits: 2}});
  const pintar = () => {{
    entrada.value = formatar();
    if (cents !== inicial) {{
      acao.textContent = "RECALCULAR";
      parcela.hidden = true;
    }}
  }};
  pintar();
  entrada.addEventListener("input", () => {{
    const digitos = (entrada.value || "").replace(/\\D/g, "");
    cents = digitos ? Number(digitos) : 0;
    pintar();
  }});
  entrada.addEventListener("keydown", (e) => {{
    if (e.key >= "0" && e.key <= "9") {{
      e.preventDefault();
      cents = cents * 10 + Number(e.key);
      pintar();
    }}
    if (e.key === "Backspace") {{
      e.preventDefault();
      cents = Math.floor(cents / 10);
      pintar();
    }}
  }});
  acao.addEventListener("click", async () => {{
    if (acao.textContent !== "RECALCULAR") {{
      window.__avancou = true;
      return;
    }}
    window.__recalculou = formatar();
    parcela.hidden = false;
    parcela.textContent = "PARCELAS DE: R$ 3.135,00";
    acao.textContent = "AVANÇAR";
    await fetch("https://financeira.safra.com.br/apl-bff-captura-veiculos-pf-scd/simulacao/ProcessamentoFarolTurbo", {{ method: "POST" }});
  }});
</script>
"""


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        yield pagina
        navegador.close()


def test_regua_cinza_sobe_a_entrada_e_recalcula(pagina):
    pagina.route(
        "**/simulacao/ProcessamentoFarolTurbo",
        lambda rota: rota.fulfill(status=200, content_type="application/json", body=json.dumps(VERDE)),
    )
    pagina.set_content(_tela())
    dados = ajustar_para_verde(pagina, CINZA, espera_ms=5_000)
    assert "42.387,35" in pagina.locator("#valor-entrada").input_value()
    assert pagina.evaluate("window.__recalculou")
    assert pagina.evaluate("window.__avancou || false") is False
    assert dados["simulacaoFinanciamento"]["detalhes"]["valores"]["valorEntrada"] == 42387.35
    assert cor_da_regua(dados) == "verde"


def test_regua_verde_nao_mexe_na_entrada(pagina):
    pagina.set_content(_tela("5000000"))
    dados = ajustar_para_verde(pagina, {**CINZA, "simulacaoFinanciamento": {"detalhes": {"valores": {"valorEntrada": 50000.0}}}}, espera_ms=500)
    assert pagina.locator("#valor-entrada").input_value() == "R$ 50.000,00"
    assert pagina.evaluate("window.__recalculou || null") is None
    assert pagina.get_by_role("button", name="AVANÇAR").is_visible()
