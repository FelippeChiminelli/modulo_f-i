"""Robô do go!PAN Veículos.

Simula até o cartão de parcelas do comparador.
Nunca abre Visualizar proposta, que segue para a contratação.
"""

import logging
import re
import time
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Browser, Page, expect
from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import TimeoutError as TempoEsgotado
from playwright.sync_api import sync_playwright

from app.robos.modelos import (
    ComputadorDesconectado,
    CredencialInvalida,
    ErroRobo,
    PedidoSimulacao,
    PortalIndisponivel,
    ResultadoSimulacao,
)
from app.robos.pan import seletores as s
from app.robos.pan.formulario import preencher_e_simular
from app.robos.pan.leitura import ler_ofertas
from app.robos.tela import aviso_visivel, salvar_captura

log = logging.getLogger(__name__)

ESPERA_LOGIN_MS = 40_000
ESPERA_TELA_MS = 45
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
        raise ErroRobo("Informe a data de nascimento do cliente.")
    if not pedido.telefone:
        raise ErroRobo("Informe o celular do cliente.")
    with _navegador(proxy_socks, visivel, canal) as pagina:
        try:
            _entrar(pagina, usuario, senha, bool(proxy_socks))
            return ler_ofertas(preencher_e_simular(pagina, pedido))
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
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal do Pan não abriu: {erro.message.splitlines()[0]}") from erro
    if _acesso_negado(pagina):
        raise _recusa_de_rede(pelo_tunel)
    try:
        pagina.locator(s.COOKIES).click(timeout=8_000)
    except ErroPlaywright:
        pass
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
    entrar.click()
    try:
        pagina.wait_for_url(s.URL_INICIO, timeout=ESPERA_LOGIN_MS)
    except TempoEsgotado as erro:
        raise _recusa_login(pagina) from erro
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


def _esperar_tela_inicial(pagina: Page) -> None:
    """O modal do agente cobre a frase do CPF. Qualquer um dos dois libera o robô."""
    cpf = pagina.locator(s.CPF)
    modal = pagina.locator(s.TITULO_AGENTE)
    limite = time.monotonic() + ESPERA_TELA_MS
    while time.monotonic() < limite:
        if _visivel(modal) or _visivel(cpf):
            return
        pagina.wait_for_timeout(400)
    raise ErroRobo("O Pan não abriu a tela para informar o CPF")


def _visivel(campo) -> bool:
    try:
        return campo.count() > 0 and campo.first.is_visible()
    except ErroPlaywright:
        return False


def _recusa_login(pagina: Page) -> Exception:
    aviso = aviso_visivel(pagina, _AVISOS) or ""
    texto = f"{aviso} {pagina.locator('body').inner_text(timeout=2_000)}".casefold()
    if any(trecho in texto for trecho in ("inválid", "invalida", "invalid", "incorret")):
        erro = CredencialInvalida(aviso or "Usuário ou senha recusados pelo Pan")
        erro.mensagem_banco = aviso or None
        return erro
    return PortalIndisponivel("Login no Pan não respondeu")


@contextmanager
def _navegador(proxy_socks: str | None, visivel: bool, canal: str | None):
    with sync_playwright() as playwright:
        navegador = playwright.chromium.launch(
            channel=canal,
            headless=not visivel,
            proxy={"server": f"socks5://{proxy_socks}"} if proxy_socks else None,
            args=["--disable-blink-features=AutomationControlled"],
            ignore_default_args=["--enable-automation"],
        )
        try:
            contexto = navegador.new_context(
                locale="pt-BR",
                timezone_id="America/Sao_Paulo",
                viewport={"width": 1440, "height": 1600},
                user_agent=_agente_sem_headless(navegador),
            )
            pagina = contexto.new_page()
            pagina.set_default_timeout(ESPERA_LOGIN_MS)
            yield pagina
        finally:
            navegador.close()


def _agente_sem_headless(navegador: Browser) -> str:
    pagina = navegador.new_page()
    try:
        return pagina.evaluate("navigator.userAgent").replace("HeadlessChrome", "Chrome")
    finally:
        pagina.close()
