"""Login do Credline Itaú (Keycloak dentro de um iframe).

Algumas contas têm o "código de uso único" (autenticador) ligado: depois da senha, o Keycloak
pede o código em vez de abrir o portal. As outras entram direto.
"""

import time

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos import orientacao as o
from app.robos.itau import seletores as s
from app.robos.modelos import CadastroLoja, CredencialInvalida, ErroRobo, PedirCodigo, PortalIndisponivel
from app.robos.tela import aviso_visivel

ESPERA_LOGIN_MS = 30_000
ESPERA_CODIGO_MS = 20_000
TENTATIVAS_CODIGO = 2
AVISOS_LOGIN = ("#input-error", ".kc-feedback-text", "[role='alert']")


def entrar(pagina: Page, usuario: str, senha: str, pedir_codigo: PedirCodigo | None = None) -> None:
    try:
        pagina.goto(s.URL_ENTRADA)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal Itaú não abriu: {erro.message.splitlines()[0]}") from erro

    if _esperar_simulador(pagina, espera_ms=4_000):
        return

    quadro = pagina.frame_locator(s.FRAME_LOGIN)
    quadro.locator(s.USUARIO).fill(usuario)
    quadro.locator(s.SENHA).fill(senha)
    quadro.locator(s.BOTAO_ENTRAR).click()
    if _esperar_entrada(pagina, pedir_codigo):
        return
    try:
        pagina.goto(s.URL_INICIO)
    except ErroPlaywright as erro:
        raise _recusa_login(pagina) from erro
    if not _esperar_simulador(pagina, espera_ms=15_000):
        raise _recusa_login(pagina)


def _esperar_entrada(pagina: Page, pedir_codigo: PedirCodigo | None) -> bool:
    """True quando o portal abriu. Se o Keycloak pedir o código de uso único, pede ao vendedor."""
    simulador = pagina.get_by_role("button", name=s.BOTAO_SIMULADOR)
    codigo = pagina.frame_locator(s.FRAME_LOGIN).locator(s.CODIGO_USO_UNICO)
    limite = time.monotonic() + ESPERA_LOGIN_MS / 1000
    while time.monotonic() < limite:
        if simulador.is_visible():
            return True
        if _visivel(codigo):
            if pedir_codigo is None:
                raise CadastroLoja(f"Este login do Itaú pede o código do aplicativo autenticador e o CRM não abriu o pedido do código. {o.SUPORTE}")
            return _informar_codigo(pagina, pedir_codigo)
        pagina.wait_for_timeout(500)
    return False


def _informar_codigo(pagina: Page, pedir_codigo: PedirCodigo) -> bool:
    quadro = pagina.frame_locator(s.FRAME_LOGIN)
    simulador = pagina.get_by_role("button", name=s.BOTAO_SIMULADOR)
    aviso = None
    for _ in range(TENTATIVAS_CODIGO):
        codigo = pedir_codigo(aviso)
        if not codigo:
            raise ErroRobo("O Itaú pediu o código do aplicativo autenticador e ele não foi digitado em até 2 minutos. Simule de novo e digite o código quando o card do Itaú pedir.")
        quadro.locator(s.CODIGO_USO_UNICO).fill(codigo)
        quadro.locator(s.BOTAO_ENTRAR).click()
        # O campo esvazia assim que o clique sai. Olhar o erro nesse instante pedia o código de novo.
        pagina.wait_for_timeout(1_500)
        limite = time.monotonic() + ESPERA_CODIGO_MS / 1000
        while time.monotonic() < limite:
            if simulador.is_visible():
                return True
            if _codigo_recusado(quadro):
                break
            pagina.wait_for_timeout(500)
        else:
            raise ErroRobo(
                "O Itaú não abriu o simulador depois do código. "
                "Simule de novo e digite o código quando o card pedir."
            )
        aviso = "O Itaú recusou o código. Digite o código novo que aparece no aplicativo."
    raise ErroRobo("O Itaú recusou o código do aplicativo autenticador duas vezes. Simule de novo e digite o código que estiver aparecendo no aplicativo na hora.")


def codigo_foi_recusado(texto_erro: str | None, campo_vazio: bool) -> bool:
    """Só a frase de código inválido. Um alerta vazio, ou o campo ainda preenchido, não é recusa."""
    if not campo_vazio or not texto_erro:
        return False
    baixo = texto_erro.casefold()
    return any(trecho in baixo for trecho in ("inválid", "invalido", "invalid", "incorret", "expirad"))


def _codigo_recusado(quadro) -> bool:
    """O Keycloak recarrega a tela com o aviso e o campo vazio; antes disso o aviso antigo ainda aparece."""
    try:
        campo = quadro.locator(s.CODIGO_USO_UNICO)
        if not _visivel(campo) or campo.input_value(timeout=1_000) != "":
            return False
        erro = quadro.locator("#input-error")
        if not _visivel(erro):
            return False
        return codigo_foi_recusado(erro.inner_text(timeout=1_000), True)
    except ErroPlaywright:
        return False


def _visivel(campo) -> bool:
    try:
        return campo.is_visible()
    except ErroPlaywright:
        return False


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
    return " ".join(texto.split())[:300]
