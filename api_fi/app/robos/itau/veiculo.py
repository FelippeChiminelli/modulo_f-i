"""Preenche placa, versão e valores no simulador PF do Itaú.

Para antes de "Enviar proposta".
"""

import logging
import re
from decimal import Decimal

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Locator, Page, expect
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos.itau import seletores as s
from app.robos.modelos import ErroRobo, PedidoSimulacao, VersaoAmbigua
from app.robos.tela import aviso_visivel
from app.robos.valores import digitos_centavos, formatar_reais

log = logging.getLogger(__name__)

ATRASO_MS = 40
ESPERA_VERSAO_MS = 30_000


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
    valor = pagina.locator(s.VALOR).first
    aviso = pagina.locator(", ".join(s.AVISOS_VEICULO))
    try:
        radios.first.or_(valor).or_(aviso.first).wait_for(timeout=ESPERA_VERSAO_MS)
    except TempoEsgotado as erro:
        log.warning("Itaú sem versões após buscar a placa; elementos na tela: %s", _elementos_da_tela(pagina))
        raise ErroRobo("A placa não trouxe versões no Itaú") from erro

    if radios.count() == 0:
        mensagem = aviso_visivel(pagina, s.AVISOS_VEICULO)
        if mensagem:
            falha = ErroRobo("O Itaú não encontrou o veículo pela placa")
            falha.mensagem_banco = mensagem
            raise falha
        # Placa com uma única versão: o portal já preenche e libera o valor do veículo.
        return

    rotulos = _rotulos(radios)
    indice = _indice(rotulos, versao_pedida)
    if indice is None:
        raise VersaoAmbigua(rotulos)
    radios.nth(indice).click()
    pagina.locator(s.VALOR).first.wait_for()


def _elementos_da_tela(pagina: Page) -> dict[str, list[str]]:
    """Atributos data-cy e formcontrolname presentes, para ajustar seletores pelo log.

    Só nomes de atributos do portal: nenhum dado do cliente vai para o log.
    """
    try:
        return pagina.evaluate(
            """() => ({
                data_cy: [...new Set([...document.querySelectorAll('[data-cy]')].map(e => e.dataset.cy))],
                formcontrolname: [...new Set([...document.querySelectorAll('[formcontrolname]')]
                    .map(e => e.tagName.toLowerCase() + ':' + e.getAttribute('formcontrolname')))],
            })"""
        )
    except ErroPlaywright:
        return {}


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
