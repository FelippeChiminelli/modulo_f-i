"""Robô do C6 Auto.

Login pelo Keycloak do C6, etapa 1 (cliente e veículo) e SIMULAR. Para na etapa 2, com as
parcelas na tela. Não clica em CONTINUAR, que segue para a proposta.
"""

import time
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos import sessoes
from app.robos.c6 import seletores as s
from app.robos.c6.formulario import preencher_e_simular
from app.robos.c6.leitura import frase_celular_em_uso, ler_ofertas
from app.robos.c6.login import ESPERA_MS, entrar as _entrar
from app.robos.c6.login import esperar_painel as _esperar_painel
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, fechar_sempre, salvar_captura

# O site do C6 baixa mais de 20 MB antes do login; pelo túnel da loja, a primeira vez passa de 30 s.
# Depois o cache de arquivos fixos atende e a tela abre em segundos.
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


