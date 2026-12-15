"""Robô do Portal Auto Santander.

Simula o financiamento até as parcelas do plano Padrão.
Confirmar o licenciamento cria um rascunho. Nunca aciona o Continuar dessa tela,
que seguiria para a contratação.
"""

import re
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, expect
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos import orientacao as o
from app.robos import sessoes
from app.robos.modelos import CadastroLoja, CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.santander import seletores as s
from app.robos.santander.formulario import preencher_ate_ofertas, preencher_entrada
from app.robos.santander.leitura import ler_ofertas
from app.robos.santander.loja import escolher_loja
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, ja_logado, salvar_captura
from app.robos.valores import formatar_reais, ler_reais

ESPERA_LOGIN_MS = 40_000
VIEWPORT = {"width": 1440, "height": 1200}
ESPERA_PARCELAS_MS = 30_000
_DEPOIS_DO_LOGIN = re.compile(r"select-store|showcase")


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    if not pedido.data_nascimento:
        raise ErroRobo(o.falta_do_cliente("O Santander", "a data de nascimento"))
    if not (pedido.empresa or "").strip():
        raise CadastroLoja(f"A empresa desta loja não está definida no CRM. {o.SUPORTE}")
    sessao = sessoes.chave("santander", usuario, proxy_socks)
    with abrir_pagina(proxy_socks, visivel, canal, espera_ms=ESPERA_LOGIN_MS, viewport=VIEWPORT, sessao=sessao) as pagina:
        try:
            _entrar(pagina, usuario, senha)
            _escolher_loja(pagina, pedido.empresa or "")
            _abrir_financiamento(pagina)
            veiculo = preencher_ate_ofertas(pagina, pedido)
            return _ler_tela_de_ofertas(pagina, pedido, veiculo)
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, ("[role='alert']", "mat-error"))
            salvar_captura(pagina, pasta_capturas, "santander")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:180]
            falha = PortalIndisponivel(f"O portal do Santander não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, ("[role='alert']", "mat-error"))
            salvar_captura(pagina, pasta_capturas, "santander")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="domcontentloaded")
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal Santander não abriu: {erro.message.splitlines()[0]}") from erro
    documento = pagina.locator(s.CPF)
    if ja_logado(pagina, documento, _DEPOIS_DO_LOGIN):
        return
    documento.click()
    documento.press_sequentially(re.sub(r"\D", "", usuario), delay=30)
    pagina.locator(s.SENHA).fill(senha)
    entrar = pagina.get_by_role("button", name=s.BOTAO_ENTRAR)
    expect(entrar).to_be_enabled(timeout=10_000)
    entrar.click()
    try:
        pagina.wait_for_url(_DEPOIS_DO_LOGIN, timeout=ESPERA_LOGIN_MS)
    except TempoEsgotado as erro:
        raise _recusa_login(pagina) from erro


def _escolher_loja(pagina: Page, empresa: str) -> None:
    if "select-store" not in pagina.url:
        return
    loja = pagina.locator(s.LOJA)
    loja.wait_for(timeout=ESPERA_LOGIN_MS)
    # Vendedor de uma loja só: o portal preenche a loja e segue sozinho para o início.
    if loja.input_value().strip():
        try:
            pagina.wait_for_url(s.URL_INICIO, timeout=10_000)
            return
        except TempoEsgotado:
            pass
    loja.click()
    pagina.locator("mat-option").first.wait_for()
    opcoes = [" ".join(texto.split()) for texto in pagina.locator("mat-option").all_inner_texts()]
    escolha = escolher_loja(opcoes, empresa)
    pagina.locator("mat-option").filter(has_text=escolha).click()
    pagina.get_by_role("button", name=s.BOTAO_CONTINUAR).click()
    pagina.wait_for_url(s.URL_INICIO, timeout=ESPERA_LOGIN_MS)


def _abrir_financiamento(pagina: Page) -> None:
    if "proposal" in pagina.url:
        return
    pagina.get_by_text(s.TIPO_FINANCIAMENTO, exact=True).click()
    pagina.get_by_role("button", name=s.BOTAO_CONTINUAR).click()
    pagina.wait_for_url(s.URL_FINANCIAMENTO, timeout=ESPERA_LOGIN_MS)


def _ler_tela_de_ofertas(pagina: Page, pedido: PedidoSimulacao, veiculo: str | None) -> ResultadoSimulacao:
    recusa = _esperar_parcelas(pagina)
    if recusa:
        return recusa
    _fechar_geolocalizacao(pagina)
    entrada_usada = pedido.entrada
    if pedido.entrada:
        entrada_usada = preencher_entrada(pagina, pedido.entrada)
        _fechar_geolocalizacao(pagina)
        pagina.get_by_text(re.compile(r"\d+x de R\$", re.IGNORECASE)).first.wait_for(timeout=ESPERA_PARCELAS_MS)
    _abrir_taxas(pagina)
    _fechar_geolocalizacao(pagina)
    resultado = ler_ofertas(pagina.locator("body").inner_text(), veiculo, _vencimento(pagina))
    if pedido.entrada and entrada_usada != pedido.entrada:
        nota = (
            f"A entrada de {formatar_reais(pedido.entrada)} ficou abaixo do mínimo do Santander; "
            f"a simulação usou {formatar_reais(entrada_usada)}."
        )
        resultado.mensagem = f"{nota} {resultado.mensagem}".strip() if resultado.mensagem else nota
    if resultado.valor_veiculo is None:
        resultado.valor_veiculo = _valor_do_campo(pagina, "purchaseValue")
    return resultado


def _esperar_parcelas(pagina: Page) -> ResultadoSimulacao | None:
    """None quando as parcelas apareceram. Sem oferta é recusa, não portal parado."""
    parcelas = pagina.get_by_text(re.compile(r"\d+x de R\$", re.IGNORECASE))
    sem_oferta = pagina.get_by_text(re.compile(r"n[ãa]o encontramos ofertas", re.IGNORECASE))
    try:
        parcelas.or_(sem_oferta).first.wait_for(timeout=ESPERA_PARCELAS_MS)
    except TempoEsgotado as erro:
        raise PortalIndisponivel("O Santander não mostrou as parcelas") from erro
    if sem_oferta.first.is_visible():
        return ResultadoSimulacao(status="reprovado", mensagem="Não encontramos ofertas.")
    return None


def _abrir_taxas(pagina: Page) -> None:
    taxas = pagina.get_by_text("Taxas e Impostos", exact=True)
    if taxas.count() == 0:
        return
    cabecalho = taxas.first
    _fechar_geolocalizacao(pagina)
    cabecalho.click(force=True)
    try:
        pagina.get_by_text("Taxa de juros mensais").wait_for(timeout=5_000)
    except TempoEsgotado:
        _fechar_geolocalizacao(pagina)
        cabecalho.click(force=True)
        try:
            pagina.get_by_text("Taxa de juros mensais").wait_for(timeout=5_000)
        except TempoEsgotado:
            return


def _valor_do_campo(pagina: Page, nome: str):
    campo = pagina.locator(f"[formcontrolname='{nome}']")
    if campo.count() == 0:
        return None
    return ler_reais(campo.first.input_value() or "")


def _vencimento(pagina: Page) -> str | None:
    campo = pagina.locator("[formcontrolname='firstExpirationInput']")
    if campo.count() == 0:
        return None
    valor = campo.input_value().strip()
    return valor or None


def _fechar_geolocalizacao(pagina: Page) -> None:
    modal = pagina.locator("#sf_geoloc_modal")
    if modal.count() == 0:
        return
    try:
        if modal.is_visible():
            modal.get_by_text("Ok, entendi").click()
    except ErroPlaywright:
        pass


def _recusa_login(pagina: Page) -> Exception:
    aviso = aviso_visivel(pagina, ("[role='alert']", ".error", "mat-error")) or ""
    texto = f"{aviso} {pagina.locator('body').inner_text(timeout=2_000)}".casefold()
    if any(trecho in texto for trecho in ("inválid", "invalida", "invalid", "incorret")):
        erro = CredencialInvalida(aviso or "CPF ou senha recusados pelo Santander")
        erro.mensagem_banco = aviso or None
        return erro
    return PortalIndisponivel("Login no Santander não respondeu")
