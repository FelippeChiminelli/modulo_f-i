"""Data de nascimento na simulação do BV.

O campo só aparece depois da resposta do CPF e, enquanto está vazio, a placa fica bloqueada.
A frase "DD/MM/AAAA" nem sempre é o placeholder do input: no Material ela fica no rótulo do campo.
"""

import re
import time
from collections.abc import Callable

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Locator, Page

from app.robos import orientacao as o
from app.robos.bv import seletores as s
from app.robos.datas import digitos_nascimento
from app.robos.modelos import ErroRobo

ESPERA_CAMPO_S = 8
_ROTULO = re.compile(r"data de nascimento", re.IGNORECASE)
_MASCARA = re.compile(r"DD/MM/AAAA", re.IGNORECASE)


def informar_nascimento(pagina: Page, data: str | None, digitar: Callable[[Locator, str], None]) -> None:
    campo = campo_visivel(pagina)
    if campo is None:
        return
    preencher_se_visivel(pagina, data, digitar)


def preencher_se_visivel(pagina: Page, data: str | None, digitar: Callable[[Locator, str], None]) -> bool:
    """Preenche a data se o campo já estiver na tela. Devolve True quando o campo apareceu."""
    campo = _primeiro_visivel(pagina)
    if campo is None:
        return False
    if not data:
        raise ErroRobo(o.falta_do_cliente("O BV", "a data de nascimento"))
    digitos = digitos_nascimento(data)
    if re.sub(r"\D", "", campo.input_value() or "") == digitos:
        return True
    digitar(campo, digitos)
    return True


def data_em_branco(pagina: Page) -> bool:
    campo = _primeiro_visivel(pagina)
    if campo is None:
        return False
    try:
        return len(re.sub(r"\D", "", campo.input_value() or "")) < 8
    except ErroPlaywright:
        return True


def campo_visivel(pagina: Page) -> Locator | None:
    """Espera o campo surgir. Se a placa liberar antes, o BV já tinha a data e o campo não abre."""
    limite = time.monotonic() + ESPERA_CAMPO_S
    while True:
        campo = _primeiro_visivel(pagina)
        if campo is not None or placa_liberada(pagina) or time.monotonic() >= limite:
            return campo or _primeiro_visivel(pagina)
        pagina.wait_for_timeout(300)


def _primeiro_visivel(pagina: Page) -> Locator | None:
    grupos = (
        pagina.locator("mat-form-field").filter(has_text=_ROTULO).locator("input"),
        pagina.get_by_placeholder(_MASCARA),
        pagina.get_by_role("textbox", name=_ROTULO),
    )
    for grupo in grupos:
        try:
            quantidade = grupo.count()
        except ErroPlaywright:
            continue
        for indice in range(quantidade):
            campo = grupo.nth(indice)
            try:
                if campo.is_visible():
                    return campo
            except ErroPlaywright:
                continue
    return None


def placa_liberada(pagina: Page) -> bool:
    placa = pagina.locator(s.PLACA)
    try:
        return placa.is_visible() and placa.is_enabled()
    except ErroPlaywright:
        return False
