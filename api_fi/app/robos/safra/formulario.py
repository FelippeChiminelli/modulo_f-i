"""Preenchimento do simulador PF do Safra: cliente, veículo pela placa, valores e "SIMULAR"."""

import re
from typing import Any

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos.json_portal import json_da_resposta, mensagem_da_api
from app.robos.modelos import CadastroLoja, ErroRobo, PedidoSimulacao, PortalIndisponivel
from app.robos.safra import seletores as s
from app.robos.safra.versao import (
    escolher_versao,
    indice_mais_proximo,
    opcoes_reais,
    pedir_versao_se_em_branco,
    versao_para_escolher,
)
from app.robos.teclado import digitar_moeda, digitar_texto
from app.robos.valores import celular_nacional

ESPERA_CONSULTA_MS = 45_000
ESPERA_SIMULACAO_MS = 120_000
# Campos que o Safra passa a exigir quando o Serasa não completa o cadastro do cliente.
_DADOS_COMPLEMENTARES = {
    "isDataNascimentoRequired": "data de nascimento",
    "isRendaRequired": "renda",
    "isEnderecoManual": "endereço",
    "isDadosComplementaresRequired": "dados complementares",
    "isAvalistaRequired": "avalista",
}


def validar(pedido: PedidoSimulacao) -> None:
    if len(celular_nacional(pedido.telefone or "")) != 11:
        raise ErroRobo(o.falta_do_cliente("O Safra", "o celular com DDD"))
    if not pedido.entrada:
        raise ErroRobo("O Safra exige o valor de entrada. Informe a entrada na negociação e simule de novo.")
    if pedido.entrada >= pedido.valor_veiculo:
        raise ErroRobo(o.ENTRADA_MAIOR_QUE_VALOR)


def preencher_e_simular(pagina: Page, pedido: PedidoSimulacao) -> tuple[dict[str, Any], dict[str, Any]]:
    """Devolve o JSON do Farol Turbo e o veículo escolhido (item de /Veiculo/ObterDadosVeiculo)."""
    _preencher_cliente(pagina, pedido)
    pagina.locator(s.USADO).click()
    veiculo = _buscar_placa(pagina, pedido)
    digitar_moeda(pagina.locator(s.VALOR_VEICULO), pedido.valor_veiculo, "Valor do veículo")
    if pedido.entrada:
        digitar_moeda(pagina.locator(s.VALOR_ENTRADA), pedido.entrada, "Entrada")
    return _simular(pagina), veiculo


def _preencher_cliente(pagina: Page, pedido: PedidoSimulacao) -> None:
    with pagina.expect_response(lambda r: s.API_SERASA in r.url, timeout=ESPERA_CONSULTA_MS) as resposta:
        digitar_texto(pagina.locator(s.CPF), pedido.cpf, "CPF")
    cadastro = json_da_resposta(resposta.value)
    if resposta.value.status >= 500:
        raise PortalIndisponivel(f"O Safra falhou ao consultar o CPF (HTTP {resposta.value.status})")
    if cadastro.get("isClienteMenor"):
        raise ErroRobo("O Safra recusou o CPF: o cliente é menor de idade. Confira a data de nascimento no lead.")
    faltando = [nome for chave, nome in _DADOS_COMPLEMENTARES.items() if cadastro.get(chave)]
    if faltando:
        raise ErroRobo(f"O Safra pediu {', '.join(faltando)} do cliente, que o robô ainda não preenche. Simule este cliente direto no portal do Safra. {o.SUPORTE}")
    digitar_texto(pagina.locator(s.CELULAR), celular_nacional(pedido.telefone or ""), "Celular")


def _buscar_placa(pagina: Page, pedido: PedidoSimulacao) -> dict[str, Any]:
    with pagina.expect_response(lambda r: s.API_VEICULO in r.url, timeout=ESPERA_CONSULTA_MS) as resposta:
        digitar_texto(pagina.locator(s.PLACA), pedido.placa, "Placa")
    try:
        opcoes = resposta.value.json()
    except Exception:
        opcoes = None
    if resposta.value.status >= 500:
        raise PortalIndisponivel(f"O Safra falhou ao consultar a placa (HTTP {resposta.value.status})")
    if not isinstance(opcoes, list) or not opcoes:
        falha = ErroRobo(o.placa_nao_encontrada("O Safra"))
        falha.mensagem_banco = mensagem_da_api(opcoes) if isinstance(opcoes, dict) else None
        raise falha
    textos = [" ".join(str(item.get("descricao") or "").split()) for item in opcoes]
    escolhida = escolher_versao(pagina, versao_para_escolher(pedido.versao, textos))
    pedir_versao_se_em_branco(pagina, opcoes_reais(textos))
    if len(opcoes) == 1:
        return opcoes[0]
    return opcoes[indice_mais_proximo(textos, escolhida)]


def indice_do_agente(opcoes: list[str]) -> int | None:
    """A primeira opção de verdade. "Selecione..." e lista vazia não contam."""
    validas = [
        i for i, texto in enumerate(opcoes)
        if texto.strip() and "selecione" not in texto.casefold() and "no items" not in texto.casefold()
    ]
    return validas[0] if validas else None


def _garantir_agente(pagina: Page) -> None:
    """Sem agente certificado o Safra não dispara o Farol e a espera de 2 minutos virava instabilidade."""
    select = _select_do_agente(pagina)
    if select is None or not _select_em_branco(select):
        return
    select.locator(".ng-select-container").click()
    opcoes = pagina.locator(".ng-dropdown-panel .ng-option")
    try:
        opcoes.first.wait_for(state="visible", timeout=8_000)
    except ErroPlaywright as erro:
        pagina.keyboard.press("Escape")
        raise _sem_agente() from erro
    textos = [" ".join(t.split()) for t in opcoes.all_inner_texts()]
    indice = indice_do_agente(textos)
    if indice is None:
        pagina.keyboard.press("Escape")
        raise _sem_agente()
    opcoes.nth(indice).click()
    pagina.wait_for_timeout(400)
    if _select_em_branco(select):
        raise _sem_agente()


def _select_do_agente(pagina: Page):
    rotulo = pagina.get_by_text(re.compile(r"agente certificado", re.I))
    if rotulo.count() == 0:
        return None
    select = rotulo.first.locator("xpath=following::ng-select[1]")
    return select.first if select.count() else None


def _select_em_branco(select) -> bool:
    try:
        texto = " ".join(select.inner_text().split()).casefold()
    except ErroPlaywright:
        return False
    return "selecione" in texto


def _sem_agente() -> CadastroLoja:
    return CadastroLoja(
        "O Safra exige um agente certificado e este login não tem nenhum na lista. "
        "Peça ao Safra para vincular o agente à loja."
    )


def _simular(pagina: Page) -> dict[str, Any]:
    _garantir_agente(pagina)
    pedir_versao_se_em_branco(pagina)

    def fim(resposta) -> bool:
        return s.API_FAROL in resposta.url or (s.API_SALVAR in resposta.url and resposta.status >= 400)

    with pagina.expect_response(fim, timeout=ESPERA_SIMULACAO_MS) as resposta:
        pagina.get_by_role("button", name=s.BOTAO_SIMULAR).first.click()
    corpo = json_da_resposta(resposta.value)
    if resposta.value.status >= 500:
        raise PortalIndisponivel(f"O Safra falhou ao simular (HTTP {resposta.value.status})")
    if resposta.value.status >= 400:
        falha = ErroRobo("O Safra recusou a simulação. Veja o motivo do banco e, se for algum dado, corrija e simule de novo.")
        falha.mensagem_banco = mensagem_da_api(corpo)
        raise falha
    return corpo
