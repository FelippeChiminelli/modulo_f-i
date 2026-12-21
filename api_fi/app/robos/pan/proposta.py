"""Abre a proposta do Pan só para ler taxas, tarifas e retorno.

Visualizar proposta entra nos detalhes. Prosseguir e Enviar para o BNDES
seguem a contratação e não são clicados.
"""

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos.modelos import PortalIndisponivel
from app.robos.pan import seletores as s

ESPERA_PROPOSTA_MS = 20_000
ESPERA_DESPESAS_MS = 10_000


def ler_detalhes_da_proposta(pagina: Page) -> str:
    _abrir_proposta(pagina)
    _abrir_despesas(pagina)
    partes = [_texto(pagina), _retorno_pan(pagina), _tabela(pagina)]
    return "\n".join(parte for parte in partes if parte)


def _abrir_proposta(pagina: Page) -> None:
    botao = pagina.get_by_role("button", name=s.BOTAO_VER_PROPOSTA)
    try:
        botao.first.click()
        pagina.get_by_text("Despesas e tarifas", exact=True).first.wait_for(
            state="visible", timeout=ESPERA_PROPOSTA_MS
        )
    except (ErroPlaywright, TempoEsgotado) as erro:
        raise PortalIndisponivel("O Pan não abriu os detalhes da proposta") from erro


def _abrir_despesas(pagina: Page) -> None:
    try:
        pagina.get_by_text("Despesas e tarifas", exact=True).first.click()
        pagina.get_by_text("Juros a.m.", exact=False).first.wait_for(
            state="visible", timeout=ESPERA_DESPESAS_MS
        )
    except (ErroPlaywright, TempoEsgotado) as erro:
        raise PortalIndisponivel("O Pan não mostrou as despesas e tarifas da proposta") from erro


def _texto(pagina: Page) -> str:
    try:
        return pagina.locator("body").inner_text(timeout=5_000)
    except ErroPlaywright:
        return ""


def _retorno_pan(pagina: Page) -> str:
    campo = pagina.locator("input[name='range-input']")
    if campo.count() == 0:
        return ""
    valor = (campo.first.input_value() or "").strip()
    return f"Retorno PAN R{valor}" if valor.isdigit() else ""


def _tabela(pagina: Page) -> str:
    campo = pagina.locator("#table-value, [name='table-value']")
    if campo.count() == 0:
        return ""
    valor = (campo.first.input_value() or "").strip()
    return f"Tabela {valor}" if valor else ""
