"""Modal "Escolha o tipo de simulação" do Santander.

O Continuar daqui só abre o financiamento. Não é o Continuar da contratação.
"""

import time

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos.modelos import PortalIndisponivel
from app.robos.santander import seletores as s

ESPERA_MODAL_MS = 40_000


def modal_tipo_visivel(pagina: Page) -> bool:
    modal = pagina.locator(s.MODAL_TIPO)
    try:
        return modal.count() > 0 and modal.first.is_visible()
    except ErroPlaywright:
        return False


def abrir_financiamento(pagina: Page) -> None:
    if "proposal" in pagina.url:
        return
    modal = pagina.locator(s.MODAL_TIPO).first
    modal.wait_for(state="visible", timeout=ESPERA_MODAL_MS)
    _escolher_financiamento(modal)
    for tentativa in range(2):
        modal.locator("button.action-button").click(timeout=8_000)
        espera = 8_000 if tentativa == 0 else ESPERA_MODAL_MS
        if _esperar_financiamento(pagina, espera):
            return
        if not modal_tipo_visivel(pagina):
            raise PortalIndisponivel("O Santander não abriu o financiamento.")
        _escolher_financiamento(modal)
    raise PortalIndisponivel("O Santander manteve o modal do tipo de simulação.")


def _esperar_financiamento(pagina: Page, espera_ms: int) -> bool:
    limite = time.monotonic() + espera_ms / 1000
    while time.monotonic() < limite:
        if "step-personal" in pagina.url:
            return True
        pagina.wait_for_timeout(200)
    return "step-personal" in pagina.url


def _escolher_financiamento(modal) -> None:
    for card in modal.locator("app-showcase-card").all():
        titulo = card.locator("mat-card-title").inner_text(timeout=2_000)
        if titulo.strip().casefold() == s.TIPO_FINANCIAMENTO.casefold() and card.is_visible():
            card.click(timeout=8_000)
            return
