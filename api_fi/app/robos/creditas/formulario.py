"""Percorre as etapas da Creditas até as parcelas. Não inicia o financiamento."""

import re
import time
from decimal import Decimal

from playwright.sync_api import Page
from playwright.sync_api import Error as ErroPlaywright

from app.robos import orientacao as o
from app.robos.creditas import seletores as s
from app.robos.creditas.leitura import minimo_da_entrada
from app.robos.creditas.modelo import escolher_modelo
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel
from app.robos.teclado import pressionar_tecla, digitar_texto
from app.robos.valores import formatar_reais, ler_reais

ESPERA_ETAPA_MS = 20_000
_PARCELA = re.compile(r"\d+x de R\$", re.IGNORECASE)


def preencher_e_simular(pagina: Page, pedido: PedidoSimulacao) -> str:
    if not pedido.uf_licenciamento:
        raise ErroRobo(o.SEM_UF)
    if pedido.entrada is not None and pedido.entrada >= pedido.valor_veiculo:
        raise ErroRobo(o.ENTRADA_MAIOR_QUE_VALOR)
    _fechar_pesquisa(pagina)
    pagina.get_by_role("button", name=s.BOTAO_NOVA).click()
    recusa = _informar_cpf(pagina, pedido.cpf)
    if recusa:
        return recusa
    modelo = _informar_veiculo(pagina, pedido)
    recusa = _recusa_na_tela(pagina)
    if recusa:
        return recusa
    return _condicoes(pagina, pedido, modelo)


def _informar_cpf(pagina: Page, cpf: str) -> str | None:
    """Devolve o aviso da Creditas quando ela recusa o CPF já nesta etapa."""
    campo = pagina.locator(s.CPF)
    campo.wait_for(state="visible", timeout=ESPERA_ETAPA_MS)
    digitar_texto(campo, cpf, "CPF")
    try:
        _continuar(pagina, "**/pre-qualificacao", "A Creditas não abriu os dados do veículo.")
    except ErroRobo:
        recusa = _recusa_na_tela(pagina)
        if recusa:
            return recusa
        raise
    return _recusa_na_tela(pagina)


def _informar_veiculo(pagina: Page, pedido: PedidoSimulacao) -> str:
    placa = pagina.locator(s.PLACA)
    placa.wait_for(state="visible", timeout=ESPERA_ETAPA_MS)
    digitar_texto(placa, pedido.placa, "Placa")
    modelo = escolher_modelo(pagina, pedido.versao)
    _escolher_estado(pagina, pedido.uf_licenciamento or "")
    _fechar_pesquisa(pagina)
    _digitar_reais(pagina.locator(s.PRECO), pedido.valor_veiculo, "Valor de venda", apagar=False)
    pagina.locator(s.MOTORISTA_NAO).check(force=True)
    try:
        _continuar(pagina, "**/simulacao", "A Creditas não abriu as condições da simulação.")
    except ErroRobo:
        if _recusa_na_tela(pagina):
            return modelo
        raise
    return modelo


def _recusa_na_tela(pagina: Page) -> str | None:
    """A recusa do CPF pode aparecer na primeira etapa ou já na tela da simulação."""
    try:
        recusa = pagina.get_by_text(s.RECUSA_CPF)
        if recusa.count() and recusa.first.is_visible():
            return " ".join(recusa.first.inner_text().split())
    except ErroPlaywright:
        return None
    return None


def _condicoes(pagina: Page, pedido: PedidoSimulacao, modelo: str) -> str:
    recusa = _recusa_na_tela(pagina)
    if recusa:
        return recusa
    entrada = pagina.locator(s.ENTRADA)
    try:
        entrada.wait_for(state="visible", timeout=25_000)
    except ErroPlaywright:
        recusa = _recusa_na_tela(pagina)
        if recusa:
            return recusa
        raise
    _fechar_pesquisa(pagina)
    try:
        antes = _esperar_rotulo(pagina)
    except ErroPlaywright:
        recusa = _recusa_na_tela(pagina)
        if recusa:
            return recusa
        raise
    if pedido.entrada is not None and _valor_reais(entrada.input_value()) != pedido.entrada.quantize(Decimal("1")):
        _digitar_reais(entrada, pedido.entrada, "Entrada", apagar=True)
        minimo = _esperar_recalculo(pagina, antes, pedido.entrada)
        if minimo is not None:
            # Abaixo do mínimo a Creditas não recalcula; simula com o mínimo e avisa o vendedor.
            _digitar_reais(entrada, minimo, "Entrada", apagar=True)
            _esperar_rotulo(pagina)
    texto = _texto_da_tela(pagina, modelo)
    return f"{texto}\nEntrada pedida: {formatar_reais(pedido.entrada)}" if pedido.entrada is not None else texto


def _continuar(pagina: Page, url: str, falha: str) -> None:
    _fechar_pesquisa(pagina)
    pagina.get_by_role("button", name=s.BOTAO_CONTINUAR).click()
    try:
        pagina.wait_for_url(url, timeout=ESPERA_ETAPA_MS)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(falha) from erro


def _escolher_estado(pagina: Page, uf: str) -> None:
    nome = s.ESTADOS.get(uf.strip().upper())
    if not nome:
        raise ErroRobo(f"Informe a UF de licenciamento com a sigla, por exemplo SC. {o.NA_SIMULACAO}")
    campo = pagina.locator(s.UF)
    if nome.casefold() in (campo.input_value() or "").casefold():
        return
    _fechar_pesquisa(pagina)
    campo.click()
    pagina.wait_for_timeout(400)
    try:
        pagina.get_by_text(nome, exact=True).click(timeout=8_000)
    except ErroPlaywright as erro:
        raise ErroRobo(f"A Creditas não aceita licenciamento em {nome}. {o.OUTROS_BANCOS}") from erro
    if nome.casefold() not in (campo.input_value() or "").casefold():
        raise ErroRobo(f"A Creditas não aceita licenciamento em {nome}. {o.OUTROS_BANCOS}")


def _digitar_reais(campo, valor: Decimal, nome: str, apagar: bool) -> None:
    """A máscara trata os dígitos como reais. 80900 vira R$ 80.900, não centavos."""
    esperado = valor.quantize(Decimal("1"))
    for _ in range(2):
        if apagar:
            _apagar_reais(campo)
            campo.page.wait_for_timeout(1_200)
        campo.click(force=True)
        for digito in str(int(esperado)):
            pressionar_tecla(campo, digito)
        if _valor_reais(campo.input_value()) == esperado:
            return
        apagar = True
    raise PortalIndisponivel(f"{nome} ficou '{campo.input_value()}', esperado '{formatar_reais(esperado)}'")


def _apagar_reais(campo) -> None:
    """Control+A não limpa esta máscara: os dígitos novos se grudam nos antigos."""
    campo.click(force=True)
    for _ in range(16):
        if _valor_reais(campo.input_value()) in (None, Decimal(0)):
            return
        campo.press("Backspace")
        campo.page.wait_for_timeout(30)
    raise PortalIndisponivel("Não consegui limpar o valor na Creditas.")


def _esperar_rotulo(pagina: Page) -> str:
    pagina.locator(s.PARCELA_48).wait_for(state="attached", timeout=25_000)
    limite = time.monotonic() + 25
    ultimo = ""
    repetido = 0
    while time.monotonic() < limite:
        texto = _rotulo_48(pagina)
        if texto == ultimo and _PARCELA.search(texto):
            repetido += 1
            if repetido >= 2:
                return texto
        else:
            ultimo = texto
            repetido = 0
        pagina.wait_for_timeout(700)
    raise PortalIndisponivel("A Creditas demorou para mostrar as parcelas")


def _esperar_recalculo(pagina: Page, anterior: str, pedida: Decimal) -> Decimal | None:
    """None quando as parcelas mudaram; o mínimo da Creditas quando a entrada ficou abaixo dele."""
    limite = time.monotonic() + 15
    while time.monotonic() < limite:
        corpo = _corpo(pagina)
        if "entrada deve ser" in corpo.casefold():
            raise ErroRobo(o.ENTRADA_MAIOR_QUE_VALOR)
        minimo = minimo_da_entrada(" ".join(corpo.split()))
        if minimo is not None and pedida < minimo:
            return minimo
        agora = _rotulo_48(pagina)
        if agora != anterior and _PARCELA.search(agora):
            pagina.wait_for_timeout(1_200)
            if _rotulo_48(pagina) == agora:
                return None
        pagina.wait_for_timeout(400)
    raise PortalIndisponivel("A Creditas não recalculou a entrada")


def _corpo(pagina: Page) -> str:
    try:
        return pagina.locator("body").inner_text(timeout=1_000)
    except ErroPlaywright:
        return ""


def _rotulo_48(pagina: Page) -> str:
    try:
        return pagina.locator(s.PARCELA_48).evaluate(
            """el => ((el.closest('label') || el.parentElement).innerText || '').replace(/\\s+/g, ' ').trim()"""
        )
    except ErroPlaywright:
        return ""


def _texto_da_tela(pagina: Page, modelo: str) -> str:
    corpo = pagina.locator("body").inner_text()
    entrada = formatar_reais(_valor_reais(pagina.locator(s.ENTRADA).input_value()) or Decimal(0))
    vencimento = ""
    campo = pagina.locator(s.VENCIMENTO)
    if campo.count():
        vencimento = campo.input_value()
    return f"{corpo}\nVeículo: {modelo}\nEntrada: {entrada}\nVencimento: {vencimento}"


def _valor_reais(texto: str | None) -> Decimal | None:
    if not texto or not re.sub(r"\D", "", texto):
        return None
    if "," in texto:
        return ler_reais(texto)
    return Decimal(re.sub(r"\D", "", texto))


def _fechar_pesquisa(pagina: Page) -> None:
    pagina.evaluate(
        """() => document.querySelectorAll('[data-type="nps"], .binds-center-widget')
            .forEach(el => el.remove())"""
    )
