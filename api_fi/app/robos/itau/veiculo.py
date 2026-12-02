"""Preenche placa, versão e valores no simulador PF do Itaú.

Para antes de "Enviar proposta".
"""

import re
from decimal import Decimal

from playwright.sync_api import Locator, Page, expect
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos.itau import seletores as s
from app.robos.modelos import ErroRobo, PedidoSimulacao, VersaoAmbigua
from app.robos.valores import digitos_centavos, formatar_reais

ATRASO_MS = 40
ESPERA_VERSAO_MS = 20_000


def preencher_veiculo(pagina: Page, pedido: PedidoSimulacao) -> None:
    pagina.get_by_role("tab", name=s.ABA_PLACA).click()
    pagina.locator(s.USADO).click()
    _digitar(pagina.locator(s.PLACA), pedido.placa.upper().replace("-", ""))
    buscar = pagina.get_by_role("button", name=s.BOTAO_BUSCAR)
    _exigir_habilitado(buscar, "O Itaú não liberou a busca da placa")
    buscar.click()
    _escolher_versao(pagina, pedido.versao)
    _digitar_moeda(pagina.locator(s.VALOR).first, pedido.valor_veiculo)
    _digitar_moeda(pagina.locator(s.ENTRADA).first, pedido.entrada or Decimal(0))


def _escolher_versao(pagina: Page, versao_pedida: str | None) -> None:
    radios = pagina.locator(s.VERSAO)
    try:
        radios.first.wait_for(timeout=ESPERA_VERSAO_MS)
    except TempoEsgotado as erro:
        raise ErroRobo("A placa não trouxe versões no Itaú") from erro

    rotulos = _rotulos(radios)
    indice = _indice(rotulos, versao_pedida)
    if indice is None:
        raise VersaoAmbigua(rotulos)
    radios.nth(indice).click()
    pagina.locator(s.VALOR).first.wait_for()


def _rotulos(radios: Locator) -> list[str]:
    return radios.evaluate_all(
        """els => els.map(e => {
            let el = e;
            for (let i = 0; i < 8 && el; i++) {
                el = el.parentElement;
                const texto = (el.innerText || '').replace(/\\s+/g, ' ').trim();
                if (/usado|0\\s*km/i.test(texto) && texto.length < 180) return texto;
            }
            return (e.getAttribute('aria-label') || '').trim();
        })"""
    )


def _indice(rotulos: list[str], versao_pedida: str | None) -> int | None:
    if versao_pedida is None:
        return 0 if len(rotulos) == 1 else None
    alvo = _normalizar(versao_pedida)
    exatos = [i for i, rotulo in enumerate(rotulos) if _normalizar(rotulo) == alvo]
    parciais = [i for i, rotulo in enumerate(rotulos) if alvo in _normalizar(rotulo)]
    candidatos = exatos or parciais
    return candidatos[0] if len(candidatos) == 1 else None


def _normalizar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip().casefold()


def _digitar(campo: Locator, texto: str) -> None:
    campo.click()
    campo.fill("")
    campo.press_sequentially(texto, delay=ATRASO_MS)
    campo.press("Tab")


def _digitar_moeda(campo: Locator, valor: Decimal) -> None:
    esperado = formatar_reais(valor).removeprefix("R$ ")
    campo.click()
    campo.fill("")
    campo.press_sequentially(digitos_centavos(valor), delay=ATRASO_MS)
    if campo.input_value() != esperado:
        raise ErroRobo(f"Valor ficou '{campo.input_value()}', esperado '{esperado}'")
    campo.press("Tab")


def _exigir_habilitado(elemento: Locator, mensagem: str) -> None:
    try:
        expect(elemento).to_be_enabled(timeout=10_000)
    except AssertionError as erro:
        raise ErroRobo(mensagem) from erro
