"""Utilidades de tela compartilhadas pelos robôs dos bancos."""

import base64
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Locator, Page

log = logging.getLogger(__name__)

TAMANHO_MAXIMO_AVISO = 500


def aviso_visivel(pagina: Page, seletores: tuple[str, ...]) -> str | None:
    """Texto do primeiro alerta/diálogo visível do portal, para repassar ao vendedor."""
    for seletor in seletores:
        try:
            for elemento in pagina.locator(seletor).all():
                if elemento.is_visible():
                    texto = " ".join(elemento.inner_text(timeout=2_000).split())
                    # Diálogo ainda vazio mostra só o nome do ícone ("close"), que esconderia o erro real.
                    if " " in texto:
                        return texto[:TAMANHO_MAXIMO_AVISO]
        except ErroPlaywright:
            continue
    return None


def fechar_sempre(pagina: Page, aviso: str, fechar: str) -> None:
    """Propaganda ou dica de novidade que cobre a tela e trava os cliques: antes de cada ação,
    se ela estiver visível, o Playwright clica no fechar."""
    pagina.add_locator_handler(pagina.locator(aviso).first, lambda *_: pagina.locator(fechar).first.click())


def ja_logado(pagina: Page, campo_login: Locator, area_logada: re.Pattern[str], espera_ms: int = 15_000) -> bool:
    """Com a sessão guardada, o portal pula do login para a área logada logo depois de carregar.
    Espera o que vier primeiro: o campo de login (False) ou o endereço da área logada (True)."""
    limite = time.monotonic() + espera_ms / 1000
    while time.monotonic() < limite:
        if area_logada.search(pagina.url):
            return True
        try:
            if campo_login.first.is_visible():
                return False
        except ErroPlaywright:
            pass
        pagina.wait_for_timeout(250)
    return False


def ler_painel(pagina: Page, titulo: str, ler: Callable[[], str], fechar: str = "close") -> str:
    """Abre o painel lateral só para ler e fecha pelo ícone, sem confirmar nada."""
    pagina.get_by_text(titulo, exact=True).first.click()
    pagina.wait_for_timeout(1_500)
    try:
        return ler()
    except ErroPlaywright:
        return ""
    finally:
        pagina.get_by_text(fechar, exact=True).locator("visible=true").last.click()
        pagina.wait_for_timeout(500)


def salvar_captura(pagina: Page, pasta: Path | None, prefixo: str) -> None:
    if pasta is None:
        return
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{prefixo}-{datetime.now():%Y%m%d-%H%M%S}"
    try:
        # A página inteira espera as fontes carregarem; pelo túnel da loja isso estoura e o print se perde.
        (pasta / f"{nome}.png").write_bytes(_png_da_tela(pagina))
    except ErroPlaywright:
        log.warning("Print da tela %s não saiu", prefixo, exc_info=True)
        return
    try:
        # O HTML mostra os seletores reais da tela, para ajustar o robô quando o portal muda.
        (pasta / f"{nome}.html").write_text(pagina.content(), encoding="utf-8")
    except ErroPlaywright:
        log.info("HTML da tela %s não saiu", prefixo)


def clicar_x_do_aviso(pagina: Page, marca: re.Pattern[str]) -> bool:
    """Clica o ícone no canto do aviso e espera ele sumir.
    Entendi, Continuar, Confirmar e Salvar não são clicados."""
    titulo = _menor_visivel(pagina.get_by_text(marca))
    caixa = _caixa_do_aviso(titulo) if titulo is not None else None
    if titulo is None or caixa is None:
        return False
    for ponto in _cantos_do_x(pagina, caixa):
        pagina.mouse.click(ponto[0], ponto[1])
        try:
            titulo.wait_for(state="hidden", timeout=2_000)
            return True
        except ErroPlaywright:
            continue
    return False


# O aviso que está fechando some no meio da medida; sem limite, ela espera os 30s padrão da página.
_MEDIDA_MS = 1_000


def _menor_visivel(titulo: Locator) -> Locator | None:
    """O texto do aviso também está nos pais. O menor é o rótulo, não a página inteira."""
    melhor = None
    menor = 10**9
    try:
        candidatos = titulo.all()
    except ErroPlaywright:
        return None
    for elemento in candidatos:
        try:
            if not elemento.is_visible():
                continue
            caixa = elemento.bounding_box(timeout=_MEDIDA_MS)
        except ErroPlaywright:
            continue
        if caixa and 0 < caixa["width"] < menor:
            melhor = elemento
            menor = caixa["width"]
    return melhor


def _caixa_do_aviso(titulo: Locator) -> dict[str, float] | None:
    try:
        base = titulo.bounding_box(timeout=_MEDIDA_MS)
    except ErroPlaywright:
        return None
    escolhida = None
    no = titulo
    for _ in range(8):
        no = no.locator("xpath=..")
        try:
            caixa = no.bounding_box(timeout=_MEDIDA_MS)
        except ErroPlaywright:
            break
        if not caixa or not base or caixa["width"] > 900 or caixa["height"] > 800:
            break
        if caixa["y"] <= base["y"] + 4 and caixa["width"] >= base["width"]:
            escolhida = caixa
    return escolhida


def _cantos_do_x(pagina: Page, caixa: dict[str, float]) -> list[tuple[float, float]]:
    """Ícones pequenos, sem texto, no canto superior direito do próprio cartão e por cima
    de tudo naquele ponto. O cabeçalho do portal (início, sino, avatar) fica fora do cartão."""
    try:
        pontos = pagina.evaluate(_JS_CANTOS_DO_X, caixa)
    except ErroPlaywright:
        return []
    unicos: list[tuple[float, float]] = []
    for x, y in pontos:
        if all(abs(x - ux) > 6 or abs(y - uy) > 6 for ux, uy in unicos):
            unicos.append((x, y))
    return unicos[:3]


_JS_CANTOS_DO_X = """(caixa) => {
    const proibido = /entendi|continuar|confirmar|salvar/i;
    // Ícone de fonte (Material): o texto "close" é desenhado como X.
    const nomeDoX = /^(close|clear|fechar|x|×|✕)$/i;
    const esquerda = caixa.x + caixa.width * 0.6, direita = caixa.x + caixa.width;
    const topo = caixa.y, base = caixa.y + caixa.height * 0.45;
    const noPonto = (px, py) => {
        let raiz = document, achado = null;
        for (let i = 0; i < 10; i += 1) {
            const el = raiz.elementFromPoint(px, py);
            if (!el || el === achado) break;
            achado = el;
            if (!el.shadowRoot) break;
            raiz = el.shadowRoot;
        }
        return achado;
    };
    const todos = [];
    const andar = (raiz) => raiz.querySelectorAll('*').forEach(el => {
        todos.push(el);
        if (el.shadowRoot) andar(el.shadowRoot);
    });
    andar(document);
    const pontos = [];
    for (const el of todos) {
        const r = el.getBoundingClientRect();
        if (r.width < 6 || r.height < 6 || r.width > 56 || r.height > 56) continue;
        const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
        if (cx < esquerda || cx > direita || cy < topo || cy > base) continue;
        const texto = (el.innerText || el.textContent || '').trim();
        if (texto.length > 2 && !nomeDoX.test(texto)) continue;
        if (proibido.test(el.getAttribute('aria-label') || '')) continue;
        const acima = noPonto(cx, cy);
        if (!acima) continue;
        const pequeno = acima.getBoundingClientRect().width <= 56;
        if (!(acima === el || el.contains(acima) || (acima.contains(el) && pequeno))) continue;
        pontos.push([cx, cy]);
    }
    pontos.sort((a, b) => (b[0] - a[0]) || (a[1] - b[1]));
    return pontos;
}"""


def _png_da_tela(pagina: Page) -> bytes:
    """A área visível. O atalho do navegador não espera as fontes; o print comum é o reserva."""
    try:
        sessao = pagina.context.new_cdp_session(pagina)
        resultado = sessao.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        return base64.b64decode(resultado["data"])
    except ErroPlaywright:
        return pagina.screenshot(full_page=False, timeout=8_000, animations="disabled")
