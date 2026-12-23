import pytest
from playwright.sync_api import sync_playwright

from app.robos.c6.robo import abrir_nova_proposta
from app.robos.modelos import PortalIndisponivel

PAINEL_VAZIO = "<h1>Propostas</h1>"
PAINEL_COM_BOTAO = """
<h1>Propostas</h1>
<button>CRIAR UMA NOVA PROPOSTA</button>
<script>
  document.querySelector("button").onclick = () => { window.__abriu = true; };
</script>
"""


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


def test_recarrega_o_painel_quando_o_botao_de_nova_proposta_nao_aparece(pagina):
    visitas = {"n": 0}

    def atender(rota):
        visitas["n"] += 1
        corpo = PAINEL_COM_BOTAO if visitas["n"] > 1 else PAINEL_VAZIO
        rota.fulfill(status=200, content_type="text/html", body=corpo)

    pagina.route("https://c6.local/**", atender)
    pagina.goto("https://c6.local/shopkeeper-panel")

    abrir_nova_proposta(pagina, espera_ms=600)

    assert pagina.evaluate("window.__abriu") is True
    assert visitas["n"] >= 2


def test_painel_sem_botao_depois_do_reload_e_instabilidade(pagina):
    pagina.route(
        "https://c6.local/**",
        lambda rota: rota.fulfill(status=200, content_type="text/html", body=PAINEL_VAZIO),
    )
    pagina.goto("https://c6.local/shopkeeper-panel")

    with pytest.raises(PortalIndisponivel, match="nova proposta"):
        abrir_nova_proposta(pagina, espera_ms=400)


PRE_ANALISE = """
<input formcontrolname="numeroDocumento">
"""


def test_abre_a_pre_analise_quando_o_painel_nao_mostra_o_botao(pagina):
    def atender(rota):
        if "/pre-analysis" in rota.request.url:
            rota.fulfill(status=200, content_type="text/html", body=PRE_ANALISE)
            return
        rota.fulfill(status=200, content_type="text/html", body=PAINEL_VAZIO)

    pagina.route("https://c6.local/**", atender)
    pagina.goto("https://c6.local/originacaolojista/shopkeeper-panel")

    abrir_nova_proposta(pagina, espera_ms=400)

    assert pagina.locator("[formcontrolname=numeroDocumento]").is_visible()


def test_repete_o_clique_quando_o_botao_de_nova_proposta_nao_responde(pagina):
    visitas = {"n": 0}

    def atender(rota):
        visitas["n"] += 1
        capa = '<div style="position:fixed;inset:0;background:#0008"></div>' if visitas["n"] == 1 else ""
        rota.fulfill(
            status=200,
            content_type="text/html",
            body=f"""
            <button id="nova">CRIAR UMA NOVA PROPOSTA</button>
            {capa}
            <script>
              document.querySelector("#nova").onclick = () => {{ window.__abriu = true; }};
            </script>
            """,
        )

    pagina.route("https://c6.local/**", atender)
    pagina.goto("https://c6.local/originacaolojista/shopkeeper-panel")
    pagina.set_default_timeout(400)

    abrir_nova_proposta(pagina, espera_ms=2_000)

    assert pagina.evaluate("window.__abriu") is True
    assert visitas["n"] >= 2


