"""Preenche placa, versão e valores no simulador PF do Itaú.

Para antes de "Enviar proposta".
"""

import logging
import re
import time
from decimal import Decimal

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Locator, Page, expect

from app.robos import orientacao as o
from app.robos.itau import seletores as s
from app.robos.modelos import ErroRobo, PedidoSimulacao, VersaoAmbigua
from app.robos.tela import aviso_visivel
from app.robos.teclado import digitar_moeda, digitar_texto

log = logging.getLogger(__name__)

ESPERA_VERSAO_MS = 15_000
# O Itaú trata R$ 0,00 como campo vazio e não libera o Simular; abaixo da mínima ele sobe a entrada sozinho.
ENTRADA_SEM_VALOR = Decimal("1.00")


def preencher_veiculo(pagina: Page, pedido: PedidoSimulacao) -> None:
    pagina.get_by_role("tab", name=s.ABA_PLACA).click()
    pagina.locator(s.USADO).click()
    digitar_texto(pagina.locator(s.PLACA), pedido.placa.upper().replace("-", ""), "Placa")
    buscar = pagina.get_by_role("button", name=s.BOTAO_BUSCAR)
    _exigir_habilitado(buscar, "O Itaú não liberou a busca da placa")
    aviso_antes = aviso_visivel(pagina, s.AVISOS_VEICULO)
    buscar.click()
    _escolher_versao(pagina, pedido.versao, aviso_antes)
    digitar_moeda(pagina.locator(s.VALOR).first, pedido.valor_veiculo, "Valor do veículo")
    digitar_moeda(pagina.locator(s.ENTRADA).first, pedido.entrada or ENTRADA_SEM_VALOR, "Entrada")


def _escolher_versao(pagina: Page, versao_pedida: str | None, aviso_antes: str | None) -> None:
    """Espera a lista de versões. Um aviso vazio que já estava na tela não é falha da busca.

    Placa de versão única não mostra lista; o botão Simular confirma o veículo preenchido.
    """
    radios = pagina.locator(s.VERSAO)
    limite = time.monotonic() + ESPERA_VERSAO_MS / 1000
    while time.monotonic() < limite:
        if radios.count() > 0:
            break
        aviso = aviso_novo(aviso_visivel(pagina, s.AVISOS_VEICULO), aviso_antes)
        if aviso:
            falha = ErroRobo(o.placa_nao_encontrada("O Itaú"))
            falha.mensagem_banco = aviso
            raise falha
        pagina.wait_for_timeout(400)
    else:
        log.warning("Itaú sem lista de versões após buscar a placa; tela: %s", diagnostico_da_tela(pagina))
        return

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


def aviso_novo(atual: str | None, anterior: str | None) -> str | None:
    """Mensagem que apareceu depois da busca. Aviso vazio ou que já estava na tela não conta."""
    if not atual or atual == anterior:
        return None
    return atual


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


def _exigir_habilitado(elemento: Locator, mensagem: str) -> None:
    try:
        expect(elemento).to_be_enabled(timeout=10_000)
    except AssertionError as erro:
        raise ErroRobo(mensagem) from erro
