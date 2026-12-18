import pytest
from playwright.sync_api import sync_playwright

from app.robos.c6.loja import escolher, linhas_de_loja, visivel
from app.robos.santander.loja import escolher_loja

TELA_C6 = """
Qual loja você quer acessar hoje?
Buscar por nome ou código da loja
49142 ‐ LA FONTAINE COMÉRCIO…
12561 ‐ AUTOMADRID COMÉRCIO D…
AVANÇAR
"""

LOJAS = [
    "49142 - LA FONTAINE COMERCIO DE VEICULOS",
    "12561 - AUTOMADRID COMERCIO DE VEICULOS",
]


def test_le_a_loja_com_o_ponto_que_o_c6_mostra():
    tela = "49142 • LA FONTAINE COMERCIO...\n12561 • AUTOMADRID COMERCIO D..."

    assert linhas_de_loja(tela) == [
        "49142 • LA FONTAINE COMERCIO...",
        "12561 • AUTOMADRID COMERCIO D...",
    ]
    assert escolher_loja(linhas_de_loja(tela), "AutoMadrid", "C6").startswith("12561")
    assert escolher_loja(linhas_de_loja(tela), "La Fontaine", "C6").startswith("49142")


def test_le_a_linha_mesmo_com_traco_diferente():
    assert linhas_de_loja(TELA_C6) == [
        "49142 ‐ LA FONTAINE COMÉRCIO…",
        "12561 ‐ AUTOMADRID COMÉRCIO D…",
    ]


def test_separa_duas_lojas_na_mesma_linha():
    tela = "49142 ‐ LA FONTAINE COMERCIO … 12561 ‐ AUTOMADRID COMERCIO D… AVANÇAR"

    assert linhas_de_loja(tela) == [
        "49142 ‐ LA FONTAINE COMERCIO …",
        "12561 ‐ AUTOMADRID COMERCIO D… AVANÇAR",
    ]
    assert escolher_loja(linhas_de_loja(tela), "AutoMadrid", "C6").startswith("12561")


def test_junta_codigo_e_nome_quando_a_tela_quebra_a_linha():
    tela = "12561 -\nAUTOMADRID COMERCIO D…\n49142 -\nLA FONTAINE COMERCIO…"

    assert linhas_de_loja(tela) == [
        "12561 - AUTOMADRID COMERCIO D…",
        "49142 - LA FONTAINE COMERCIO…",
    ]


def test_automadrid_escolhe_a_propria_loja():
    assert escolher_loja(linhas_de_loja(TELA_C6), "AutoMadrid", "C6").startswith("12561")


def test_outra_loja_escolhe_a_loja_dela():
    assert escolher_loja(LOJAS, "La Fontaine", "C6").startswith("49142")
    assert escolher_loja(
        ["88001 - COMPRA CERTA MULTIM…", "12561 - AUTOMADRID COMERCIO D…"],
        "COMPRA CERTA MULTIMARCAS",
        "C6",
    ).startswith("88001")
    assert escolher_loja(
        ["77002 - BIRAUTO VEICULOS", "12561 - AUTOMADRID COMERCIO"],
        "Birauto Veículos",
        "C6",
    ).startswith("77002")


def _html(traco: str, ocultar_primeira: bool) -> str:
    estilo = "display:none" if ocultar_primeira else ""
    return f"""
    <div style="{estilo}">Qual loja você quer acessar hoje?</div>
    <p>Qual loja você quer acessar hoje?</p>
    <label style="{estilo}"><input type="radio" name="oculta" value="49142"> 49142 {traco} LA FONTAINE COMERCIO</label>
    <label><input type="radio" name="loja" value="49142"> 49142 {traco} LA FONTAINE COMERCIO …</label>
    <label><input type="radio" name="loja" value="12561"> 12561 {traco} AUTOMADRID COMERCIO D…</label>
    <button disabled>AVANÇAR</button>
    <script>
      const botao = document.querySelector("button");
      document.querySelectorAll("input[name=loja]").forEach((campo) => {{
        campo.addEventListener("change", () => {{ botao.disabled = false; }});
      }});
      botao.addEventListener("click", () => {{
        document.body.dataset.escolhida = document.querySelector("input[name=loja]:checked").value;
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


def test_sem_a_lista_a_pergunta_nao_aparece(pagina):
    pagina.set_content("<p>CRIAR UMA NOVA PROPOSTA</p>")

    assert visivel(pagina) is False


def test_marca_automadrid_mesmo_com_copia_escondida(pagina):
    pagina.set_content(_html("‐", ocultar_primeira=True))

    assert visivel(pagina) is True
    escolher(pagina, "AutoMadrid")
    assert pagina.locator("body").get_attribute("data-escolhida") == "12561"


def test_marca_a_loja_de_outra_empresa(pagina):
    pagina.set_content(_html("-", ocultar_primeira=True))

    escolher(pagina, "La Fontaine")
    assert pagina.locator("body").get_attribute("data-escolhida") == "49142"
