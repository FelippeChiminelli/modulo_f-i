"""Login do Credline Itaú (Keycloak dentro de um iframe).

Algumas contas têm o "código de uso único" (autenticador) ligado: depois da senha, o Keycloak
pede o código em vez de abrir o portal. As outras entram direto.
"""

import re
import time

from playwright.sync_api import Error as ErroPlaywright, Page
from app.robos import orientacao as o
from app.robos.itau import login_formulario as formulario
from app.robos.itau import seletores as s
from app.robos.modelos import CadastroLoja, CredencialInvalida, ErroRobo, PedirCodigo, PortalIndisponivel
from app.robos.tela import aviso_visivel, clicar_x_do_aviso

ESPERA_LOGIN_MS = 30_000
ESPERA_CODIGO_MS = 20_000
ESPERA_TELA_BRANCA_S = 4
TENTATIVAS_CODIGO = 2
TENTATIVAS_ENVIO = formulario.TENTATIVAS_ENVIO
AVISOS_LOGIN = ("#input-error", ".kc-feedback-text", "[role='alert']")
_FRASE_BLOQUEIO = "Seu acesso foi bloqueado, por favor atualize seus dados para continuar."


def autenticar(
    pagina: Page,
    usuario: str,
    senha: str,
    pedir_codigo: PedirCodigo | None = None,
    espera_login_ms: int = ESPERA_LOGIN_MS,
    espera_formulario_ms: int = formulario.ESPERA_FORMULARIO_MS,
) -> None:
    """Espera o iframe, confere e-mail e senha e reenvia se o Keycloak devolver o login vazio."""
    for tentativa in range(TENTATIVAS_ENVIO):
        formulario.esperar_formulario(pagina, espera_formulario_ms)
        formulario.preencher_credenciais(pagina, usuario, senha)
        formulario.quadro_login(pagina).locator(s.BOTAO_ENTRAR).click()
        if _esperar_entrada(pagina, pedir_codigo, espera_login_ms):
            return
        if formulario.recusa_na_tela(pagina) or formulario.formulario_otp_visivel(pagina):
            raise _recusa_login(pagina)
        if tentativa + 1 < TENTATIVAS_ENVIO and formulario.login_voltou_vazio(pagina):
            continue
        break
    raise _recusa_login(pagina)


def entrar(pagina: Page, usuario: str, senha: str, pedir_codigo: PedirCodigo | None = None) -> None:
    for marca in _AVISOS_COM_X:
        pagina.add_locator_handler(pagina.get_by_text(marca).first, lambda *_: _fechar_avisos(pagina))
    _abrir_portal(pagina, usuario, senha, pedir_codigo)
    _fechar_avisos(pagina)


def _abrir_portal(pagina: Page, usuario: str, senha: str, pedir_codigo: PedirCodigo | None) -> None:
    try:
        pagina.goto(s.URL_ENTRADA)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal Itaú não abriu: {erro.message.splitlines()[0]}") from erro

    if _esperar_simulador(pagina, espera_ms=4_000):
        return

    if _tentar_login(pagina, usuario, senha, pedir_codigo):
        return
    # Tela sem estilo ou login vazio: recarrega o formulário uma vez antes de desistir.
    try:
        pagina.goto(s.URL_ENTRADA)
    except ErroPlaywright:
        pass
    if _tentar_login(pagina, usuario, senha, pedir_codigo):
        return
    try:
        pagina.goto(s.URL_INICIO)
    except ErroPlaywright as erro:
        raise _recusa_login(pagina) from erro
    if not _esperar_simulador(pagina, espera_ms=15_000):
        raise _recusa_login(pagina)


def _tentar_login(pagina: Page, usuario: str, senha: str, pedir_codigo: PedirCodigo | None) -> bool:
    try:
        autenticar(pagina, usuario, senha, pedir_codigo)
        return True
    except (CadastroLoja, CredencialInvalida):
        raise
    except ErroRobo:
        return _esperar_simulador(pagina, espera_ms=1_000)


def _esperar_entrada(pagina: Page, pedir_codigo: PedirCodigo | None, espera_ms: int = ESPERA_LOGIN_MS) -> bool:
    """True quando o portal abriu. Se o Keycloak pedir o código de uso único, pede ao vendedor."""
    simulador = pagina.get_by_role("button", name=s.BOTAO_SIMULADOR)
    codigo = pagina.frame_locator(s.FRAME_LOGIN).locator(s.CODIGO_USO_UNICO)
    limite = time.monotonic() + espera_ms / 1000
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
        if _simulador_depois_do_codigo(pagina, quadro, simulador):
            return True
        aviso = "O Itaú recusou o código. Digite o código novo que aparece no aplicativo."
    raise ErroRobo("O Itaú recusou o código do aplicativo autenticador duas vezes. Simule de novo e digite o código que estiver aparecendo no aplicativo na hora.")


def decisao_apos_codigo(
    simulador: bool, codigo_visivel: bool, recusado: bool, segundos_em_branco: float
) -> str:
    """Depois do código a página fica branca. Sem o campo do código, um reload abre o portal."""
    if simulador:
        return "aberto"
    if recusado:
        return "recusado"
    if not codigo_visivel and segundos_em_branco >= ESPERA_TELA_BRANCA_S:
        return "recarregar"
    return "esperar"


def bloqueio_de_cadastro(texto: str) -> str | None:
    """O aviso de dados obrigatórios, sem repetir o que estiver preenchido no formulário."""
    if "acesso foi bloqueado" in " ".join(texto.split()).casefold():
        return _FRASE_BLOQUEIO
    return None


def codigo_foi_recusado(texto_erro: str | None, campo_vazio: bool) -> bool:
    """Só a frase de código inválido. Um alerta vazio, ou o campo ainda preenchido, não é recusa."""
    if not campo_vazio or not texto_erro:
        return False
    baixo = texto_erro.casefold()
    return any(trecho in baixo for trecho in ("inválid", "invalido", "invalid", "incorret", "expirad"))


def _simulador_depois_do_codigo(pagina: Page, quadro, simulador) -> bool:
    """True quando o simulador abriu. False quando o código foi recusado e ainda cabe outra tentativa."""
    branco_desde = None
    limite = time.monotonic() + ESPERA_CODIGO_MS / 1000
    while time.monotonic() < limite:
        simulador_ok = _visivel(simulador)
        recusado = _codigo_recusado(quadro)
        codigo_ok = _visivel(quadro.locator(s.CODIGO_USO_UNICO))
        agora = time.monotonic()
        if not simulador_ok and not codigo_ok and not recusado:
            branco_desde = branco_desde or agora
        else:
            branco_desde = None
        segundos = 0 if branco_desde is None else agora - branco_desde
        decisao = decisao_apos_codigo(simulador_ok, codigo_ok, recusado, segundos)
        if decisao == "aberto":
            return True
        if decisao == "recusado":
            return False
        if decisao == "recarregar":
            return _abrir_depois_do_reload(pagina)
        pagina.wait_for_timeout(500)
    if _visivel(quadro.locator(s.CODIGO_USO_UNICO)):
        raise ErroRobo(
            "O Itaú não abriu o simulador depois do código. "
            "Simule de novo e digite o código quando o card pedir."
        )
    return _abrir_depois_do_reload(pagina)


def _abrir_depois_do_reload(pagina: Page) -> bool:
    _recarregar(pagina)
    if _esperar_simulador(pagina, espera_ms=8_000):
        return True
    try:
        pagina.goto(s.URL_INICIO, wait_until="domcontentloaded", timeout=15_000)
    except ErroPlaywright:
        pass
    if _esperar_simulador(pagina, espera_ms=12_000):
        return True
    if _bloqueio_visivel(pagina):
        raise CadastroLoja(_FRASE_BLOQUEIO)
    raise ErroRobo(
        "O Itaú não abriu o simulador depois do código. "
        "Simule de novo e digite o código quando o card pedir."
    )


_AVISOS_COM_X = (
    re.compile(r"ok,?\s*entendi", re.I),
    re.compile(r"acesso foi bloqueado", re.I),
)


def _fechar_avisos(pagina: Page) -> None:
    """Os avisos vêm empilhados (comissão por cima do bloqueio). Fecha pelo X até não sobrar
    nenhum. "ok, entendi" e "Salvar alterações" não são clicados."""
    for _ in range(4):
        if not _aviso_aberto(pagina):
            return
        if not _fechar_dialogo_de_cima(pagina):
            if not any([clicar_x_do_aviso(pagina, marca) for marca in _AVISOS_COM_X]):
                return
        pagina.wait_for_timeout(500)


def _aviso_aberto(pagina: Page) -> bool:
    return any(_visivel(pagina.get_by_text(marca).first) for marca in _AVISOS_COM_X)


def _fechar_dialogo_de_cima(pagina: Page) -> bool:
    """O último diálogo aberto fica por cima e cobre o X dos de baixo."""
    botoes = pagina.locator(s.FECHAR_DIALOGO)
    try:
        abertos = [b for b in botoes.all() if b.is_visible()]
        if not abertos:
            return False
        antes = len(abertos)
        abertos[-1].click(timeout=3_000)
        limite = time.monotonic() + 3
        while time.monotonic() < limite:
            if sum(1 for b in botoes.all() if b.is_visible()) < antes:
                return True
            pagina.wait_for_timeout(200)
    except ErroPlaywright:
        return False
    return False


def _bloqueio_visivel(pagina: Page) -> bool:
    return _visivel(pagina.get_by_text(re.compile(r"acesso foi bloqueado", re.I)))


def _recarregar(pagina: Page) -> None:
    try:
        pagina.reload(wait_until="domcontentloaded", timeout=15_000)
    except ErroPlaywright:
        pagina.goto(s.URL_INICIO, wait_until="domcontentloaded", timeout=15_000)


def _codigo_recusado(quadro) -> bool:
    """O Keycloak recarrega a tela com o aviso e o campo vazio; antes disso o aviso antigo ainda aparece."""
    try:
        campo = quadro.locator(s.CODIGO_USO_UNICO)
        if not _visivel(campo) or campo.input_value(timeout=1_000) != "":
            return False
        # O id do aviso muda com a versão do Keycloak ("input-error", "input-error-otp-code").
        texto = quadro.locator("body").inner_text(timeout=1_000)
        return codigo_foi_recusado(texto, True)
    except ErroPlaywright:
        return False


def _visivel(campo) -> bool:
    try:
        return campo.is_visible()
    except ErroPlaywright:
        return False


def _esperar_simulador(pagina: Page, espera_ms: int = ESPERA_LOGIN_MS) -> bool:
    """Os avisos de comissão e de bloqueio abrem segundos depois da home: fecha pelo X
    enquanto espera o botão do simulador."""
    simulador = pagina.get_by_role("button", name=s.BOTAO_SIMULADOR)
    limite = time.monotonic() + espera_ms / 1000
    while time.monotonic() < limite:
        if _visivel(simulador):
            return True
        _fechar_avisos(pagina)
        pagina.wait_for_timeout(500)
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
    return formulario.texto_do_login(pagina)
