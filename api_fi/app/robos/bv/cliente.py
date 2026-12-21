"""Espera o BV terminar a consulta do CPF antes de abrir o veículo.

A placa só libera quando a pré-análise acaba. No meio disso o portal pode pedir
a data de nascimento ou escrever a recusa na própria ficha.
"""

import time
from collections.abc import Callable

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Locator, Page

from app.robos.bv import seletores as s
from app.robos.bv.leitura import recusa_na_tela
from app.robos.bv.nascimento import data_em_branco, placa_liberada, preencher_se_visivel
from app.robos.modelos import ErroRobo, PortalIndisponivel

ESPERA_PRE_ANALISE_S = 90


def aguardar_pre_analise(
    pagina: Page,
    data_nascimento: str | None,
    digitar: Callable[[Locator, str], None],
    espera_s: float = ESPERA_PRE_ANALISE_S,
) -> str | None:
    """None quando a placa liberou. Texto quando o BV recusou o cliente na ficha."""
    limite = time.monotonic() + espera_s
    inicio = time.monotonic()
    reconsultou = False
    while time.monotonic() < limite:
        recusa = _recusa_visivel(pagina)
        if recusa:
            return recusa
        preencher_se_visivel(pagina, data_nascimento, digitar)
        if placa_liberada(pagina):
            return None
        if not reconsultou and time.monotonic() - inicio >= min(8, espera_s / 3):
            _reconsultar_cpf(pagina)
            reconsultou = True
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


def _reconsultar_cpf(pagina: Page) -> None:
    """A pré-análise às vezes não dispara. Sair do CPF de novo pede a consulta outra vez."""
    cpf = pagina.locator(s.CPF)
    try:
        if cpf.count() == 0 or not cpf.first.is_visible():
            return
        if not (cpf.first.input_value() or "").strip():
            return
        cpf.first.click()
        cpf.first.press("Tab")
    except ErroPlaywright:
        return


def _recusa_visivel(pagina: Page) -> str | None:
    return recusa_na_tela(pagina.locator("body").inner_text())
