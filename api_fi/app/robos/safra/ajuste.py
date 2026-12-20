"""Quando a régua cai no cinza, sobe a entrada até o verde e pede o recálculo.

Mudar a entrada esconde as parcelas e troca o AVANÇAR pelo RECALCULAR. O AVANÇAR
segue para a proposta e não é clicado.
"""

from typing import Any

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos.json_portal import json_da_resposta, mensagem_da_api
from app.robos.modelos import ErroRobo, PortalIndisponivel
from app.robos.safra import seletores as s
from app.robos.safra.regua import cor_da_regua, entrada_da_regua_verde
from app.robos.teclado import digitar_moeda

ESPERA_RECALCULO_MS = 120_000


def ajustar_para_verde(pagina: Page, dados: dict[str, Any], espera_ms: int = ESPERA_RECALCULO_MS) -> dict[str, Any]:
    """Se a entrada já está no verde ou no azul, devolve a simulação como veio."""
    alvo = entrada_da_regua_verde(dados)
    if alvo is None:
        return dados
    campo = pagina.locator(s.VALOR_ENTRADA_RESULTADO)
    campo.wait_for(state="visible", timeout=20_000)
    digitar_moeda(campo, alvo, "Entrada")
    botao = pagina.get_by_role("button", name=s.BOTAO_RECALCULAR)
    try:
        botao.wait_for(state="visible", timeout=10_000)
    except ErroPlaywright as erro:
        raise PortalIndisponivel("O Safra não liberou o recálculo da régua.") from erro
    with pagina.expect_response(lambda r: s.API_FAROL in r.url, timeout=espera_ms) as resposta:
        botao.click()
    corpo = json_da_resposta(resposta.value)
    if resposta.value.status >= 500:
        raise PortalIndisponivel(f"O Safra falhou ao recalcular a régua (HTTP {resposta.value.status})")
    if resposta.value.status >= 400:
        falha = ErroRobo("O Safra recusou o recálculo da régua. Veja o motivo do banco e simule de novo.")
        falha.mensagem_banco = mensagem_da_api(corpo)
        raise falha
    if cor_da_regua(corpo) == "cinza":
        raise PortalIndisponivel("O Safra não levou a régua para a faixa verde.")
    return corpo
