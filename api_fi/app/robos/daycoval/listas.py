"""Listas suspensas do portal Daycoval: abrir, filtrar, ler e escolher a opção."""

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos.modelos import PortalIndisponivel

_SEM_ITENS = "Nenhum item encontrado"


def abrir(pagina: Page, controle: str, filtro: str | None) -> list[str]:
    # O clique que abre a lista está no input. No componente de fora ele não dispara.
    campo = pagina.locator(f"[formcontrolname='{controle}'] input")
    lista = pagina.locator(".cdk-overlay-container [role='listbox']")
    textos: list[str] = []
    # Escolher o ano recarrega as marcas (e a marca, os modelos): a lista aberta antes disso fecha sozinha.
    for _ in range(3):
        _esperar_lista(pagina, campo, lista)
        if filtro:
            _filtrar(pagina, filtro)
        textos = _textos_da_lista(pagina, lista)
        if any(textos):
            return textos
        pagina.keyboard.press("Escape")
        pagina.wait_for_timeout(800)
    return textos


def clicar_opcao(pagina: Page, controle: str, filtro: str | None, escolha: str) -> None:
    """A lista pode recarregar entre a leitura e o clique; aí reabre e tenta de novo."""
    for tentativa in range(3):
        try:
            pagina.get_by_role("option", name=escolha, exact=True).first.click(timeout=5_000)
            return
        except ErroPlaywright:
            if tentativa == 2:
                raise
            pagina.keyboard.press("Escape")
            abrir(pagina, controle, filtro)


def sem_spinner(pagina: Page) -> None:
    spinner = pagina.locator(".spinner-container")
    if spinner.count() == 0:
        return
    try:
        spinner.first.wait_for(state="hidden", timeout=4_000)
    except ErroPlaywright:
        return


def _textos_da_lista(pagina: Page, lista) -> list[str]:
    """A lista abre vazia enquanto carrega ou aplica o filtro; ler na hora devolve nada."""
    textos: list[str] = []
    for _ in range(10):
        try:
            textos = [texto.strip() for texto in lista.get_by_role("option").all_inner_texts()]
        except ErroPlaywright:
            textos = []
        if any(textos):
            return textos
        pagina.wait_for_timeout(300)
    return textos


def _esperar_lista(pagina: Page, campo, lista) -> None:
    """Volta sem opções quando o catálogo do banco não tem nenhuma; quem chama trata a lista vazia."""
    ultimo: ErroPlaywright | None = None
    for _ in range(2):
        sem_spinner(pagina)
        try:
            campo.click(timeout=8_000)
            lista.wait_for(timeout=8_000)
            lista.get_by_role("option").first.wait_for(timeout=8_000)
            return
        except ErroPlaywright as erro:
            if _lista_vazia(pagina):
                return
            ultimo = erro
    raise PortalIndisponivel("O Daycoval não abriu a lista.") from ultimo


def _lista_vazia(pagina: Page) -> bool:
    vazia = pagina.locator(".cdk-overlay-container").get_by_text(_SEM_ITENS)
    try:
        return vazia.count() > 0 and vazia.first.is_visible()
    except ErroPlaywright:
        return False


def _filtrar(pagina: Page, filtro: str) -> None:
    """A busca já recebe o foco ao abrir. Clicar nela recria o painel e a lista some."""
    try:
        pagina.wait_for_function(
            """() => {
                const ativo = document.activeElement;
                return !!ativo && !!ativo.closest(".el-select-autocomplete__dropdown-menu");
            }""",
            timeout=3_000,
        )
    except ErroPlaywright:
        return
    pagina.keyboard.type(filtro, delay=20)
