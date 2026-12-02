"""Robô do Credline Itaú.

Simula pessoa física até as condições de prazo e parcela.
Nunca aciona "Enviar proposta".
"""

import logging
import re
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Browser, Page, expect, sync_playwright
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos.itau import seletores as s
from app.robos.itau.leitura import ler_condicoes, ler_recusa
from app.robos.itau.veiculo import diagnostico_da_tela, preencher_veiculo
from app.robos.modelos import CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.tela import aviso_visivel, salvar_captura

log = logging.getLogger(__name__)

ESPERA_LOGIN_MS = 30_000
ESPERA_RESULTADO_MS = 45_000
AVISOS_LOGIN = ("#input-error", ".kc-feedback-text", "[role='alert']")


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
            _abrir_simulador(pagina)
            _preencher_cpf(pagina, pedido.cpf)
            _continuar(pagina)
            preencher_veiculo(pagina, pedido)
            return _simular_e_ler(pagina)
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, AVISOS_LOGIN)
            salvar_captura(pagina, pasta_capturas, "itau")
            raise
        except ErroPlaywright as erro:
            falha = PortalIndisponivel("O portal do Itaú não respondeu como esperado")
            falha.mensagem_banco = aviso_visivel(pagina, AVISOS_LOGIN)
            salvar_captura(pagina, pasta_capturas, "itau")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_ENTRADA)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal Itaú não abriu: {erro.message.splitlines()[0]}") from erro

    if _ja_entrou(pagina):
        return

    quadro = pagina.frame_locator(s.FRAME_LOGIN)
    quadro.locator(s.USUARIO).fill(usuario)
    quadro.locator(s.SENHA).fill(senha)
    quadro.locator(s.BOTAO_ENTRAR).click()
    if _esperar_simulador(pagina):
        return
    try:
        pagina.goto(s.URL_INICIO)
    except ErroPlaywright as erro:
        raise _recusa_login(pagina) from erro
    if not _esperar_simulador(pagina, espera_ms=15_000):
        raise _recusa_login(pagina)


def _abrir_simulador(pagina: Page) -> None:
    if "/new-simulator" in pagina.url:
        return
    pagina.get_by_role("button", name=s.BOTAO_SIMULADOR).click()
    pagina.wait_for_url(s.URL_SIMULADOR)


def _preencher_cpf(pagina: Page, cpf: str) -> None:
    campo = pagina.locator(s.CPF)
    campo.click()
    campo.fill("")
    campo.press_sequentially(cpf, delay=40)


def _continuar(pagina: Page) -> None:
    botao = pagina.get_by_role("button", name=s.BOTAO_CONTINUAR, exact=True)
    try:
        expect(botao).to_be_enabled(timeout=10_000)
    except AssertionError as erro:
        raise ErroRobo("O Itaú não liberou o CPF para continuar") from erro
    botao.click()
    pagina.get_by_role("tab", name=s.ABA_PLACA).wait_for()


def _simular_e_ler(pagina: Page) -> ResultadoSimulacao:
    botao = pagina.locator(s.BOTAO_SIMULAR)
    try:
        expect(botao).to_be_enabled(timeout=10_000)
    except AssertionError as erro:
        diagnostico = diagnostico_da_tela(pagina)
        log.warning("Itaú não liberou o Simular; tela: %s", diagnostico)
        falha = ErroRobo("O Itaú não liberou o botão de simular")
        falha.mensagem_banco = "; ".join(diagnostico.get("mensagens", [])[:3]) or None
        raise falha from erro
    botao.click()

    prazos = pagina.get_by_role("heading", name=s.TITULO_PRAZOS)
    try:
        prazos.wait_for(timeout=ESPERA_RESULTADO_MS)
    except TempoEsgotado as erro:
        recusa = ler_recusa(pagina.locator("body").inner_text())
        if recusa:
            return recusa
        raise PortalIndisponivel("O Itaú não devolveu as condições do financiamento") from erro

    _expandir_prazos(pagina)
    texto = pagina.locator("body").inner_text()
    financiado = pagina.locator(s.VALOR_FINANCIADO).first.inner_text()
    return ler_condicoes(texto, _linhas_parcela(pagina), financiado)


def _expandir_prazos(pagina: Page) -> None:
    mais = pagina.get_by_role("button", name=re.compile(s.BOTAO_MAIS_PRAZOS, re.IGNORECASE))
    if mais.count() == 0:
        return
    mais.first.click()
    try:
        pagina.get_by_role("button", name=re.compile("Mostrar menos", re.IGNORECASE)).wait_for(timeout=5_000)
    except TempoEsgotado:
        pass


def _linhas_parcela(pagina: Page) -> list[str]:
    return pagina.locator(s.PARCELA).evaluate_all(
        """els => els.filter(p => (p.className || '').toString().includes('text-terms-and-in')).map(p => {
            let el = p.parentElement;
            for (let i = 0; i < 4 && el; i++) {
                const texto = (el.innerText || '').replace(/\\s+/g, ' ').trim();
                if (texto.includes('%') && texto.length < 160) {
                    let card = el;
                    for (let j = 0; j < 6 && card; j++) {
                        const amplo = (card.innerText || '').replace(/\\s+/g, ' ').trim();
                        const prazos = (amplo.match(/\\d+×/g) || []).length;
                        if (prazos === 1 && amplo.toLowerCase().includes('melhor')) return texto + ' melhor';
                        if (prazos > 1) break;
                        card = card.parentElement;
                    }
                    return texto;
                }
                el = el.parentElement;
            }
            return '';
        }).filter(Boolean)"""
    )


def _ja_entrou(pagina: Page) -> bool:
    return _esperar_simulador(pagina, espera_ms=4_000)


def _esperar_simulador(pagina: Page, espera_ms: int = ESPERA_LOGIN_MS) -> bool:
    try:
        pagina.get_by_role("button", name=s.BOTAO_SIMULADOR).wait_for(timeout=espera_ms)
        return True
    except TempoEsgotado:
        return False


def _recusa_login(pagina: Page) -> Exception:
    aviso = aviso_visivel(pagina, AVISOS_LOGIN) or ""
    texto = f"{aviso} {_texto_do_login(pagina)}".casefold()
    if any(trecho in texto for trecho in ("inválid", "invalida", "invalid", "incorret")):
        erro = CredencialInvalida(aviso or "E-mail ou senha recusados pelo Itaú")
        erro.mensagem_banco = aviso or None
        return erro
    if "captcha" in texto or "validar o acesso" in texto:
        return PortalIndisponivel(aviso or "O Itaú pediu uma verificação de acesso no login")
    return PortalIndisponivel("Login no Itaú não respondeu")


def _texto_do_login(pagina: Page) -> str:
    try:
        texto = pagina.frame_locator(s.FRAME_LOGIN).locator("body").inner_text(timeout=2_000)
    except ErroPlaywright:
        texto = ""
    limpo = " ".join(texto.split())
    return limpo[:300]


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
