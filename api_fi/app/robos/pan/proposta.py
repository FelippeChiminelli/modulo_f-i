"""Abre a proposta do Pan só para ler taxas, tarifas e retorno.

Visualizar proposta entra nos detalhes. Prosseguir e Enviar para o BNDES
seguem a contratação e não são clicados.
"""

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos.modelos import PortalIndisponivel
from app.robos.pan import seletores as s

ESPERA_PROPOSTA_MS = 40_000
ESPERA_DESPESAS_MS = 10_000
ESPERA_ESQUELETO_MS = 20_000


def ler_detalhes_da_proposta(pagina: Page) -> str:
    _abrir_proposta(pagina)
    _abrir_despesas(pagina)
    partes = [_texto(pagina), _retorno_pan(pagina), _tabela(pagina)]
    return "\n".join(parte for parte in partes if parte)


def _abrir_proposta(pagina: Page) -> None:
    botao = pagina.get_by_role("button", name=s.BOTAO_VER_PROPOSTA)
    despesas = pagina.get_by_text("Despesas e tarifas", exact=True).first
    try:
        _esperar_esqueleto(pagina)
        _esperar_promocao(pagina)
        _fechar_promocao(pagina)
        if botao.count():
            botao.first.click()
        try:
            ainda_nas_ofertas = botao.count() > 0
            despesas.wait_for(
                state="visible",
                timeout=8_000 if ainda_nas_ofertas else ESPERA_PROPOSTA_MS,
            )
            return
        except TempoEsgotado:
            pass
        if _pode_recarregar(pagina) and botao.count() == 0:
            pagina.reload(wait_until="domcontentloaded")
        else:
            _esperar_esqueleto(pagina)
            _fechar_promocao(pagina)
            if botao.count():
                botao.first.click()
        _esperar_esqueleto(pagina)
        despesas.wait_for(state="visible", timeout=ESPERA_PROPOSTA_MS)
    except (ErroPlaywright, TempoEsgotado) as erro:
        raise PortalIndisponivel("O Pan não abriu os detalhes da proposta") from erro


def _esperar_promocao(pagina: Page) -> None:
    """O modal da pré-análise pode abrir depois do cartão da oferta."""
    try:
        pagina.get_by_text("SUPER Premiada", exact=True).first.wait_for(
            state="visible", timeout=4_000
        )
    except TempoEsgotado:
        pass


def _fechar_promocao(pagina: Page) -> None:
    """O Pan cobre as ofertas com o modal SUPER Premiada e o clique em Visualizar não chega.
    O host app-modal-pre-analysis pode ficar sem caixa; o texto do selo é o que aparece."""
    promo = pagina.get_by_text("SUPER Premiada", exact=True)
    try:
        if promo.count() == 0 or not promo.first.is_visible():
            return
        fechar = pagina.locator(s.FECHAR_PRE_ANALISE)
        if fechar.count():
            fechar.first.click(force=True)
        else:
            pagina.locator(s.CONTINUAR_PRE_ANALISE).first.click(force=True)
        promo.first.wait_for(state="hidden", timeout=5_000)
    except (ErroPlaywright, TempoEsgotado):
        pass


def _pode_recarregar(pagina: Page) -> bool:
    """No HTML de teste a página é about:blank; no portal o reload precisa continuar nos detalhes."""
    return pagina.url.startswith("http")


def _esperar_esqueleto(pagina: Page) -> None:
    esqueleto = pagina.locator("#esqueleto, [class*='skeleton'], [class*='Skeleton']")
    try:
        if esqueleto.count() and esqueleto.first.is_visible():
            esqueleto.first.wait_for(state="hidden", timeout=ESPERA_ESQUELETO_MS)
    except (ErroPlaywright, TempoEsgotado):
        pass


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
