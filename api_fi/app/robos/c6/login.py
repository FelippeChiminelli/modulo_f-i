"""Login do C6: tela inicial, Keycloak e espera do painel."""

import logging
import time

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Locator, Page

from app.robos.c6 import seletores as s
from app.robos.c6.loja import escolher as escolher_loja_c6
from app.robos.c6.loja import visivel as loja_visivel
from app.robos.modelos import CredencialInvalida, PortalIndisponivel
from app.robos.tela import aviso_visivel

log = logging.getLogger(__name__)

ESPERA_MS = 30_000
ESPERA_ABERTURA_MS = 120_000
_CARREGANDO = "Carregando, Aguarde"


def entrar(
    pagina: Page,
    usuario: str,
    senha: str,
    empresa: str,
    espera_ms: int = ESPERA_MS,
    espera_abertura_ms: int = ESPERA_ABERTURA_MS,
) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="commit", timeout=espera_abertura_ms)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal do C6 não abriu: {erro.message.splitlines()[0]}") from erro
    inicio = pagina.locator(s.BOTAO_INICIAR).or_(pagina.locator(s.USUARIO))
    if _aguardar(pagina, empresa, inicio, espera_abertura_ms):
        return
    _abrir_formulario(pagina, espera_ms)
    # Com o cookie do Keycloak ainda válido, o C6 volta direto para o painel, sem pedir senha.
    if _aguardar(pagina, empresa, pagina.locator(s.USUARIO), espera_ms):
        return
    pagina.locator(s.USUARIO).fill(usuario)
    pagina.locator(s.SENHA).fill(senha)
    pagina.locator(s.BOTAO_ACESSAR).click()
    esperar_painel(pagina, empresa, espera_ms)


def _campo_visivel(pagina: Page, seletor: str) -> bool:
    try:
        return pagina.locator(seletor).first.is_visible()
    except ErroPlaywright:
        return False


def _abrir_formulario(pagina: Page, espera_ms: int) -> None:
    """O Iniciar às vezes some porque o C6 já abriu o login. Nesse caso segue para o CPF e a senha."""
    if _campo_visivel(pagina, s.USUARIO):
        return
    try:
        pagina.locator(s.BOTAO_INICIAR).click(timeout=espera_ms)
    except ErroPlaywright:
        if _campo_visivel(pagina, s.USUARIO) or s.AREA_LOGADA.search(pagina.url):
            return
        raise


def _aguardar(pagina: Page, empresa: str, campo: Locator, espera_ms: int) -> bool:
    """True quando o painel abriu. False quando o campo do login apareceu. A lista de lojas é resolvida no meio."""
    limite = time.monotonic() + espera_ms / 1000
    while time.monotonic() < limite:
        if s.AREA_LOGADA.search(pagina.url):
            return True
        if loja_visivel(pagina):
            escolher_loja_c6(pagina, empresa)
            _esperar_lista_sumir(pagina)
            continue
        try:
            if campo.first.is_visible():
                return False
        except ErroPlaywright:
            pass
        pagina.wait_for_timeout(250)
    raise PortalIndisponivel("O portal do C6 não terminou de carregar.")


def _esperar_lista_sumir(pagina: Page) -> None:
    limite = time.monotonic() + ESPERA_MS / 1000
    while time.monotonic() < limite:
        if not loja_visivel(pagina):
            return
        pagina.wait_for_timeout(200)
    raise PortalIndisponivel("O C6 manteve a escolha de loja depois de avançar.")


def _painel_pronto(pagina: Page) -> Locator:
    nova = pagina.get_by_role("button", name=s.BOTAO_NOVA)
    adiar = pagina.get_by_role("button", name=s.BOTAO_TROCAR_DEPOIS)
    return nova.or_(adiar).or_(pagina.get_by_text(s.PERGUNTA_LOJA))


def _esperar_painel_ou_loja(pagina: Page, espera_ms: int) -> bool:
    try:
        _painel_pronto(pagina).first.wait_for(state="visible", timeout=espera_ms)
        return True
    except ErroPlaywright:
        return False


def _ainda_carregando(pagina: Page) -> bool:
    try:
        texto = pagina.evaluate("document.body ? document.body.innerText : ''")
    except ErroPlaywright:
        return False
    return _CARREGANDO.casefold() in str(texto or "").casefold()


def esperar_painel(pagina: Page, empresa: str, espera_ms: int = ESPERA_MS) -> None:
    """O painel, o aviso de senha ou a lista de lojas. A lista aparece quando o login atende várias."""
    nova = pagina.get_by_role("button", name=s.BOTAO_NOVA)
    adiar = pagina.get_by_role("button", name=s.BOTAO_TROCAR_DEPOIS)
    if not _esperar_painel_ou_loja(pagina, espera_ms):
        if _ainda_carregando(pagina) or not _campo_visivel(pagina, s.USUARIO):
            try:
                pagina.reload(wait_until="domcontentloaded", timeout=espera_ms)
            except ErroPlaywright:
                pass
            if not _esperar_painel_ou_loja(pagina, espera_ms):
                raise _recusa_login(pagina)
        else:
            raise _recusa_login(pagina)
    if loja_visivel(pagina):
        escolher_loja_c6(pagina, empresa)
        try:
            nova.or_(adiar).first.wait_for(state="visible", timeout=espera_ms)
        except ErroPlaywright as erro:
            raise _recusa_login(pagina) from erro
    if adiar.is_visible():
        log.warning("A senha do C6 deste login está perto de expirar; o aviso foi adiado")
        adiar.click()
        nova.wait_for(state="visible", timeout=espera_ms)


def _recusa_login(pagina: Page) -> Exception:
    aviso = aviso_visivel(pagina, (s.ERRO_LOGIN,))
    if aviso or _campo_visivel(pagina, s.USUARIO):
        falha = CredencialInvalida("Usuário ou senha recusados pelo C6")
        falha.mensagem_banco = aviso
        return falha
    return PortalIndisponivel("O portal do C6 não abriu o painel depois do login.")
