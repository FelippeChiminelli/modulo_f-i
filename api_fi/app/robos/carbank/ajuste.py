"""Quando a régua cai no cinza, sobe a entrada até o laranja e espera o novo cálculo.

Mover a régua só atualiza a entrada. O portal recalcula no Calcular e, nessa segunda
vez, não devolve outro POST /api/v1/simulacao: as parcelas novas ficam na tela.
"""

import time
from typing import Any

from playwright.sync_api import Page

from app.robos.carbank import seletores as s
from app.robos.carbank.regua import faixa_da_regua, percentual_da_faixa_laranja
from app.robos.modelos import ErroRobo, PortalIndisponivel
from app.robos.valores import ler_percentual, ler_reais

ESPERA_RECALCULO_MS = 90_000


def ajustar_para_laranja(pagina: Page, dados: dict[str, Any], espera_ms: int = ESPERA_RECALCULO_MS) -> dict[str, Any]:
    """Se a entrada já está no laranja ou no azul, devolve a simulação como veio."""
    alvo = percentual_da_faixa_laranja(dados)
    if alvo is None:
        return dados
    slider = pagina.locator(s.REGUA_SLIDER).first
    slider.wait_for(state="visible", timeout=20_000)
    _definir_slider(slider, int(alvo))
    pagina.get_by_role("button", name=s.BOTAO_CALCULAR, exact=True).click()
    _esperar_resultado(pagina, espera_ms)
    novo = _aplicar_entrada(pagina, dados)
    if faixa_da_regua(novo) == "baixa":
        raise PortalIndisponivel("O Carbank não levou a régua para a faixa laranja.")
    return novo


def _definir_slider(slider, percentual: int) -> None:
    slider.evaluate(
        """(el, valor) => {
            el.value = String(valor);
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
        }""",
        percentual,
    )


def _esperar_resultado(pagina: Page, espera_ms: int) -> None:
    recusa = pagina.locator(s.CARTAO_OFERTA).first.locator(s.AVISO_CARTAO)
    prazos = pagina.get_by_text(s.BOTAO_PRAZOS, exact=True).first
    limite = time.monotonic() + espera_ms / 1000
    while time.monotonic() < limite:
        if prazos.is_visible():
            return
        if recusa.count() and recusa.is_visible():
            falha = ErroRobo("O Carbank recusou o recálculo da régua. Veja o motivo do banco e simule de novo.")
            falha.mensagem_banco = " ".join(recusa.inner_text().split())
            raise falha
        pagina.wait_for_timeout(200)
    raise PortalIndisponivel("O Carbank não recalculou a régua na faixa laranja.")


def _aplicar_entrada(pagina: Page, dados: dict[str, Any]) -> dict[str, Any]:
    percentual = ler_percentual(_campo(pagina, s.PERCENTUAL_ENTRADA))
    entrada = ler_reais(_campo(pagina, s.VALOR_ENTRADA))
    if percentual is None or entrada is None:
        raise PortalIndisponivel("O Carbank não mostrou a entrada da faixa laranja.")
    novo = dict(dados)
    novo["PercentualEntrada"] = float(percentual)
    novo["ValorEntrada"] = float(entrada)
    return novo


def _campo(pagina: Page, seletor: str) -> str:
    return pagina.locator(f"{seletor} >> visible=true").first.input_value()
