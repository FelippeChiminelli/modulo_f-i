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
    try:
        pagina.goto(s.URL_INICIO, wait_until="domcontentloaded", timeout=ESPERA_ABERTURA_MS)
        # A página de bloqueio da Cloudflare não tem o campo de usuário: sem isto, a espera vai até o fim.
        pagina.locator(s.USUARIO).or_(pagina.get_by_text(s.BLOQUEIO)).first.wait_for(
            state="visible", timeout=ESPERA_ABERTURA_MS
        )
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal do BBC não abriu: {erro.message.splitlines()[0]}") from erro
    _conferir_bloqueio(pagina, pelo_tunel)
    for seletor, texto in ((s.USUARIO, usuario.strip()), (s.SENHA, senha)):
        campo = pagina.locator(seletor)
        campo.click()
        campo.press_sequentially(texto, delay=60)
    pagina.get_by_role("button", name=s.BOTAO_ENTRAR).click()
    # O retorno do login é um redirecionamento com #fragmento: o endereço muda sem "load".
    limite = time.monotonic() + ESPERA_LOGIN_S
    while time.monotonic() < limite:
        if s.HOST_PORTAL in pagina.url and s.HOST_LOGIN not in pagina.url:
            pagina.get_by_role("button", name=s.BOTAO_NOVA).wait_for(state="visible")
            return
        _recusa_login(pagina, pelo_tunel)
        pagina.wait_for_timeout(500)
    raise PortalIndisponivel("O BBC não abriu o painel depois do login.")


def _conferir_bloqueio(pagina: Page, pelo_tunel: bool) -> None:
    if not s.BLOQUEIO.search(pagina.locator("body").inner_text()):
        return
    if not pelo_tunel:
        raise ComputadorDesconectado(
            "O BBC bloqueia o acesso pela internet do servidor. "
            "Deixe o computador da loja conectado ao Aucta Agente e simule de novo."
        )
    falha = PortalIndisponivel("A proteção do site do BBC (Cloudflare) bloqueou o acesso pela internet da loja.")
    falha.mensagem_banco = "Acesso bloqueado pela proteção do site do BBC. Tente novamente mais tarde."
    raise falha


def _recusa_login(pagina: Page, pelo_tunel: bool) -> None:
    _conferir_bloqueio(pagina, pelo_tunel)
    aviso = aviso_visivel(pagina, (s.ERRO_LOGIN,))
    if aviso and _SENHA_RECUSADA.search(aviso):
        falha = CredencialInvalida("Usuário ou senha recusados pelo BBC")
        falha.mensagem_banco = aviso
        raise falha
