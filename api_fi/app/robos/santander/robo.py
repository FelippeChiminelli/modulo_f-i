"""Robô do Portal Auto Santander.

Simula o financiamento até as parcelas do plano Padrão.
Confirmar o licenciamento cria um rascunho. Nunca aciona o Continuar dessa tela,
que seguiria para a contratação.
"""

import re
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Browser, Page, expect
from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import TimeoutError as TempoEsgotado
from playwright.sync_api import sync_playwright

from app.robos.modelos import CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.santander import seletores as s
from app.robos.santander.formulario import preencher_ate_ofertas, preencher_entrada
from app.robos.santander.leitura import ler_ofertas
from app.robos.santander.loja import escolher_loja
from app.robos.tela import aviso_visivel, salvar_captura
from app.robos.valores import ler_reais

ESPERA_LOGIN_MS = 40_000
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
        raise ErroRobo("Informe a data de nascimento do cliente.")
    if not (pedido.empresa or "").strip():
        raise ErroRobo("A simulação não trouxe a empresa do CRM para escolher a loja.")
    with _navegador(proxy_socks, visivel, canal) as pagina:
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
    if _DEPOIS_DO_LOGIN.search(pagina.url):
        return
    documento = pagina.locator(s.CPF)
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
    pagina.locator(s.LOJA).click()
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
    pagina.get_by_text(re.compile(r"\d+x de R\$", re.IGNORECASE)).first.wait_for(timeout=ESPERA_PARCELAS_MS)
    _fechar_geolocalizacao(pagina)
    if pedido.entrada:
        preencher_entrada(pagina, pedido.entrada)
        _fechar_geolocalizacao(pagina)
        pagina.get_by_text(re.compile(r"\d+x de R\$", re.IGNORECASE)).first.wait_for(timeout=ESPERA_PARCELAS_MS)
    _abrir_taxas(pagina)
    _fechar_geolocalizacao(pagina)
    resultado = ler_ofertas(pagina.locator("body").inner_text(), veiculo, _vencimento(pagina))
    if resultado.valor_veiculo is None:
        resultado.valor_veiculo = _valor_do_campo(pagina, "purchaseValue")
    return resultado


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
                viewport={"width": 1440, "height": 1200},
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
