"""Robô do AutoFin Creditas.

A proposta anda por etapas. O robô para na simulação, com as parcelas na tela.
Não clica em Iniciar financiamento nem em Simular novamente.
"""

from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos import sessoes
from app.robos.creditas import seletores as s
from app.robos.creditas.formulario import preencher_e_simular
from app.robos.creditas.leitura import ler_ofertas
from app.robos.modelos import CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, salvar_captura

ESPERA_LOGIN_MS = 40_000
VIEWPORT = {"width": 1440, "height": 1600}
_AVISOS = ("[role='alert']", "[class*='error']")


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    sessao = sessoes.chave("creditas", usuario, proxy_socks)
    with abrir_pagina(proxy_socks, visivel, canal, espera_ms=ESPERA_LOGIN_MS, viewport=VIEWPORT, sessao=sessao) as pagina:
        try:
            _entrar(pagina, usuario, senha)
            return ler_ofertas(preencher_e_simular(pagina, pedido))
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "creditas")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:220]
            falha = PortalIndisponivel(f"O portal da Creditas não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "creditas")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="domcontentloaded")
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal da Creditas não abriu: {erro.message.splitlines()[0]}") from erro
    nova = pagina.get_by_role("button", name=s.BOTAO_NOVA)
    pagina.locator(s.USUARIO).or_(nova).first.wait_for(state="visible")
    if nova.is_visible():
        return
    pagina.locator(s.USUARIO).fill(usuario)
    pagina.locator(s.SENHA).fill(senha)
    pagina.locator(s.BOTAO_LOGIN).click()
    try:
        pagina.get_by_role("button", name=s.BOTAO_NOVA).wait_for(state="visible", timeout=25_000)
    except ErroPlaywright as erro:
        raise _recusa_login(pagina) from erro


def _recusa_login(pagina: Page) -> Exception:
    try:
        texto = " ".join(pagina.locator("body").inner_text(timeout=2_000).split())
    except ErroPlaywright:
        texto = ""
    if any(trecho in texto.casefold() for trecho in ("inválid", "invalida", "incorret", "não confere")):
        return CredencialInvalida("Usuário ou senha recusados pela Creditas")
    return PortalIndisponivel("O portal da Creditas não abriu depois do login.")
