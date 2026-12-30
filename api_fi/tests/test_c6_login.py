import pytest
from playwright.sync_api import sync_playwright

from app.robos.c6.robo import _entrar, _esperar_painel
from app.robos.modelos import PortalIndisponivel

INICIO = """
<button id="submit-button">Iniciar</button>
"""
LOGIN = """
<input id="username">
<input id="password" type="password">
<button id="kc-login">Acessar</button>
<script>
  document.querySelector("#kc-login").onclick = () => {
    sessionStorage.setItem("usuario", document.querySelector("#username").value);
    sessionStorage.setItem("senha", document.querySelector("#password").value);
    location.href = "/originacaolojista/shopkeeper-panel";
  };
</script>
"""
PAINEL = """
<button>CRIAR UMA NOVA PROPOSTA</button>
"""
CARREGANDO = "<p>Carregando, Aguarde...</p>"


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(2_000)
        yield pagina
        navegador.close()


def test_login_ja_aberto_preenche_sem_clicar_em_iniciar(pagina):
    def atender(rota):
        url = rota.request.url
        if "shopkeeper-panel" in url:
            rota.fulfill(status=200, content_type="text/html", body=PAINEL)
            return
        rota.fulfill(status=200, content_type="text/html", body=LOGIN)

    pagina.route("https://c6auto.com.br/**", atender)

    _entrar(pagina, "12345678901", "segredo", "Loja Teste", espera_ms=1_500, espera_abertura_ms=1_500)

    assert pagina.get_by_role("button", name="CRIAR UMA NOVA PROPOSTA").is_visible()
    assert pagina.evaluate("sessionStorage.getItem('usuario')") == "12345678901"


def test_clique_em_iniciar_que_ja_abriu_o_login_ainda_preenche(pagina):
    visitas = {"login": 0}

    def atender(rota):
        url = rota.request.url
        if "shopkeeper-panel" in url:
            rota.fulfill(status=200, content_type="text/html", body=PAINEL)
            return
        if "login" in url and visitas["login"]:
            rota.fulfill(status=200, content_type="text/html", body=LOGIN)
            return
        visitas["login"] += 1
        rota.fulfill(
            status=200,
            content_type="text/html",
            body="""
            <button id="submit-button">Iniciar</button>
            <script>
              setTimeout(() => { location.href = "/originacaolojista/login"; }, 50);
            </script>
            """,
        )

    pagina.route("https://c6auto.com.br/**", atender)

    _entrar(pagina, "12345678901", "segredo", "Loja Teste", espera_ms=2_000, espera_abertura_ms=2_000)

    assert pagina.evaluate("sessionStorage.getItem('usuario')") == "12345678901"
    assert pagina.get_by_role("button", name="CRIAR UMA NOVA PROPOSTA").is_visible()


def test_painel_parado_em_carregando_recarrega_e_abre(pagina):
    visitas = {"n": 0}

    def atender(rota):
        visitas["n"] += 1
        corpo = PAINEL if visitas["n"] > 1 else CARREGANDO
        rota.fulfill(status=200, content_type="text/html", body=corpo)

    pagina.route("https://c6.local/**", atender)
    pagina.goto("https://c6.local/originacaolojista/shopkeeper-panel")

    _esperar_painel(pagina, "Loja Teste", espera_ms=800)

    assert pagina.get_by_role("button", name="CRIAR UMA NOVA PROPOSTA").is_visible()
    assert visitas["n"] >= 2


def test_painel_ainda_carregando_depois_do_reload_e_portal_fora(pagina):
    pagina.route(
        "https://c6.local/**",
        lambda rota: rota.fulfill(status=200, content_type="text/html", body=CARREGANDO),
    )
    pagina.goto("https://c6.local/originacaolojista/shopkeeper-panel")

    with pytest.raises(PortalIndisponivel, match="painel"):
        _esperar_painel(pagina, "Loja Teste", espera_ms=400)
