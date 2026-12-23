"""Robô do BBC Digital.

Login por e-mail e senha no Keycloak do banco, telas de cliente e bens, e leitura da resposta
da simulação. Não clica no Avançar da tela "Simulação", que segue para a proposta.
"""

import re
import time
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos.bbc import seletores as s
from app.robos.bbc.formulario import preencher_e_simular
from app.robos.bbc.leitura import ler_simulacao
from app.robos.modelos import (
    ComputadorDesconectado,
    CredencialInvalida,
    ErroRobo,
    PedidoSimulacao,
    PortalIndisponivel,
    ResultadoSimulacao,
    exigir_internet_da_loja,
)
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, fechar_sempre, salvar_captura

ESPERA_MS = 30_000
ESPERA_ABERTURA_MS = 90_000
ESPERA_LOGIN_S = 60
VIEWPORT = {"width": 1440, "height": 1400}
_AVISOS = (s.AVISO,)
_SENHA_RECUSADA = re.compile(r"senha|usu[áa]rio|e-?mail|inv[áa]lid|incorret|bloquead", re.IGNORECASE)


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    exigir_internet_da_loja(proxy_socks, "BBC")
    # O site fica atrás da Cloudflare, que bloqueia o Chromium do Playwright no envio do login:
    # precisa do Google Chrome (canal "chrome") e de nada bloqueado.
    with abrir_pagina(
        proxy_socks, visivel, canal, espera_ms=ESPERA_MS, viewport=VIEWPORT, bloquear_recursos=False
    ) as pagina:
        fechar_sempre(pagina, s.DICA, s.FECHAR_DICA)
        try:
            _entrar(pagina, usuario, senha, bool(proxy_socks))
            return ler_simulacao(preencher_e_simular(pagina, pedido), pedido.entrada)
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "bbc")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:220]
            falha = PortalIndisponivel(f"O portal do BBC não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "bbc")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str, pelo_tunel: bool) -> None:
    _abrir_login(pagina, pelo_tunel)
    for tentativa in range(2):
        _enviar_login(pagina, usuario, senha)
        if _esperar_painel(pagina, pelo_tunel):
            return
        if tentativa == 0 and _falha_humana(pagina):
            _abrir_login(pagina, pelo_tunel)
            continue
        break
    if _falha_humana(pagina) or _desafio_visivel(pagina):
        _falha_cloudflare(pelo_tunel)
    raise PortalIndisponivel("O BBC não abriu o painel depois do login.")


def _abrir_login(pagina: Page, pelo_tunel: bool) -> None:
    try:
        pagina.goto(s.URL_INICIO, wait_until="domcontentloaded", timeout=ESPERA_ABERTURA_MS)
        # Bloqueio e desafio da Cloudflare não têm o campo de usuário: sem isto, a espera vai até o fim.
        pagina.locator(s.USUARIO).or_(pagina.get_by_text(s.BLOQUEIO)).or_(
            pagina.get_by_text(s.DESAFIO_HUMANO)
        ).first.wait_for(state="visible", timeout=ESPERA_ABERTURA_MS)
    except ErroPlaywright as erro:
        if _desafio_visivel(pagina) or _bloqueio_visivel(pagina):
            _falha_cloudflare(pelo_tunel)
        raise PortalIndisponivel(f"Portal do BBC não abriu: {erro.message.splitlines()[0]}") from erro
    if _desafio_visivel(pagina) and not _usuario_visivel(pagina):
        _esperar_sair_do_desafio(pagina, pelo_tunel)
    _conferir_bloqueio(pagina, pelo_tunel)
    if _desafio_visivel(pagina) and not _usuario_visivel(pagina):
        _falha_cloudflare(pelo_tunel)


def _enviar_login(pagina: Page, usuario: str, senha: str) -> None:
    for seletor, texto in ((s.USUARIO, usuario.strip()), (s.SENHA, senha)):
        campo = pagina.locator(seletor)
        campo.click()
        campo.press_sequentially(texto, delay=60)
    pagina.get_by_role("button", name=s.BOTAO_ENTRAR).click()


def _esperar_painel(pagina: Page, pelo_tunel: bool) -> bool:
    # O retorno do login é um redirecionamento com #fragmento: o endereço muda sem "load".
    limite = time.monotonic() + ESPERA_LOGIN_S
    while time.monotonic() < limite:
        if s.HOST_PORTAL in pagina.url and s.HOST_LOGIN not in pagina.url:
            pagina.get_by_role("button", name=s.BOTAO_NOVA).wait_for(state="visible")
            return True
        if _falha_humana(pagina):
            return False
        _recusa_login(pagina, pelo_tunel)
        pagina.wait_for_timeout(500)
    return False


def _esperar_sair_do_desafio(pagina: Page, pelo_tunel: bool) -> None:
    limite = time.monotonic() + ESPERA_ABERTURA_MS / 1000
    while time.monotonic() < limite:
        if _usuario_visivel(pagina) or _bloqueio_visivel(pagina):
            return
        if not _desafio_visivel(pagina):
            return
        pagina.wait_for_timeout(400)
    _falha_cloudflare(pelo_tunel)


def _conferir_bloqueio(pagina: Page, pelo_tunel: bool) -> None:
    if not _bloqueio_visivel(pagina):
        return
    _falha_cloudflare(pelo_tunel)


def _falha_cloudflare(pelo_tunel: bool) -> None:
    if not pelo_tunel:
        raise ComputadorDesconectado(
            "O BBC bloqueia o acesso pela internet do servidor. "
            "Deixe o computador da loja conectado ao Aucta Agente e simule de novo."
        )
    falha = PortalIndisponivel("A proteção do site do BBC (Cloudflare) bloqueou o acesso pela internet da loja.")
    falha.mensagem_banco = "Acesso bloqueado pela proteção do site do BBC. Tente novamente mais tarde."
    raise falha


def _texto(pagina: Page) -> str:
    try:
        return pagina.locator("body").inner_text()
    except ErroPlaywright:
        return ""


def _bloqueio_visivel(pagina: Page) -> bool:
    return bool(s.BLOQUEIO.search(_texto(pagina)))


def _desafio_visivel(pagina: Page) -> bool:
    return bool(s.DESAFIO_HUMANO.search(_texto(pagina)))


def _falha_humana(pagina: Page) -> bool:
    return "confirmar que você é humano" in _texto(pagina).casefold()


def _usuario_visivel(pagina: Page) -> bool:
    try:
        return pagina.locator(s.USUARIO).first.is_visible()
    except ErroPlaywright:
        return False


def _recusa_login(pagina: Page, pelo_tunel: bool) -> None:
    _conferir_bloqueio(pagina, pelo_tunel)
    aviso = aviso_visivel(pagina, (s.ERRO_LOGIN,))
    if aviso and _SENHA_RECUSADA.search(aviso):
        falha = CredencialInvalida("Usuário ou senha recusados pelo BBC")
        falha.mensagem_banco = aviso
        raise falha
