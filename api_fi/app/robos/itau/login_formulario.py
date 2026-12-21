"""Formulário de login do Credline: espera o iframe, confere o preenchimento e reenvia se a tela voltar vazia."""

import time

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import FrameLocator, Page

from app.robos.itau import seletores as s
from app.robos.modelos import PortalIndisponivel

ESPERA_FORMULARIO_MS = 20_000
TENTATIVAS_ENVIO = 2
_TRECHOS_RECUSA = ("inválid", "invalida", "invalid", "incorret", "captcha", "validar o acesso")


def quadro_login(pagina: Page) -> FrameLocator:
    return pagina.frame_locator(s.FRAME_LOGIN)


def esperar_formulario(pagina: Page, espera_ms: int = ESPERA_FORMULARIO_MS) -> None:
    """O iframe do Keycloak atrasa quando o CSS ou a rede da loja falham. Sem os campos, o fill não vale."""
    quadro = quadro_login(pagina)
    limite = time.monotonic() + espera_ms / 1000
    while time.monotonic() < limite:
        if _campo_visivel(quadro, s.USUARIO) and _campo_visivel(quadro, s.SENHA) and _campo_visivel(quadro, s.BOTAO_ENTRAR):
            return
        pagina.wait_for_timeout(200)
    raise PortalIndisponivel("O formulário de login do Itaú não carregou")


def preencher_credenciais(pagina: Page, usuario: str, senha: str) -> None:
    """fill() às vezes sai antes do Keycloak aceitar o valor. Confere e preenche de novo se o campo esvaziou."""
    quadro = quadro_login(pagina)
    for _ in range(2):
        quadro.locator(s.USUARIO).fill(usuario)
        quadro.locator(s.SENHA).fill(senha)
        if credenciais_preenchidas(pagina, usuario, senha):
            return
        pagina.wait_for_timeout(300)
    raise PortalIndisponivel("O Itaú não manteve o e-mail e a senha no login")


def credenciais_preenchidas(pagina: Page, usuario: str, senha: str) -> bool:
    quadro = quadro_login(pagina)
    try:
        return quadro.locator(s.USUARIO).input_value() == usuario and quadro.locator(s.SENHA).input_value() == senha
    except ErroPlaywright:
        return False


def login_voltou_vazio(pagina: Page) -> bool:
    """True quando o Keycloak redesenhou o login sem e-mail, sem senha e sem recusa."""
    if formulario_otp_visivel(pagina) or recusa_na_tela(pagina):
        return False
    quadro = quadro_login(pagina)
    if not _campo_visivel(quadro, s.USUARIO):
        return False
    try:
        return quadro.locator(s.USUARIO).input_value() == "" and quadro.locator(s.SENHA).input_value() == ""
    except ErroPlaywright:
        return False


def formulario_otp_visivel(pagina: Page) -> bool:
    return _campo_visivel(quadro_login(pagina), s.CODIGO_USO_UNICO)


def recusa_na_tela(pagina: Page) -> bool:
    texto = texto_do_login(pagina).casefold()
    return any(trecho in texto for trecho in _TRECHOS_RECUSA)


def texto_do_login(pagina: Page) -> str:
    try:
        texto = quadro_login(pagina).locator("body").inner_text(timeout=2_000)
    except ErroPlaywright:
        texto = ""
    return " ".join(texto.split())[:300]


def _campo_visivel(quadro: FrameLocator, seletor: str) -> bool:
    try:
        return quadro.locator(seletor).is_visible()
    except ErroPlaywright:
        return False
