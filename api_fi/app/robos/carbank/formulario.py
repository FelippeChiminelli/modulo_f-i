"""Preenchimento do simulador do Carbank: cliente, placa, versão, valores e "Calcular"."""

import re
from typing import Any

from playwright.sync_api import Page

from app.robos.carbank import seletores as s
from app.robos.datas import digitos_nascimento
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel, VersaoAmbigua
from app.robos.teclado import digitar_moeda, digitar_texto, limpar_campo
from app.robos.valores import celular_nacional
from app.robos.versoes import indice_da_versao

ESPERA_CALCULO_MS = 90_000
ESPERA_VERSOES_MS = 15_000
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validar(pedido: PedidoSimulacao) -> None:
    if not pedido.nome:
        raise ErroRobo("O Carbank exige o nome do cliente.")
    if not _EMAIL.match(pedido.email or ""):
        raise ErroRobo("O Carbank exige o e-mail do cliente.")
    if not pedido.data_nascimento:
        raise ErroRobo("O Carbank exige a data de nascimento do cliente.")
    if len(celular_nacional(pedido.telefone or "")) != 11:
        raise ErroRobo("O Carbank exige o celular do cliente com DDD.")
    if not pedido.quilometragem:
        raise ErroRobo("O Carbank exige a quilometragem do veículo.")
    if pedido.entrada is not None and pedido.entrada >= pedido.valor_veiculo:
        raise ErroRobo("A entrada precisa ser menor que o valor do veículo.")


def preencher_e_calcular(pagina: Page, pedido: PedidoSimulacao) -> dict[str, Any]:
    """Devolve o JSON da simulação criada pelo "Calcular" (com a pré-análise do Aprova+)."""
    _ligar_pre_analise(pagina)
    _preencher_cliente(pagina, pedido)
    _buscar_placa(pagina, pedido.placa)
    digitar_texto(pagina.locator(s.QUILOMETRAGEM), str(pedido.quilometragem), "Quilometragem")
    _escolher_versao(pagina, pedido.versao)
    digitar_moeda(pagina.locator(s.VALOR_VEICULO), pedido.valor_veiculo, "Valor do veículo")
    if pedido.entrada is not None:
        digitar_moeda(pagina.locator(s.VALOR_ENTRADA), pedido.entrada, "Entrada")
    _conferir_erros(pagina)
    return _calcular(pagina)


def _ligar_pre_analise(pagina: Page) -> None:
    # Em algumas lojas o simulador mostra o #flagPreAnalise duas vezes.
    for caixa in pagina.locator(s.PRE_ANALISE).all():
        if not caixa.is_checked():
            caixa.click(force=True)


def _preencher_cliente(pagina: Page, pedido: PedidoSimulacao) -> None:
    _digitar_livre(pagina.locator(s.NOME), pedido.nome or "", "Nome")
    _digitar_livre(pagina.locator(s.EMAIL), pedido.email or "", "E-mail")
    digitar_texto(pagina.locator(s.CPF), pedido.cpf, "CPF")
    digitar_texto(pagina.locator(s.NASCIMENTO), digitos_nascimento(pedido.data_nascimento or ""), "Data de nascimento")
    digitar_texto(pagina.locator(s.CELULAR), celular_nacional(pedido.telefone or ""), "Celular")


def _digitar_livre(campo, texto: str, nome: str) -> None:
    """Nome e e-mail podem ter acento: a digitação por texto aceita qualquer caractere."""
    esperado = " ".join(texto.split())
    for _ in range(2):
        limpar_campo(campo)
        campo.press_sequentially(esperado, delay=30)
        if campo.input_value().strip().casefold() == esperado.casefold():
            campo.press("Tab")
            return
    raise PortalIndisponivel(f"{nome} ficou com {len(campo.input_value())} caracteres, esperado {len(esperado)}")


def _buscar_placa(pagina: Page, placa: str) -> None:
    with pagina.expect_response(lambda r: s.API_PLACA in r.url) as resposta:
        digitar_texto(pagina.locator(s.PLACA), placa, "Placa")
    corpo = _json(resposta.value)
    if resposta.value.status >= 400 or not corpo.get("ListaDescricaoMolicar"):
        falha = ErroRobo("O Carbank não encontrou o veículo pela placa.")
        falha.mensagem_banco = _mensagem_api(corpo)
        raise falha


def _escolher_versao(pagina: Page, versao: str | None) -> None:
    pagina.locator(s.VERSAO_ABRIR).click()
    opcoes = pagina.locator(s.VERSAO_OPCAO)
    opcoes.first.wait_for(state="visible", timeout=ESPERA_VERSOES_MS)
    textos = [" ".join(t.split()) for t in opcoes.all_inner_texts()]
    alvo = indice_da_versao(textos, versao)
    if alvo is None:
        raise VersaoAmbigua(list(dict.fromkeys(t for t in textos if t)))
    opcoes.nth(alvo).click()


def _conferir_erros(pagina: Page) -> None:
    erros = [" ".join(t.split()) for t in pagina.locator(s.ERRO_CAMPO).all_inner_texts()]
    erros = [e for e in dict.fromkeys(erros) if e]
    if erros:
        raise ErroRobo(f"O Carbank recusou os dados: {'; '.join(erros)}")


def _calcular(pagina: Page) -> dict[str, Any]:
    with pagina.expect_response(
        lambda r: s.API_SIMULACAO in r.url and r.request.method == "POST", timeout=ESPERA_CALCULO_MS
    ) as resposta:
        pagina.get_by_role("button", name=s.BOTAO_CALCULAR, exact=True).click()
    corpo = _json(resposta.value)
    if resposta.value.status >= 500:
        raise PortalIndisponivel(f"O Carbank falhou ao calcular (HTTP {resposta.value.status})")
    if resposta.value.status >= 400:
        falha = ErroRobo("O Carbank recusou a simulação.")
        falha.mensagem_banco = _mensagem_api(corpo)
        raise falha
    return corpo


def _json(resposta) -> dict[str, Any]:
    try:
        corpo = resposta.json()
    except Exception:
        return {}
    return corpo if isinstance(corpo, dict) else {}


def _mensagem_api(corpo: dict[str, Any]) -> str | None:
    for chave in ("Mensagem", "Message", "mensagem", "message", "error_description"):
        valor = corpo.get(chave)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()[:500]
    return None
