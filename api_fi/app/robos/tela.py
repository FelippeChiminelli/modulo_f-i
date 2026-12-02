"""Utilidades de tela compartilhadas pelos robôs dos bancos."""

from datetime import datetime
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

TAMANHO_MAXIMO_AVISO = 500


def aviso_visivel(pagina: Page, seletores: tuple[str, ...]) -> str | None:
    """Texto do primeiro alerta/diálogo visível do portal, para repassar ao vendedor."""
    for seletor in seletores:
        try:
            for elemento in pagina.locator(seletor).all():
                if elemento.is_visible():
                    texto = " ".join(elemento.inner_text(timeout=2_000).split())
                    if texto:
                        return texto[:TAMANHO_MAXIMO_AVISO]
        except ErroPlaywright:
            continue
    return None


def salvar_captura(pagina: Page, pasta: Path | None, prefixo: str) -> None:
    if pasta is None:
        return
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{prefixo}-{datetime.now():%Y%m%d-%H%M%S}"
    try:
        pagina.screenshot(path=pasta / f"{nome}.png", full_page=True)
        # O HTML mostra os seletores reais da tela, para ajustar o robô quando o portal muda.
        (pasta / f"{nome}.html").write_text(pagina.content(), encoding="utf-8")
    except ErroPlaywright:
        pass
