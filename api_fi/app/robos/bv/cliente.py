"""Espera o BV terminar a consulta do CPF antes de abrir o veículo.

A placa só libera quando a pré-análise acaba. No meio disso o portal pode pedir
a data de nascimento ou escrever a recusa na própria ficha.
"""

import time
from collections.abc import Callable

from playwright.sync_api import Locator, Page

from app.robos.bv.leitura import recusa_na_tela
from app.robos.bv.nascimento import data_em_branco, placa_liberada, preencher_se_visivel
from app.robos.modelos import ErroRobo, PortalIndisponivel

ESPERA_PRE_ANALISE_S = 30


def aguardar_pre_analise(
    pagina: Page,
    data_nascimento: str | None,
    digitar: Callable[[Locator, str], None],
    espera_s: float = ESPERA_PRE_ANALISE_S,
) -> str | None:
    """None quando a placa liberou. Texto quando o BV recusou o cliente na ficha."""
    limite = time.monotonic() + espera_s
    while time.monotonic() < limite:
        recusa = _recusa_visivel(pagina)
        if recusa:
            return recusa
        preencher_se_visivel(pagina, data_nascimento, digitar)
        if placa_liberada(pagina):
            return None
        pagina.wait_for_timeout(250)
    recusa = _recusa_visivel(pagina)
    if recusa:
        return recusa
    if data_em_branco(pagina):
        raise ErroRobo(
            "O BV pediu a data de nascimento e o campo continuou em branco. "
            "Confira a data no lead e simule de novo."
        )
    raise PortalIndisponivel("O BV não liberou o veículo após a pré-análise")


def _recusa_visivel(pagina: Page) -> str | None:
    return recusa_na_tela(pagina.locator("body").inner_text())
