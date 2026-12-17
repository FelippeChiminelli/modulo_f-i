"""Entrada pedida pelo vendedor, aplicada na tela de condições do BV.

O BV simula primeiro com a entrada mínima dele. O campo "Entrada" da tela de condições aceita
outro valor dentro da faixa (Mínimo / Máximo) e recalcula as parcelas quando perde o foco.
"""

from decimal import Decimal

from playwright.sync_api import Locator, Page

from app.robos.bv import seletores as s
from app.robos.bv.leitura import limites_da_entrada
from app.robos.modelos import PortalIndisponivel
from app.robos.valores import digitos_centavos, formatar_reais, ler_reais

ESPERA_RECALCULO_MS = 45_000
ATRASO_DIGITACAO_MS = 60


def entrada_alvo(pedida: Decimal | None, minimo: Decimal | None, maximo: Decimal | None) -> Decimal | None:
    """A pedida, trazida para dentro da faixa do BV."""
    if pedida is None:
        return None
    if minimo is not None and pedida < minimo:
        return minimo
    if maximo is not None and pedida > maximo:
        return maximo
    return pedida


def aplicar_entrada(pagina: Page, pedida: Decimal | None) -> None:
    campo = pagina.locator(s.ENTRADA)
    if pedida is None or not campo.is_visible():
        return
    minimo, maximo = limites_da_entrada(pagina.locator("body").inner_text())
    alvo = entrada_alvo(pedida, minimo, maximo)
    if alvo is None or alvo == ler_reais(campo.input_value()):
        return
    with pagina.expect_response(
        lambda r: s.API_SIMULACAO in r.url and r.request.method == "POST", timeout=ESPERA_RECALCULO_MS
    ):
        _digitar(campo, alvo)
    pagina.wait_for_timeout(800)


def _digitar(campo: Locator, valor: Decimal) -> None:
    """A máscara de moeda junta o que é digitado ao valor antigo: o campo é apagado antes."""
    campo.click()
    campo.press("End")
    for _ in range(16):
        campo.press("Backspace")
    campo.press_sequentially(digitos_centavos(valor), delay=ATRASO_DIGITACAO_MS)
    esperado = formatar_reais(valor)
    if campo.input_value() != esperado:
        raise PortalIndisponivel(f"Entrada do BV ficou '{campo.input_value()}', esperado '{esperado}'")
    campo.press("Tab")
