"""Navegador compartilhado pelos robôs.

Cada thread do worker deixa um Chromium aberto e cria, por simulação, um contexto: uma janela
isolada, com cookies, cache e proxy próprios. Abrir o processo custa segundos e centenas de MB;
o contexto custa milissegundos. O Playwright síncrono não pode ser usado entre threads, por isso
um navegador por thread.
"""

import logging
import os
import re
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator

from playwright.sync_api import APIRequestContext, Browser, Page, Playwright, Route, sync_playwright
from playwright.sync_api import Error as ErroPlaywright

from app.robos import estaticos, sessoes

log = logging.getLogger(__name__)

# O Chromium acumula memória com o uso; renovar o processo de tempos em tempos limpa isso.
SIMULACOES_POR_NAVEGADOR = 40
# Fontes ficam liberadas: os portais desenham os ícones com fonte, e sem ela o ícone vira palavra e a tela muda.
TIPOS_BLOQUEADOS = frozenset({"image", "media"})
RASTREADORES = re.compile(
    r"hotjar\.(com|io)|google-analytics\.com|googletagmanager\.com|doubleclick\.net"
    r"|facebook\.(com|net)|clarity\.ms|analytics\.tiktok\.com"
)


@dataclass
class _Aberto:
    playwright: Playwright
    navegador: Browser
    modo: tuple[bool, str | None]
    agente: str
    usos: int = 0
    direto: APIRequestContext | None = None


_local = threading.local()


@contextmanager
def abrir_pagina(
    proxy_socks: str | None,
    visivel: bool,
    canal: str | None,
    *,
    espera_ms: int,
    viewport: dict[str, int] | None = None,
    bloquear_recursos: bool = True,
    cache_estaticos: bool = True,
    sessao: str | None = None,
) -> Iterator[Page]:
    """Página nova num contexto isolado. Com `sessao`, começa com os cookies do último login e,
    se a simulação terminar sem erro, guarda os cookies atuais para a próxima."""
    aberto = _navegador(visivel, canal)
    opcoes: dict[str, Any] = {"locale": "pt-BR", "timezone_id": "America/Sao_Paulo", "user_agent": aberto.agente}
    if viewport:
        opcoes["viewport"] = viewport
    if proxy_socks:
        opcoes["proxy"] = {"server": f"socks5://{proxy_socks}"}
    estado = sessoes.obter(sessao) if sessao else None
    if estado:
        opcoes["storage_state"] = estado
    contexto = aberto.navegador.new_context(**opcoes)
    direto = _cliente_direto(aberto) if proxy_socks and cache_estaticos else None
    try:
        if bloquear_recursos or cache_estaticos:
            contexto.route("**/*", lambda rota: _filtrar(rota, bloquear_recursos, cache_estaticos, direto))
        else:
            contexto.route(RASTREADORES, lambda rota: rota.abort())
        pagina = contexto.new_page()
        pagina.set_default_timeout(espera_ms)
        yield pagina
        if sessao:
            sessoes.guardar(sessao, contexto.storage_state())
    except BaseException:
        if sessao:
            sessoes.descartar(sessao)
        raise
    finally:
        _fechar_contexto(contexto)
        aberto.usos += 1
        if aberto.usos >= SIMULACOES_POR_NAVEGADOR:
            fechar_navegador()


def fechar_navegador() -> None:
    """Fecha o navegador desta thread; o próximo `abrir_pagina` abre outro."""
    aberto: _Aberto | None = getattr(_local, "aberto", None)
    _local.aberto = None
    if aberto is None:
        return
    fechamentos = (aberto.direto.dispose,) if aberto.direto else ()
    for fechar in (*fechamentos, aberto.navegador.close, aberto.playwright.stop):
        try:
            fechar()
        except Exception:
            log.debug("Navegador já estava fechado", exc_info=True)


def _navegador(visivel: bool, canal: str | None) -> _Aberto:
    aberto: _Aberto | None = getattr(_local, "aberto", None)
    if aberto and aberto.modo == (visivel, canal) and aberto.navegador.is_connected():
        return aberto
    fechar_navegador()
    # Sem isto, o print da tela espera as fontes. Pelo túnel da loja elas não carregam e o arquivo não sai.
    os.environ["PW_TEST_SCREENSHOT_NO_FONTS_READY"] = "1"
    playwright = sync_playwright().start()
    try:
        navegador = playwright.chromium.launch(
            channel=canal,
            headless=not visivel,
            args=["--disable-blink-features=AutomationControlled"],
            ignore_default_args=["--enable-automation"],
        )
    except BaseException:
        playwright.stop()
        raise
    _local.aberto = _Aberto(playwright, navegador, (visivel, canal), _agente_sem_headless(navegador))
    return _local.aberto


def _agente_sem_headless(navegador: Browser) -> str:
    """BV e outros portais derrubam a conexão quando o user agent contém HeadlessChrome."""
    pagina = navegador.new_page()
    try:
        return pagina.evaluate("navigator.userAgent").replace("HeadlessChrome", "Chrome")
    finally:
        pagina.close()


def _cliente_direto(aberto: _Aberto) -> APIRequestContext:
    """Cliente HTTP sem proxy, da thread, para os arquivos fixos não ocuparem o túnel da loja."""
    if aberto.direto is None:
        aberto.direto = aberto.playwright.request.new_context(user_agent=aberto.agente)
    return aberto.direto


def _filtrar(rota: Route, bloquear_recursos: bool, cache_estaticos: bool, direto: APIRequestContext | None) -> None:
    pedido = rota.request
    if RASTREADORES.search(pedido.url) or (bloquear_recursos and pedido.resource_type in TIPOS_BLOQUEADOS):
        rota.abort()
    elif not (cache_estaticos and estaticos.servir(rota, direto)):
        rota.fallback()


def _fechar_contexto(contexto) -> None:
    try:
        contexto.close()
    except ErroPlaywright:
        log.debug("Contexto já estava fechado", exc_info=True)
