"""Cliente, bem e entrada no BBC. Devolve o JSON da última simulação; não segue para a proposta."""

import re
import time
from decimal import Decimal
from typing import Any

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, Response

from app.robos import orientacao as o
from app.robos.bbc import seletores as s
from app.robos.bbc.veiculo import escolher_veiculo
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel
from app.robos.tela import aviso_visivel
from app.robos.teclado import digitar_moeda, digitar_texto
from app.robos.valores import celular_nacional

ESPERA_ETAPA_S = 40
_SEM_OFERTA = re.compile(r"n[ãa]o existem ofertas", re.IGNORECASE)
_FRASE_SEM_OFERTA = "Neste momento, não existem ofertas para este cliente."
_SEM_CONDICOES = re.compile(r"n[ãa]o h[áa] condi[cç][oõ]es comerciais", re.IGNORECASE)
_FRASE_SEM_CONDICOES = "Não há condições comerciais para essa proposta"
# O Avançar dos bens cria o rascunho e calcula as parcelas antes de abrir a tela.
ESPERA_SIMULACAO_MS = 90_000


def recusa_na_simulacao(pagina: Page) -> str | None:
    """O toast de rascunho não é recusa; a frase na tela de condições é."""
    try:
        if pagina.get_by_text(_SEM_CONDICOES).first.is_visible():
            return _FRASE_SEM_CONDICOES
    except ErroPlaywright:
        return None
    return None


def preencher_e_simular(pagina: Page, pedido: PedidoSimulacao) -> dict[str, Any]:
    """JSON da simulação, ou {"aviso": texto} se o banco parar no cliente."""
    _validar(pedido)
    pagina.get_by_role("button", name=s.BOTAO_NOVA).click()
    aviso = _informar_cliente(pagina, pedido)
    if aviso:
        return {"aviso": aviso}
    pagina.get_by_role("button", name=s.BOTAO_ADICIONAR, exact=True).click()
    escolher_veiculo(pagina, pedido)
    _voltar_aos_bens(pagina, pedido)
    _escolher_uf(pagina, pedido.uf_licenciamento or "")
    dados = _apos_simular(pagina, _simular(pagina, lambda: pagina.get_by_role("button", name=s.BOTAO_AVANCAR).click()))
    if "aviso" in dados or not dados.get("installments"):
        return dados
    dados = _ajustar_entrada(pagina, dados, pedido.entrada)
    return _apos_simular(pagina, dados)


def _validar(pedido: PedidoSimulacao) -> None:
    if len(celular_nacional(pedido.telefone or "")) < 10:
        raise ErroRobo(o.falta_do_cliente("O BBC", "o celular com DDD"))
    if pedido.entrada is not None and pedido.entrada >= pedido.valor_veiculo:
        raise ErroRobo(o.ENTRADA_MAIOR_QUE_VALOR)


def _informar_cliente(pagina: Page, pedido: PedidoSimulacao) -> str | None:
    campo_cpf = pagina.locator(s.CPF)
    campo_cpf.wait_for(state="visible")
    digitar_texto(campo_cpf, pedido.cpf, "CPF")
    digitar_texto(pagina.locator(s.CELULAR), celular_nacional(pedido.telefone or ""), "Celular")
    return _avancar_cliente(pagina)


def _avancar_cliente(pagina: Page) -> str | None:
    """Avançar consulta o cliente (pré-análise). Devolve o aviso se o banco parar aqui."""
    pagina.get_by_role("button", name=s.BOTAO_AVANCAR).click()
    bens = pagina.get_by_text(s.SUBTOTAL)
    limite = time.monotonic() + ESPERA_ETAPA_S
    while time.monotonic() < limite:
        if bens.is_visible():
            return None
        recusa = _recusa_do_cliente(pagina)
        if recusa:
            return recusa
        aviso = aviso_visivel(pagina, (s.AVISO,))
        if aviso:
            return aviso
        pagina.wait_for_timeout(500)
    recusa = _recusa_do_cliente(pagina)
    if recusa:
        return recusa
    raise PortalIndisponivel("O BBC não passou da tela do cliente.")


def _recusa_do_cliente(pagina: Page) -> str | None:
    """O diálogo não usa o alerta que o robô lia; a frase na tela já é a recusa."""
    try:
        if pagina.get_by_text(_SEM_OFERTA).first.is_visible():
            return _FRASE_SEM_OFERTA
    except ErroPlaywright:
        return None
    return None


def _voltar_aos_bens(pagina: Page, pedido: PedidoSimulacao) -> None:
    """Em lojas sem decisômetro, o portal volta à tela do cliente (já preenchida) depois do bem."""
    digitar_moeda(pagina.locator(s.VALOR_VENDA), pedido.valor_veiculo, "Valor da venda")
    pagina.get_by_role("button", name=s.BOTAO_CONFIRMAR_BEM, exact=True).click()
    bens, cliente = pagina.get_by_text(s.SUBTOTAL), pagina.locator(s.CPF)
    bens.or_(cliente).first.wait_for(state="visible")
    if not bens.is_visible():
        aviso = _avancar_cliente(pagina)
        if aviso:
            raise ErroRobo(f"O BBC não aceitou os dados do cliente: {aviso}. {o.NO_LEAD}")


def _escolher_uf(pagina: Page, uf: str) -> None:
    campo = pagina.locator(s.UF).last
    if not uf or campo.inner_text().strip().upper() == uf.upper():
        return
    campo.click()
    pagina.get_by_role("option", name=uf.upper(), exact=True).click()


def _apos_simular(pagina: Page, dados: dict[str, Any]) -> dict[str, Any]:
    """Sem parcelas, espera a frase de recusa aparecer antes de tratar como falha do portal."""
    recusa = recusa_na_simulacao(pagina)
    if recusa:
        return {"aviso": recusa}
    if dados.get("installments"):
        return dados
    pagina.wait_for_timeout(1_000)
    recusa = recusa_na_simulacao(pagina)
    return {"aviso": recusa} if recusa else dados


def _ajustar_entrada(pagina: Page, dados: dict[str, Any], entrada: Decimal | None) -> dict[str, Any]:
    """O BBC abre na entrada mínima. Fora da faixa, usa o limite mais próximo; a leitura avisa."""
    if entrada is None:
        return dados
    minimo, maximo = Decimal(str(dados["minValue"])), Decimal(str(dados["maxValue"]))
    alvo = min(max(entrada, minimo), maximo)
    if alvo == Decimal(str(dados.get("downPaymentValue") or 0)):
        return dados
    return _simular(pagina, lambda: digitar_moeda(pagina.locator(s.ENTRADA), alvo, "Entrada"))


def _simular(pagina: Page, acao) -> dict[str, Any]:
    with pagina.expect_response(_e_simulacao, timeout=ESPERA_SIMULACAO_MS) as resposta:
        acao()
    return _corpo(resposta.value)


def _e_simulacao(resposta: Response) -> bool:
    return resposta.request.method == "POST" and resposta.url.endswith(s.API_SIMULACAO)


def _corpo(resposta: Response) -> dict[str, Any]:
    try:
        corpo = resposta.json()
    except Exception as erro:
        raise PortalIndisponivel(f"O BBC respondeu a simulação sem dados (HTTP {resposta.status}).") from erro
    if resposta.status >= 400:
        mensagem = corpo.get("message") if isinstance(corpo, dict) else None
        falha = ErroRobo("O BBC recusou a simulação. Veja o motivo do banco e, se for algum dado, corrija e simule de novo.")
        falha.mensagem_banco = mensagem if isinstance(mensagem, str) else None
        raise falha
    return corpo
