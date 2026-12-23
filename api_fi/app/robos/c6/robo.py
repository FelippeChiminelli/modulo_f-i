"""Robô do C6 Auto.

Login pelo Keycloak do C6, etapa 1 (cliente e veículo) e SIMULAR. Para na etapa 2, com as
parcelas na tela. Não clica em CONTINUAR, que segue para a proposta.
"""

import logging
import time
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Locator, Page

from app.robos import orientacao as o
from app.robos import sessoes
from app.robos.c6 import seletores as s
from app.robos.c6.formulario import preencher_e_simular
from app.robos.c6.loja import escolher as escolher_loja_c6
from app.robos.c6.loja import visivel as loja_visivel
from app.robos.c6.leitura import frase_celular_em_uso, ler_ofertas
from app.robos.modelos import CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, fechar_sempre, salvar_captura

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
            _entrar(pagina, usuario, senha, pedido.empresa or "")
            abrir_nova_proposta(pagina)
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


def abrir_nova_proposta(pagina: Page, espera_ms: int = ESPERA_MS) -> None:
    """O painel às vezes abre pelo endereço, sem o botão. Espera, recarrega uma vez e só então clica."""
    if _clicar_nova_proposta(pagina, espera_ms):
        return
    try:
        pagina.reload(wait_until="domcontentloaded", timeout=espera_ms)
    except ErroPlaywright:
        pass
    if _clicar_nova_proposta(pagina, espera_ms):
        return
    if _abrir_pre_analise(pagina, espera_ms):
        return
    raise PortalIndisponivel("O C6 não mostrou o botão de nova proposta.")


def _clicar_nova_proposta(pagina: Page, espera_ms: int) -> bool:
    if not _esperar_botao_nova(pagina, espera_ms):
        return False
    try:
        pagina.get_by_role("button", name=s.BOTAO_NOVA).click()
        return True
    except ErroPlaywright:
        return False


def _abrir_pre_analise(pagina: Page, espera_ms: int) -> bool:
    """Quando o painel não mostra o botão, a etapa 1 ainda abre pelo endereço."""
    try:
        pagina.goto(_url_pre_analise(pagina), wait_until="domcontentloaded", timeout=espera_ms)
        pagina.locator(s.CPF).wait_for(state="visible", timeout=espera_ms)
        return True
    except ErroPlaywright:
        return False


def _url_pre_analise(pagina: Page) -> str:
    if "/originacaolojista/" in pagina.url:
        return pagina.url.split("/originacaolojista/")[0] + "/originacaolojista/pre-analysis"
    return "https://c6auto.com.br/originacaolojista/pre-analysis"


def _esperar_botao_nova(pagina: Page, espera_ms: int) -> bool:
    botao = pagina.get_by_role("button", name=s.BOTAO_NOVA)
    limite = time.monotonic() + espera_ms / 1000
    while time.monotonic() < limite:
        try:
            if botao.first.is_visible():
                return True
        except ErroPlaywright:
            pass
        pagina.wait_for_timeout(200)
    return False


def _entrar(pagina: Page, usuario: str, senha: str, empresa: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="commit", timeout=ESPERA_ABERTURA_MS)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal do C6 não abriu: {erro.message.splitlines()[0]}") from erro
    if _aguardar(pagina, empresa, pagina.locator(s.BOTAO_INICIAR), ESPERA_ABERTURA_MS):
        return
    pagina.locator(s.BOTAO_INICIAR).click()
    # Com o cookie do Keycloak ainda válido, o C6 volta direto para o painel, sem pedir senha.
    if _aguardar(pagina, empresa, pagina.locator(s.USUARIO), ESPERA_MS):
        return
    pagina.locator(s.USUARIO).fill(usuario)
    pagina.locator(s.SENHA).fill(senha)
    pagina.locator(s.BOTAO_ACESSAR).click()
    _esperar_painel(pagina, empresa)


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


def _esperar_painel(pagina: Page, empresa: str) -> None:
    """O painel, o aviso de senha ou a lista de lojas. A lista aparece quando o login atende várias."""
    nova = pagina.get_by_role("button", name=s.BOTAO_NOVA)
    adiar = pagina.get_by_role("button", name=s.BOTAO_TROCAR_DEPOIS)
    try:
        nova.or_(adiar).or_(pagina.get_by_text(s.PERGUNTA_LOJA)).first.wait_for(state="visible", timeout=ESPERA_MS)
    except ErroPlaywright as erro:
        raise _recusa_login(pagina) from erro
    if loja_visivel(pagina):
        escolher_loja_c6(pagina, empresa)
        try:
            nova.or_(adiar).first.wait_for(state="visible", timeout=ESPERA_MS)
        except ErroPlaywright as erro:
            raise _recusa_login(pagina) from erro
    if adiar.is_visible():
        log.warning("A senha do C6 deste login está perto de expirar; o aviso foi adiado")
        adiar.click()
        nova.wait_for(state="visible", timeout=ESPERA_MS)


def _recusa_login(pagina: Page) -> Exception:
    aviso = aviso_visivel(pagina, (s.ERRO_LOGIN,))
    if aviso or pagina.locator(s.USUARIO).is_visible():
        falha = CredencialInvalida("Usuário ou senha recusados pelo C6")
        falha.mensagem_banco = aviso
        return falha
    return PortalIndisponivel("O portal do C6 não abriu o painel depois do login.")
