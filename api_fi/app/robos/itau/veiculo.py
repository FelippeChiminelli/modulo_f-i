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
ESPERA_BUSCA_MS = 20_000
ESPERA_VERSAO_MS = 10_000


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
    aviso = pagina.locator(", ".join(s.AVISOS_VEICULO))
    # O campo de valor já existe antes da busca, então não serve de sinal: espera a busca
    # terminar e só então procura a lista de versões ou o aviso do portal.
    try:
        pagina.wait_for_load_state("networkidle", timeout=ESPERA_BUSCA_MS)
    except TempoEsgotado:
        pass
    try:
        radios.first.or_(aviso.first).wait_for(timeout=ESPERA_VERSAO_MS)
    except TempoEsgotado:
        # Pode ser placa de versão única já preenchida pelo portal; o botão Simular confirma.
        log.warning("Itaú sem lista de versões após buscar a placa; tela: %s", diagnostico_da_tela(pagina))
        return

    if radios.count() == 0:
        falha = ErroRobo("O Itaú não encontrou o veículo pela placa")
        falha.mensagem_banco = aviso_visivel(pagina, s.AVISOS_VEICULO)
        raise falha

    rotulos = _rotulos(radios)
    indice = _indice(rotulos, versao_pedida)
    if indice is None:
        raise VersaoAmbigua(rotulos)
    radios.nth(indice).click()
    pagina.locator(s.VALOR).first.wait_for()


def diagnostico_da_tela(pagina: Page) -> dict[str, list[str]]:
    """Campos do formulário e quais o portal marca como inválidos, para ajustar o robô pelo log.

    Só nomes de campos e mensagens de validação do portal: nenhum valor digitado vai para o log.
    """
    try:
        return pagina.evaluate(
            """() => {
                const nome = e => e.tagName.toLowerCase() + ':' +
                    (e.getAttribute('formcontrolname') || e.dataset.cy || e.getAttribute('name') || e.id || '?');
                const unicos = lista => [...new Set(lista)];
                return {
                    data_cy: unicos([...document.querySelectorAll('[data-cy]')].map(e => e.dataset.cy)),
                    campos: unicos([...document.querySelectorAll('[formcontrolname]')].map(nome)),
                    invalidos: unicos([...document.querySelectorAll('.ng-invalid:not(form)')].map(nome)),
                    radios: unicos([...document.querySelectorAll('input[type=radio], mat-radio-button, [role=radio]')]
                        .map(e => nome(e) + (e.checked || e.getAttribute('aria-checked') === 'true' ? '(marcado)' : ''))),
                    mensagens: unicos([...document.querySelectorAll('mat-error, [role=alert], [class*=error]')]
                        .map(e => (e.innerText || '').replace(/\\s+/g, ' ').trim()).filter(t => t && t.length < 200)),
                };
            }"""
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
