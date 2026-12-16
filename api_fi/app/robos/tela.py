"""Utilidades de tela compartilhadas pelos robôs dos bancos."""

import base64
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Locator, Page

log = logging.getLogger(__name__)

TAMANHO_MAXIMO_AVISO = 500


def aviso_visivel(pagina: Page, seletores: tuple[str, ...]) -> str | None:
    """Texto do primeiro alerta/diálogo visível do portal, para repassar ao vendedor."""
    for seletor in seletores:
        try:
            for elemento in pagina.locator(seletor).all():
                if elemento.is_visible():
                    texto = " ".join(elemento.inner_text(timeout=2_000).split())
                    # Diálogo ainda vazio mostra só o nome do ícone ("close"), que esconderia o erro real.
                    if " " in texto:
                        return texto[:TAMANHO_MAXIMO_AVISO]
        except ErroPlaywright:
            continue
    return None


def fechar_sempre(pagina: Page, aviso: str, fechar: str) -> None:
    """Propaganda ou dica de novidade que cobre a tela e trava os cliques: antes de cada ação,
    se ela estiver visível, o Playwright clica no fechar."""
    pagina.add_locator_handler(pagina.locator(aviso).first, lambda *_: pagina.locator(fechar).first.click())


def ja_logado(pagina: Page, campo_login: Locator, area_logada: re.Pattern[str], espera_ms: int = 15_000) -> bool:
    """Com a sessão guardada, o portal pula do login para a área logada logo depois de carregar.
    Espera o que vier primeiro: o campo de login (False) ou o endereço da área logada (True)."""
    limite = time.monotonic() + espera_ms / 1000
    while time.monotonic() < limite:
        if area_logada.search(pagina.url):
            return True
        try:
            if campo_login.first.is_visible():
                return False
        except ErroPlaywright:
            pass
        pagina.wait_for_timeout(250)
    return False


def ler_painel(pagina: Page, titulo: str, ler: Callable[[], str], fechar: str = "close") -> str:
    """Abre o painel lateral só para ler e fecha pelo ícone, sem confirmar nada."""
    pagina.get_by_text(titulo, exact=True).first.click()
    pagina.wait_for_timeout(1_500)
    try:
        return ler()
    except ErroPlaywright:
        return ""
    finally:
        pagina.get_by_text(fechar, exact=True).locator("visible=true").last.click()
        pagina.wait_for_timeout(500)


def salvar_captura(pagina: Page, pasta: Path | None, prefixo: str) -> None:
    if pasta is None:
        return
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{prefixo}-{datetime.now():%Y%m%d-%H%M%S}"
    try:
        # A página inteira espera as fontes carregarem; pelo túnel da loja isso estoura e o print se perde.
        (pasta / f"{nome}.png").write_bytes(_png_da_tela(pagina))
    except ErroPlaywright:
        log.warning("Print da tela %s não saiu", prefixo, exc_info=True)
        return
    try:
        # O HTML mostra os seletores reais da tela, para ajustar o robô quando o portal muda.
        (pasta / f"{nome}.html").write_text(pagina.content(), encoding="utf-8")
    except ErroPlaywright:
        log.info("HTML da tela %s não saiu", prefixo)


_IGNORAR_NO_X = re.compile(r"entendi|continuar|confirmar|salvar", re.I)


def clicar_x_do_aviso(pagina: Page, marca: re.Pattern[str]) -> bool:
    """Clica o ícone no canto do aviso e espera ele sumir.
    Entendi, Continuar, Confirmar e Salvar não são clicados."""
    titulo = _menor_visivel(pagina.get_by_text(marca))
    caixa = _caixa_do_aviso(titulo) if titulo is not None else None
    ponto = _canto_do_x(pagina, caixa) if caixa is not None else None
    if titulo is None or ponto is None:
        return False
    pagina.mouse.click(ponto[0], ponto[1])
    try:
        titulo.wait_for(state="hidden", timeout=3_000)
    except ErroPlaywright:
        return False
    return True


def _menor_visivel(titulo: Locator) -> Locator | None:
    """O texto do aviso também está nos pais. O menor é o rótulo, não a página inteira."""
    melhor = None
    menor = 10**9
    try:
        candidatos = titulo.all()
    except ErroPlaywright:
        return None
    for elemento in candidatos:
        try:
            if not elemento.is_visible():
                continue
            caixa = elemento.bounding_box()
        except ErroPlaywright:
            continue
        if caixa and 0 < caixa["width"] < menor:
            melhor = elemento
            menor = caixa["width"]
    return melhor


def _caixa_do_aviso(titulo: Locator) -> dict[str, float] | None:
    base = titulo.bounding_box()
    escolhida = None
    no = titulo
    for _ in range(8):
        no = no.locator("xpath=..")
        try:
            caixa = no.bounding_box()
        except ErroPlaywright:
            break
        if not caixa or not base or caixa["width"] > 900 or caixa["height"] > 800:
            break
        if caixa["y"] <= base["y"] + 4 and caixa["width"] >= base["width"]:
            escolhida = caixa
    return escolhida


def _canto_do_x(pagina: Page, caixa: dict[str, float]) -> tuple[float, float] | None:
    """O X fica no canto superior direito e não tem o texto dos botões de ação."""
    melhor: tuple[float, float] | None = None
    limite_x = caixa["x"] + caixa["width"] * 0.65
    limite_y = caixa["y"] + caixa["height"] * 0.45
    try:
        controles = pagina.locator("button, [role='button'], a, svg").all()
    except ErroPlaywright:
        return None
    for controle in controles:
        try:
            if not controle.is_visible():
                continue
            nome = " ".join(controle.inner_text(timeout=500).split())
            if _IGNORAR_NO_X.search(nome):
                continue
            botao = controle.bounding_box()
        except ErroPlaywright:
            continue
        if not botao or botao["width"] > 56 or botao["height"] > 56:
            continue
        centro_x = botao["x"] + botao["width"] / 2
        centro_y = botao["y"] + botao["height"] / 2
        if centro_x < limite_x or centro_y > limite_y:
            continue
        if melhor is None or centro_x > melhor[0]:
            melhor = (centro_x, centro_y)
    return melhor


def _png_da_tela(pagina: Page) -> bytes:
    """A área visível. O atalho do navegador não espera as fontes; o print comum é o reserva."""
    try:
        sessao = pagina.context.new_cdp_session(pagina)
        resultado = sessao.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        return base64.b64decode(resultado["data"])
    except ErroPlaywright:
        return pagina.screenshot(full_page=False, timeout=8_000, animations="disabled")
