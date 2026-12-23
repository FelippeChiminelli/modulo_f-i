import pytest
from playwright.sync_api import sync_playwright

from app.robos.bbc import robo as bbc
from app.robos.bbc import seletores as s
from app.robos.modelos import PortalIndisponivel

LOGIN = """
<input name="email">
<input name="password" type="password">
<button type="button" id="entrar">Faça seu login</button>
<p id="aviso"></p>
<script>
  document.querySelector("#entrar").onclick = () => {
    const envios = Number(sessionStorage.getItem("envios") || "0") + 1;
    sessionStorage.setItem("envios", String(envios));
    window.__envios = envios;
    if (window.__falhar_humano && envios === 1) {
      document.querySelector("#aviso").textContent =
        "Não foi possível confirmar que você é humano. Tente novamente.";
      return;
    }
    location = "https://bbc.local/propostas";
  };
</script>
"""

PAINEL = '<button type="button">Iniciar nova proposta</button>'
DESAFIO = """
<h1>Executando verificação de segurança</h1>
<p>Confirme que é humano</p>
"""


@pytest.fixture
def pagina(monkeypatch):
    monkeypatch.setattr(s, "URL_INICIO", "https://bbc.local/inicio")
    monkeypatch.setattr(s, "HOST_PORTAL", "bbc.local")
    monkeypatch.setattr(s, "HOST_LOGIN", "auth.bbc.local")
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(3_000)
        yield pagina
        navegador.close()


def _html(rota, corpo: str) -> None:
    rota.fulfill(status=200, content_type="text/html; charset=utf-8", body=corpo)


def test_aviso_de_humano_tenta_o_login_de_novo(pagina, monkeypatch):
    monkeypatch.setattr(bbc, "ESPERA_LOGIN_S", 4)

    def atender(rota):
        if "auth.bbc.local" in rota.request.url:
            _html(rota, LOGIN)
            return
        if rota.request.url.rstrip("/").endswith("/propostas"):
            _html(rota, PAINEL)
            return
        _html(rota, "<script>location='https://auth.bbc.local/login'</script>")

    visitas_login = {"n": 0}

    def atender_contado(rota):
        if "auth.bbc.local" in rota.request.url:
            visitas_login["n"] += 1
        atender(rota)

    pagina.route("**/*", atender_contado)
    pagina.add_init_script("window.__falhar_humano = true")

    bbc._entrar(pagina, "loja@banco", "segredo", True)

    assert pagina.get_by_role("button", name="Iniciar nova proposta").is_visible()
    assert visitas_login["n"] >= 2


def test_desafio_cloudflare_em_portugues_nao_vira_timeout_cego(pagina, monkeypatch):
    monkeypatch.setattr(bbc, "ESPERA_ABERTURA_MS", 1_500)
    pagina.route("**/*", lambda rota: _html(rota, DESAFIO))

    with pytest.raises(PortalIndisponivel, match="Cloudflare|humano|proteção"):
        bbc._entrar(pagina, "loja@banco", "segredo", True)
