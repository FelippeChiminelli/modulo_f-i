import pytest
from playwright.sync_api import sync_playwright

from app.robos.itau.login import autenticar, entrar
from app.robos.modelos import CredencialInvalida, PortalIndisponivel


@pytest.fixture
def pagina():
    with sync_playwright() as play:
        navegador = play.chromium.launch(channel="chrome", headless=True)
        pagina = navegador.new_page()
        pagina.set_default_timeout(3_000)
        yield pagina
        navegador.close()


def _abrir_login(pagina, atraso_ms: int = 0, limpar_no_primeiro_envio: bool = False, recusar: bool = False):
    pagina.set_content(
        """
        <iframe id="kc"></iframe>
        <button id="simulador" hidden>Novo Simulador PF</button>
        """
    )
    pagina.evaluate(
        """({ atraso, limpar, recusar }) => {
          const montar = () => {
            const doc = document.querySelector("#kc").contentDocument;
            doc.open();
            doc.write(`
              <input id="username">
              <input id="password" type="password">
              <button id="kc-login" type="button">entrar</button>
              <div id="input-error"></div>
            `);
            doc.close();
            let envios = 0;
            doc.getElementById("kc-login").onclick = () => {
              envios += 1;
              parent.__envios = envios;
              const usuario = doc.getElementById("username").value;
              const senha = doc.getElementById("password").value;
              if (recusar) {
                doc.getElementById("input-error").textContent = "E-mail ou senha inválidos";
                doc.getElementById("username").value = "";
                doc.getElementById("password").value = "";
                return;
              }
              if (limpar && envios === 1) {
                doc.getElementById("username").value = "";
                doc.getElementById("password").value = "";
                return;
              }
              if (usuario && senha) {
                parent.document.getElementById("simulador").hidden = false;
              }
            };
          };
          if (atraso) setTimeout(montar, atraso);
          else montar();
        }""",
        {"atraso": atraso_ms, "limpar": limpar_no_primeiro_envio, "recusar": recusar},
    )


def test_repete_o_envio_quando_o_login_volta_vazio(pagina):
    _abrir_login(pagina, limpar_no_primeiro_envio=True)

    autenticar(pagina, "loja@banco", "segredo", espera_login_ms=1_200, espera_formulario_ms=3_000)

    assert pagina.locator("#simulador").is_visible()
    assert pagina.evaluate("window.__envios") == 2


def test_espera_o_iframe_do_login_antes_de_preencher(pagina):
    _abrir_login(pagina, atraso_ms=700)

    autenticar(pagina, "loja@banco", "segredo", espera_login_ms=2_000, espera_formulario_ms=3_000)

    assert pagina.locator("#simulador").is_visible()


def test_preenche_de_novo_quando_o_campo_esvazia(pagina):
    _abrir_login(pagina)
    pagina.evaluate(
        """() => {
          const campo = document.querySelector("#kc").contentDocument.getElementById("username");
          let limpezas = 0;
          campo.addEventListener("input", () => {
            if (limpezas === 0) {
              limpezas += 1;
              campo.value = "";
            }
          });
        }"""
    )

    autenticar(pagina, "loja@banco", "segredo", espera_login_ms=2_000, espera_formulario_ms=3_000)

    assert pagina.locator("#simulador").is_visible()


def test_senha_invalida_nao_repete_o_envio(pagina):
    _abrir_login(pagina, recusar=True)

    with pytest.raises(CredencialInvalida, match="recusados"):
        autenticar(pagina, "loja@banco", "errada", espera_login_ms=1_200, espera_formulario_ms=3_000)

    assert pagina.evaluate("window.__envios") == 1


def test_formulario_que_nao_carrega_e_instabilidade(pagina):
    pagina.set_content("<p>carregando</p>")

    with pytest.raises(PortalIndisponivel, match="formulário de login"):
        autenticar(pagina, "loja@banco", "segredo", espera_login_ms=500, espera_formulario_ms=600)


LOGIN_OK = """
<iframe id="kc"></iframe>
<button id="simulador" hidden>Novo Simulador PF</button>
<script>
  const doc = document.querySelector("#kc").contentDocument;
  doc.open();
  doc.write(`
    <input id="username">
    <input id="password" type="password">
    <button id="kc-login" type="button">entrar</button>
  `);
  doc.close();
  doc.getElementById("kc-login").onclick = () => {
    if (doc.getElementById("username").value && doc.getElementById("password").value) {
      document.getElementById("simulador").hidden = false;
    }
  };
</script>
"""


def test_recarrega_o_login_quando_a_tela_vem_quebrada(pagina, monkeypatch):
    from app.robos.itau import login as login_itau
    from app.robos.itau import login_formulario as formulario

    monkeypatch.setattr(formulario, "ESPERA_FORMULARIO_MS", 800)
    monkeypatch.setattr(login_itau, "ESPERA_LOGIN_MS", 1_500)
    visitas = {"n": 0}

    def atender(rota):
        visitas["n"] += 1
        corpo = "<p>e-mail</p><p>senha</p><button>entrar</button>" if visitas["n"] == 1 else LOGIN_OK
        rota.fulfill(status=200, content_type="text/html", body=corpo)

    pagina.route("https://www.credlineitau.com.br/**", atender)

    entrar(pagina, "loja@banco", "segredo")

    assert pagina.get_by_role("button", name="Novo Simulador PF").is_visible()
    assert visitas["n"] >= 2


