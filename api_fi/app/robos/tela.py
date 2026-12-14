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


def _png_da_tela(pagina: Page) -> bytes:
    """A área visível. O atalho do navegador não espera as fontes; o print comum é o reserva."""
    try:
        sessao = pagina.context.new_cdp_session(pagina)
        resultado = sessao.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        return base64.b64decode(resultado["data"])
    except ErroPlaywright:
        return pagina.screenshot(full_page=False, timeout=8_000, animations="disabled")
