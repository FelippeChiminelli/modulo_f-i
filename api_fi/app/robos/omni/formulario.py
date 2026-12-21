"""CPF, telefone, placa e entrada no Omni+. Devolve as respostas da API; não segue para a proposta."""

import re
import time
from decimal import Decimal
from typing import Any

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, expect

from app.robos import orientacao as o
from app.robos.datas import digitos_nascimento
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel
from app.robos.omni import seletores as s
from app.robos.omni.respostas import Respostas, eh_analise_pendente
from app.robos.tela import aviso_visivel
from app.robos.teclado import digitar_moeda, digitar_texto
from app.robos.valores import celular_nacional

ESPERA_CPF_S = 90
ESPERA_ETAPA_S = 60
# Depois do valor, o Omni roda a análise do veículo e calcula as parcelas ("Preparando opções").
ESPERA_SIMULACAO_S = 120
ESPERA_RECALCULO_S = 30
RECUSA_PADRAO = "O Omni recusou o cliente na análise de crédito."
_DADOS_DA_PROPOSTA = re.compile(r"mais algumas informa|classe profissional", re.IGNORECASE)


def preencher_e_simular(pagina: Page, pedido: PedidoSimulacao) -> dict[str, Any]:
    """{"simulacao", "veiculo", "prazo", "vencimento"}, ou {"recusa": texto} se a análise barrar."""
    celular = _validar(pedido)
    respostas = Respostas(pagina)
    _abrir_simulacao(pagina)
    if not _informar_cpf(pagina, pedido.cpf, respostas):
        return _recusa(pagina)
    _informar_telefone(pagina, celular, pedido.data_nascimento)
    veiculo = _informar_placa(pagina, pedido.placa, respostas)
    simulacao = _simular(pagina, respostas)
    if simulacao is None:
        return _recusa(pagina)
    requisicao, dados = _ajustar_entrada(pagina, respostas, simulacao, pedido.entrada)
    return {"simulacao": dados, "veiculo": veiculo, "prazo": _prazo_selecionado(pagina),
            "vencimento": requisicao.get("firstDueDate")}


def _validar(pedido: PedidoSimulacao) -> str:
    celular = celular_nacional(pedido.telefone or "")
    if len(celular) != 11:
        raise ErroRobo(o.falta_do_cliente("O Omni", "o celular com DDD (11 dígitos)"))
    return celular


def _botao(pagina: Page, texto: str):
    return pagina.locator(s.BOTAO_VISIVEL, has_text=texto).last


def _abrir_simulacao(pagina: Page) -> None:
    pagina.locator(s.BOTAO, has_text=s.BOTAO_NOVA).click()
    pagina.locator(s.CDC).check(force=True)
    pagina.locator(s.PESSOA_FISICA).check(force=True)
    pagina.locator(s.BOTAO, has_text=s.BOTAO_AUTOMOVEIS).click()
    _botao(pagina, s.BOTAO_CONTINUAR).click()


def _informar_cpf(pagina: Page, cpf: str, respostas: Respostas) -> bool:
    """O CPF cria a proposta e dispara a análise do cliente. Se ele já tem proposta em
    andamento, o Omni pergunta se continua; sempre começa uma nova, sem mexer na antiga."""
    campo = pagina.locator(s.CPF).first
    digitar_texto(campo, re.sub(r"\D", "", cpf), "CPF")
    _botao(pagina, s.BOTAO_CONTINUAR).click()
    nova = pagina.locator(s.BOTAO_VISIVEL, has_text=s.BOTAO_NOVA_SIMULACAO)

    def chegou() -> bool:
        if nova.count():
            nova.first.click()
        return s.URL_TELEFONE in pagina.url

    return respostas.esperar(chegou, ESPERA_CPF_S, "da consulta do CPF")


def _informar_telefone(pagina: Page, celular: str, nascimento: str | None = None) -> None:
    """O Omni manda ao cliente, por WhatsApp, o convite do Open Finance.
    Em algumas propostas o mesmo passo pede a data de nascimento; sem ela o Continuar fica desligado."""
    digitar_texto(pagina.locator(s.TELEFONE), celular, "Telefone")
    _informar_nascimento(pagina, nascimento)
    botao = _botao(pagina, s.BOTAO_CONTINUAR)
    try:
        expect(botao).to_be_enabled(timeout=10_000)
    except AssertionError as erro:
        raise PortalIndisponivel("O Omni não liberou o Continuar depois do celular") from erro
    botao.click()
    pagina.wait_for_url(f"**{s.URL_VEICULO}", timeout=ESPERA_ETAPA_S * 1000)


def _informar_nascimento(pagina: Page, nascimento: str | None) -> None:
    campo = pagina.locator(s.NASCIMENTO)
    if not _visivel(campo):
        return
    atual = "".join(c for c in campo.first.input_value() if c.isdigit())
    if len(atual) == 8:
        return
    if not nascimento:
        raise ErroRobo(o.falta_do_cliente("O Omni", "a data de nascimento"))
    digitar_texto(campo.first, digitos_nascimento(nascimento), "Data de nascimento")


def _informar_placa(pagina: Page, placa: str, respostas: Respostas) -> dict[str, Any]:
    """O Continuar consulta a placa; a UF já vem com a da loja."""
    digitar_texto(pagina.locator(s.PLACA), placa, "Placa")
    antes = respostas.contar(s.API_PLACA)
    _botao(pagina, s.BOTAO_CONTINUAR).click()
    respostas.esperar(lambda: respostas.ultima(s.API_PLACA, antes) is not None, ESPERA_ETAPA_S, "da consulta da placa")
    _, consulta = respostas.ultima(s.API_PLACA, antes)
    if consulta.get("validationStatus") != "SUCCESS" or not consulta.get("vehicles"):
        raise _placa_recusada(consulta)
    pagina.wait_for_url(f"**{s.URL_VALOR}", timeout=ESPERA_ETAPA_S * 1000)
    return consulta["vehicles"][0]


def _placa_recusada(consulta: dict[str, Any]) -> ErroRobo:
    if consulta.get("validationStatus") == "PRODUCT_MISMATCH":
        falha = ErroRobo(f"O Omni classifica este veículo em outro tipo de produto. {o.OUTROS_BANCOS}")
        falha.mensagem_banco = (
            "O Omni classifica este veículo em outro tipo de produto (ex.: utilitário de carga). "
            "Simule pelo portal do Omni escolhendo o tipo certo."
        )
        return falha
    falha = ErroRobo(o.placa_nao_encontrada("O Omni"))
    mensagens = " ".join(m for m in consulta.get("messages") or [] if isinstance(m, str))
    falha.mensagem_banco = mensagens or "O Omni não encontrou esta placa. Confira a placa ou simule pelo portal."
    return falha


def _simular(pagina: Page, respostas: Respostas) -> dict[str, Any] | None:
    """O valor de venda é só leitura: o Omni simula pelo valor de cotação da placa.
    O Continuar desta etapa às vezes ignora o primeiro clique. Com a simulação já na tela,
    não clica de novo: o passo seguinte pede dados da proposta."""
    pagina.locator(s.VALOR_VEICULO).wait_for(state="visible")
    antes = respostas.contar(s.API_SIMULACAO)
    limite = time.monotonic() + ESPERA_SIMULACAO_S
    proximo_clique = 0.0
    while time.monotonic() < limite:
        simulacao = respostas.ultima(s.API_SIMULACAO, antes)
        no_valor = segue_no_valor(pagina.url, _pediu_dados_da_proposta(pagina), _no_passo_do_valor(pagina))
        if simulacao_ja_pronta(simulacao is not None, _visivel(pagina.locator(s.ENTRADA)), no_valor):
            return simulacao
        if respostas.recusa():
            return None
        pendente = aviso_visivel(pagina, (s.AVISO,))
        if eh_analise_pendente(pendente):
            falha = ErroRobo("O Omni não concluiu a análise deste cliente.")
            falha.mensagem_banco = pendente
            raise falha
        if time.monotonic() >= proximo_clique and no_valor and simulacao is None:
            _clicar_continuar(pagina)
            proximo_clique = time.monotonic() + 8
        pagina.wait_for_timeout(500)
    simulacao = respostas.ultima(s.API_SIMULACAO, antes)
    if simulacao is not None:
        return simulacao
    raise PortalIndisponivel("O Omni não passou da análise do veículo.")


def segue_no_valor(url: str, pediu_dados_da_proposta: bool, no_passo_do_valor: bool = False) -> bool:
    """Continuar só na etapa do valor. O passo da proposta, com a classe profissional, não é clicado."""
    return (s.URL_VALOR in url or no_passo_do_valor) and not pediu_dados_da_proposta


def _no_passo_do_valor(pagina: Page) -> bool:
    try:
        return pagina.get_by_text("Informe o valor de venda").first.is_visible()
    except ErroPlaywright:
        return False


def _clicar_continuar(pagina: Page) -> None:
    botao = _botao(pagina, s.BOTAO_CONTINUAR)
    if not _visivel(botao):
        return
    try:
        botao.click(timeout=5_000)
    except ErroPlaywright:
        try:
            botao.click(timeout=3_000, force=True)
        except ErroPlaywright:
            pass


def simulacao_ja_pronta(tem_resposta: bool, entrada_visivel: bool, no_valor: bool) -> bool:
    """A resposta da simulação já serve quando a entrada aparece ou a tela saiu do valor."""
    return tem_resposta and (entrada_visivel or not no_valor)


def _ajustar_entrada(pagina: Page, respostas: Respostas, simulacao: tuple, entrada: Decimal | None) -> tuple:
    """O Omni abre com 30% de entrada. Fora da faixa, usa o limite mais próximo; a leitura avisa."""
    requisicao, dados = simulacao
    detalhes = dados.get("paymentDetails") or {}
    if entrada is None or not detalhes or not _visivel(pagina.locator(s.ENTRADA)):
        return simulacao
    minimo = Decimal(str(detalhes.get("minDownPaymentAmount") or 0))
    maximo = Decimal(str(detalhes.get("maxDownPaymentAmount") or entrada))
    alvo = min(max(entrada, minimo), maximo)
    if alvo == Decimal(str(detalhes.get("downPayment") or 0)):
        return simulacao
    antes = respostas.contar(s.API_SIMULACAO)
    digitar_moeda(pagina.locator(s.ENTRADA), alvo, "Entrada")
    com_alvo = lambda requisicao: Decimal(str(requisicao.get("downPayment", -1))) == alvo  # noqa: E731
    respostas.esperar(lambda: respostas.achar(s.API_SIMULACAO, antes, com_alvo) is not None,
                      ESPERA_RECALCULO_S, "do recálculo da entrada")
    return respostas.achar(s.API_SIMULACAO, antes, com_alvo)


def _pediu_dados_da_proposta(pagina: Page) -> bool:
    try:
        return pagina.get_by_text(_DADOS_DA_PROPOSTA).first.is_visible()
    except ErroPlaywright:
        return False


def _visivel(alvo) -> bool:
    try:
        return alvo.count() > 0 and alvo.first.is_visible()
    except ErroPlaywright:
        return False


def _prazo_selecionado(pagina: Page) -> int | None:
    cartao = pagina.locator(s.PRAZO_SELECIONADO).first
    if cartao.count():
        achado = re.search(r"(\d+)\s*x", cartao.inner_text())
        if achado:
            return int(achado.group(1))
    try:
        resumo = pagina.get_by_text(re.compile(r"\d+\s*x\s+de\s+R\$", re.I)).first
        if not resumo.is_visible():
            return None
        achado = re.search(r"(\d+)\s*x", resumo.inner_text())
    except ErroPlaywright:
        return None
    return int(achado.group(1)) if achado else None


def _recusa(pagina: Page) -> dict[str, Any]:
    return {"recusa": aviso_visivel(pagina, (s.AVISO,)) or RECUSA_PADRAO}
