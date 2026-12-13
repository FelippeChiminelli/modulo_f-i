"""Busca do bem pela placa no BBC e escolha da versão, quando a placa traz mais de uma."""

import re
import time

from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos.bbc import seletores as s
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel, VersaoAmbigua
from app.robos.teclado import digitar_texto
from app.robos.versoes import indice_da_versao

ESPERA_PLACA_S = 40
_VERSAO = re.compile(r"Ano do modelo:\s*(\d{4})\s*•\s*Versão:\s*(.+?)\s*Valor de mercado", re.IGNORECASE)
# Sobe do botão até o cartão: o primeiro ancestral que mostra o valor de mercado.
_TEXTO_DO_CARTAO = """bs => bs.map(b => {
    let e = b;
    while (e && !(e.innerText || '').includes('Valor de mercado')) e = e.parentElement;
    return e ? e.innerText : '';
})"""


def escolher_veiculo(pagina: Page, pedido: PedidoSimulacao) -> None:
    campo = pagina.locator(s.PLACA)
    campo.wait_for(state="visible")
    digitar_texto(campo, pedido.placa, "Placa")
    pagina.get_by_role("button", name=s.BOTAO_PESQUISAR).click()
    _esperar_resultado(pagina)
    botoes = pagina.locator(s.BOTAO_CARTAO)
    opcoes = [_rotulo(" ".join(t.split())) for t in botoes.evaluate_all(_TEXTO_DO_CARTAO)]
    alvo = indice_da_versao(opcoes, pedido.versao)
    if alvo is None:
        raise VersaoAmbigua(list(dict.fromkeys(opcoes)))
    botoes.nth(alvo).click()
    pagina.locator(s.VALOR_VENDA).wait_for(state="visible")


def _esperar_resultado(pagina: Page) -> None:
    cartao, vazio = pagina.get_by_text(s.CARTAO).first, pagina.get_by_text(s.SEM_VEICULO)
    limite = time.monotonic() + ESPERA_PLACA_S
    while time.monotonic() < limite:
        if cartao.is_visible():
            return
        if vazio.is_visible():
            raise ErroRobo(o.placa_nao_encontrada("O BBC"))
        pagina.wait_for_timeout(500)
    raise PortalIndisponivel("O BBC não respondeu a busca pela placa.")


def _rotulo(texto: str) -> str:
    """'... Ano do modelo: 2019 • Versão: EcoSport SE 1.5 Valor de mercado ...' -> 'EcoSport SE 1.5 (2019)'."""
    achado = _VERSAO.search(texto)
    return f"{achado.group(2)} ({achado.group(1)})" if achado else texto
