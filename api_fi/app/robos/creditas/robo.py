"""Robô do AutoFin Creditas.

A proposta anda por etapas. O robô para na simulação, com as parcelas na tela.
Não clica em Iniciar financiamento nem em Simular novamente.
"""

from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Browser, Page
from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import sync_playwright

from app.robos.creditas import seletores as s
from app.robos.creditas.formulario import preencher_e_simular
from app.robos.creditas.leitura import ler_ofertas
from app.robos.modelos import CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.tela import aviso_visivel, salvar_captura

ESPERA_LOGIN_MS = 40_000
_AVISOS = ("[role='alert']", "[class*='error']")


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    with _navegador(proxy_socks, visivel, canal) as pagina:
        try:
            _entrar(pagina, usuario, senha)
            return ler_ofertas(preencher_e_simular(pagina, pedido))
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "creditas")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:220]
            falha = PortalIndisponivel(f"O portal da Creditas não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "creditas")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="domcontentloaded")
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal da Creditas não abriu: {erro.message.splitlines()[0]}") from erro
    pagina.locator(s.USUARIO).fill(usuario)
    pagina.locator(s.SENHA).fill(senha)
    pagina.locator(s.BOTAO_LOGIN).click()
    try:
        pagina.get_by_role("button", name=s.BOTAO_NOVA).wait_for(state="visible", timeout=25_000)
    except ErroPlaywright as erro:
        raise _recusa_login(pagina) from erro


def _recusa_login(pagina: Page) -> Exception:
    try:
        texto = " ".join(pagina.locator("body").inner_text(timeout=2_000).split())
    except ErroPlaywright:
        texto = ""
    if any(trecho in texto.casefold() for trecho in ("inválid", "invalida", "incorret", "não confere")):
        return CredencialInvalida("Usuário ou senha recusados pela Creditas")
    return PortalIndisponivel("O portal da Creditas não abriu depois do login.")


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
