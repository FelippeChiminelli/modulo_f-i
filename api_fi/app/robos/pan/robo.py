"""Robô do go!PAN Veículos.

Simula até o cartão de parcelas e abre a proposta só para ler taxas e tarifas.
Não clica em Prosseguir nem em Enviar para o BNDES.
"""

import logging
import re
import time
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, expect
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos import orientacao as o
from app.robos.modelos import (
    ComputadorDesconectado,
    CredencialInvalida,
    ErroRobo,
    PedidoSimulacao,
    PortalIndisponivel,
    ResultadoSimulacao,
    exigir_internet_da_loja,
)
from app.robos.pan import seletores as s
from app.robos.pan.formulario import preencher_e_simular
from app.robos.pan.leitura import completar_com_detalhes, ler_ofertas
from app.robos.pan.proposta import ler_detalhes_da_proposta
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, salvar_captura

log = logging.getLogger(__name__)

ESPERA_LOGIN_MS = 40_000
VIEWPORT = {"width": 1440, "height": 1600}
ESPERA_TELA_S = 45
_AVISOS = ("[role='alert']", "[class*='error']", "[class*='invalid']")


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
        raise ErroRobo(o.falta_do_cliente("O Pan", "a data de nascimento"))
    if not pedido.telefone:
        raise ErroRobo(o.falta_do_cliente("O Pan", "o celular com DDD"))
    exigir_internet_da_loja(proxy_socks, "Pan")
    # Sem bloquear, sem cache próprio e sem reaproveitar sessão: o Akamai do Pan desconfia de navegador incompleto.
    with abrir_pagina(
        proxy_socks,
        visivel,
        canal,
        espera_ms=ESPERA_LOGIN_MS,
        viewport=VIEWPORT,
        bloquear_recursos=False,
        cache_estaticos=False,
    ) as pagina:
        try:
            _entrar(pagina, usuario, senha, bool(proxy_socks))
            resultado = ler_ofertas(preencher_e_simular(pagina, pedido))
            if resultado.status == "aprovado":
                resultado = completar_com_detalhes(resultado, ler_detalhes_da_proposta(pagina))
            return resultado
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "pan")
            raise
        except ErroPlaywright as erro:
            motivo = _motivo_do_navegador(erro)
            log.warning("Portal do Pan interrompeu a simulação: %s", motivo)
            falha = PortalIndisponivel(f"O portal do Pan não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "pan")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str, pelo_tunel: bool) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="domcontentloaded")
    except ErroPlaywright:
        try:
            pagina.goto(s.URL_LOGIN, wait_until="domcontentloaded")
        except ErroPlaywright as erro:
            raise PortalIndisponivel(f"Portal do Pan não abriu: {erro.message.splitlines()[0]}") from erro
    if _acesso_negado(pagina):
        raise _recusa_de_rede(pelo_tunel)
    _recusar_cookies(pagina)
    login = pagina.locator(s.USUARIO)
    try:
        login.wait_for(state="visible", timeout=20_000)
    except TempoEsgotado as erro:
        raise PortalIndisponivel(f"O Pan não mostrou a tela de login. {_texto_curto(pagina)}") from erro
    login.click()
    login.fill(re.sub(r"\D", "", usuario))
    login.press("Tab")
    senha_campo = pagina.locator(s.SENHA)
    senha_campo.evaluate("el => el.removeAttribute('readonly')")
    senha_campo.fill(senha)
    entrar = pagina.get_by_role("button", name=s.BOTAO_ENTRAR)
    expect(entrar).to_be_enabled(timeout=10_000)
    falhas_do_pan: list[int] = []

    def anotar(resposta) -> None:
        if resposta.status >= 500 and s.API_LOGIN.search(resposta.url):
            falhas_do_pan.append(resposta.status)

    pagina.on("response", anotar)
    entrar.click()
    try:
        pagina.wait_for_url(s.URL_INICIO, timeout=ESPERA_LOGIN_MS)
    except TempoEsgotado as erro:
        raise _recusa_login(pagina, falhas_do_pan) from erro
    finally:
        pagina.remove_listener("response", anotar)
    _esperar_tela_inicial(pagina)


def _acesso_negado(pagina: Page) -> bool:
    try:
        texto = pagina.locator("body").inner_text(timeout=3_000)
    except ErroPlaywright:
        return False
    return "access denied" in texto.casefold()


def _recusa_de_rede(pelo_tunel: bool) -> ErroRobo:
    """A Akamai do Pan barra o IP do datacenter. Pela loja, o bloqueio é outro aviso."""
    if pelo_tunel:
        erro = PortalIndisponivel("O Pan recusou o acesso pela internet da loja.")
    else:
        erro = ComputadorDesconectado("O Pan recusou o acesso pela internet do servidor.")
    erro.mensagem_banco = str(erro)
    return erro


def _motivo_do_navegador(erro: ErroPlaywright) -> str:
    for linha in erro.message.splitlines():
        if "waiting for" in linha:
            return linha.strip()[:220]
    return erro.message.splitlines()[0][:220]


def _texto_curto(pagina: Page) -> str:
    try:
        texto = " ".join(pagina.locator("body").inner_text(timeout=2_000).split())
    except ErroPlaywright:
        texto = ""
    return f"{pagina.url} {texto[:240]}".strip()


def _recusar_cookies(pagina: Page, espera_ms: int = 8_000) -> None:
    cookies = pagina.locator(s.COOKIES)
    try:
        if espera_ms <= 1_000:
            if cookies.count() == 0 or not cookies.first.is_visible():
                return
        cookies.click(timeout=espera_ms)
    except ErroPlaywright:
        pass


def _esperar_tela_inicial(pagina: Page, espera_s: float = ESPERA_TELA_S) -> None:
    """O modal do agente cobre a frase do CPF. Qualquer um dos dois libera o robô."""
    if _tela_do_cpf_pronta(pagina, espera_s):
        return
    try:
        pagina.reload(wait_until="domcontentloaded")
    except ErroPlaywright:
        pass
    if _tela_do_cpf_pronta(pagina, espera_s):
        return
    raise PortalIndisponivel(f"O Pan não abriu a tela para informar o CPF. {_texto_curto(pagina)}")


def _tela_do_cpf_pronta(pagina: Page, espera_s: float) -> bool:
    cpf = pagina.locator(s.CPF)
    modal = pagina.locator(s.TITULO_AGENTE)
    limite = time.monotonic() + espera_s
    while time.monotonic() < limite:
        _recusar_cookies(pagina, espera_ms=800)
        if _visivel(modal) or _visivel(cpf):
            return True
        pagina.wait_for_timeout(400)
    return False


def _visivel(campo) -> bool:
    try:
        return campo.count() > 0 and campo.first.is_visible()
    except ErroPlaywright:
        return False


def _recusa_login(pagina: Page, falhas_do_pan: list[int]) -> Exception:
    aviso = aviso_visivel(pagina, _AVISOS) or ""
    texto = f"{aviso} {pagina.locator('body').inner_text(timeout=2_000)}".casefold()
    if any(trecho in texto for trecho in ("inválid", "invalida", "invalid", "incorret")):
        erro = CredencialInvalida(aviso or "Usuário ou senha recusados pelo Pan")
        erro.mensagem_banco = aviso or None
        return erro
    if falhas_do_pan:
        erro = PortalIndisponivel(
            f"O sistema de login do Pan está fora do ar (erro {falhas_do_pan[0]} no servidor do banco). "
            "Tente novamente mais tarde."
        )
        erro.mensagem_banco = str(erro)
        return erro
    return PortalIndisponivel("Login no Pan não respondeu")
