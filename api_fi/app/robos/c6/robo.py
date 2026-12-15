"""Robô do C6 Auto.

Login pelo Keycloak do C6, etapa 1 (cliente e veículo) e SIMULAR. Para na etapa 2, com as
parcelas na tela. Não clica em CONTINUAR, que segue para a proposta.
"""

import logging
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos import sessoes
from app.robos.c6 import seletores as s
from app.robos.c6.formulario import preencher_e_simular
from app.robos.c6.leitura import frase_celular_em_uso, ler_ofertas
from app.robos.modelos import CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, fechar_sempre, ja_logado, salvar_captura

log = logging.getLogger(__name__)

ESPERA_MS = 30_000
# O site do C6 baixa mais de 20 MB antes do login; pelo túnel da loja, a primeira vez passa de 30 s.
# Depois o cache de arquivos fixos atende e a tela abre em segundos.
ESPERA_ABERTURA_MS = 120_000
VIEWPORT = {"width": 1440, "height": 1400}
_AVISOS = ("mat-dialog-container", "[role='dialog']", s.ERRO_LOGIN)


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    sessao = sessoes.chave("c6", usuario, proxy_socks)
    with abrir_pagina(proxy_socks, visivel, canal, espera_ms=ESPERA_MS, viewport=VIEWPORT, sessao=sessao) as pagina:
        fechar_sempre(pagina, s.COMUNICADO, s.FECHAR_COMUNICADO)
        try:
            _entrar(pagina, usuario, senha)
            return ler_ofertas(preencher_e_simular(pagina, pedido))
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "c6")
            raise
        except ErroPlaywright as erro:
            aviso = aviso_visivel(pagina, _AVISOS)
            frase = frase_celular_em_uso(aviso)
            if frase:
                falha = ErroRobo(o.dados_recusados("O C6", "o celular já foi usado por outro CPF"))
                falha.mensagem_banco = frase
            else:
                motivo = erro.message.splitlines()[0][:220]
                falha = PortalIndisponivel(f"O portal do C6 não respondeu como esperado. {motivo}")
                falha.mensagem_banco = aviso
            salvar_captura(pagina, pasta_capturas, "c6")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="commit", timeout=ESPERA_ABERTURA_MS)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal do C6 não abriu: {erro.message.splitlines()[0]}") from erro
    if ja_logado(pagina, pagina.locator(s.BOTAO_INICIAR), s.AREA_LOGADA, espera_ms=ESPERA_ABERTURA_MS):
        return
    if not pagina.locator(s.BOTAO_INICIAR).is_visible():
        raise PortalIndisponivel("O portal do C6 não terminou de carregar a tela de login.")
    pagina.locator(s.BOTAO_INICIAR).click()
    # Com o cookie do Keycloak ainda válido, o C6 volta direto para o painel, sem pedir senha.
    if ja_logado(pagina, pagina.locator(s.USUARIO), s.AREA_LOGADA, espera_ms=ESPERA_MS):
        return
    pagina.locator(s.USUARIO).fill(usuario)
    pagina.locator(s.SENHA).fill(senha)
    pagina.locator(s.BOTAO_ACESSAR).click()
    nova = pagina.get_by_role("button", name=s.BOTAO_NOVA)
    adiar = pagina.get_by_role("button", name=s.BOTAO_TROCAR_DEPOIS)
    try:
        nova.or_(adiar).first.wait_for(state="visible", timeout=ESPERA_MS)
        if adiar.is_visible():
            log.warning("A senha do C6 deste login está perto de expirar; o aviso foi adiado")
            adiar.click()
            nova.wait_for(state="visible", timeout=ESPERA_MS)
    except ErroPlaywright as erro:
        raise _recusa_login(pagina) from erro


def _recusa_login(pagina: Page) -> Exception:
    aviso = aviso_visivel(pagina, (s.ERRO_LOGIN,))
    if aviso or pagina.locator(s.USUARIO).is_visible():
        falha = CredencialInvalida("Usuário ou senha recusados pelo C6")
        falha.mensagem_banco = aviso
        return falha
    return PortalIndisponivel("O portal do C6 não abriu o painel depois do login.")
