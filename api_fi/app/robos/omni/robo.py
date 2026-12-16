"""Robô do Omni+ (Omni Financeira).

Login por usuário e senha, CPF, telefone, placa e leitura da resposta da simulação. Não clica no
"Continuar" da tela de resultado, que segue para a proposta.
"""

import re
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos.modelos import CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.navegador import abrir_pagina
from app.robos.omni import seletores as s
from app.robos.omni.formulario import preencher_e_simular
from app.robos.omni.leitura import ler_simulacao
from app.robos.tela import aviso_visivel, fechar_sempre, salvar_captura

ESPERA_MS = 30_000
ESPERA_ABERTURA_MS = 60_000
VIEWPORT = {"width": 1440, "height": 1100}
_AVISOS = (s.AVISO,)


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    # Com os estáticos em cache, o painel do Omni às vezes abre em branco depois do login.
    with abrir_pagina(
        proxy_socks, visivel, canal, espera_ms=ESPERA_MS, viewport=VIEWPORT,
        bloquear_recursos=False, cache_estaticos=False,
    ) as pagina:
        fechar_sempre(pagina, s.COMUNICADO, s.FECHAR_COMUNICADO)
        try:
            _entrar(pagina, usuario, senha)
            return ler_simulacao(preencher_e_simular(pagina, pedido), pedido)
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "omni")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:220]
            falha = PortalIndisponivel(f"O portal do Omni não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "omni")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="load", timeout=ESPERA_ABERTURA_MS)
        manutencao = pagina.get_by_text(re.compile(r"site em manuten", re.I))
        pagina.locator(s.USUARIO).or_(manutencao).first.wait_for(state="visible", timeout=ESPERA_ABERTURA_MS)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal do Omni não abriu: {erro.message.splitlines()[0]}") from erro
    if manutencao.count():
        raise PortalIndisponivel("O portal do Omni está em manutenção. Simule de novo mais tarde.")
    for seletor, texto in ((s.USUARIO, usuario.strip()), (s.SENHA, senha)):
        campo = pagina.locator(seletor)
        campo.click()
        campo.press_sequentially(texto, delay=50)
    with pagina.expect_response(lambda r: s.API_LOGIN in r.url and r.request.method == "POST") as resposta:
        pagina.get_by_role("button", name=s.BOTAO_ENTRAR).click()
    if resposta.value.status in (400, 401, 403):
        falha = CredencialInvalida("Usuário ou senha recusados pelo Omni")
        falha.mensagem_banco = _mensagem_login(resposta.value) or aviso_visivel(pagina, _AVISOS)
        raise falha
    _esperar_painel(pagina)


def _esperar_painel(pagina: Page) -> None:
    nova = pagina.locator(s.BOTAO, has_text=s.BOTAO_NOVA)
    try:
        nova.wait_for(state="visible", timeout=ESPERA_ABERTURA_MS)
    except ErroPlaywright:
        pagina.reload(wait_until="load")
        nova.wait_for(state="visible", timeout=ESPERA_ABERTURA_MS)


def _mensagem_login(resposta) -> str | None:
    try:
        corpo = resposta.json()
    except Exception:
        return None
    if not isinstance(corpo, dict):
        return None
    mensagem = corpo.get("message") or " ".join(m for m in corpo.get("messages") or [] if isinstance(m, str))
    return mensagem if isinstance(mensagem, str) and mensagem else None
