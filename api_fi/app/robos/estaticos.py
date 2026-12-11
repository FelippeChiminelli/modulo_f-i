"""Cache, em memória, dos arquivos fixos dos portais (código, estilos, fontes e imagens).

Cada simulação abre um contexto limpo e baixaria tudo de novo. Pelo túnel, isso desce pela
internet da loja e sobe do computador dela até o servidor: só o Daycoval passa de 20 MB por
simulação, e com vários bancos juntos a página estoura o tempo. Por isso o arquivo fixo é
baixado pelo servidor e guardado por VALIDADE_SEGUNDOS; o túnel fica para o que identifica a loja.
"""

import re
import threading
import time

from playwright.sync_api import APIRequestContext, APIResponse, Route
from playwright.sync_api import Error as ErroPlaywright

TIPOS = frozenset({"script", "stylesheet", "font", "image"})
VALIDADE_SEGUNDOS = 6 * 60 * 60
# O código principal do C6 passa de 16 MB.
MAXIMO_POR_ARQUIVO = 30 * 1024 * 1024
MAXIMO_TOTAL = 300 * 1024 * 1024
ESPERA_DIRETO_MS = 20_000
# O corpo guardado já vem descomprimido; repassar estes cabeçalhos faria o navegador decodificar de novo.
_CABECALHOS_DESCARTADOS = frozenset({"content-encoding", "content-length", "transfer-encoding"})
# O captcha pontua o navegador pelo IP e pela sessão: vindo do servidor ou do cache, o login é barrado.
_CAPTCHA = re.compile(r"google\.com/recaptcha|gstatic\.com/recaptcha|recaptcha\.net|hcaptcha\.com", re.IGNORECASE)

_trava = threading.Lock()
_arquivos: dict[str, tuple[float, int, dict[str, str], bytes]] = {}
_total = 0


def servir(rota: Route, direto: APIRequestContext | None = None) -> bool:
    """Atende do cache ou baixa e guarda. Devolve False para o que não é arquivo fixo.

    Com `direto`, o arquivo vem pela internet do servidor, sem passar pelo túnel da loja;
    só o que o portal recusar por esse caminho desce pelo túnel."""
    pedido = rota.request
    if pedido.resource_type not in TIPOS or pedido.method != "GET" or _CAPTCHA.search(pedido.url):
        return False
    guardado = _obter(pedido.url)
    if guardado:
        status, cabecalhos, corpo = guardado
        rota.fulfill(status=status, headers=cabecalhos, body=corpo)
        return True
    try:
        resposta = (direto and _baixar_direto(direto, pedido.url, pedido.headers)) or rota.fetch()
        corpo = resposta.body()
        if resposta.status == 200:
            _guardar(pedido.url, resposta.status, resposta.headers, corpo)
        rota.fulfill(response=resposta, body=corpo)
    except ErroPlaywright:
        # A página fechou no meio do download, ou a rede caiu: o navegador vê o arquivo falhar.
        try:
            rota.abort()
        except ErroPlaywright:
            pass
    return True


def _baixar_direto(direto: APIRequestContext, url: str, cabecalhos: dict[str, str]) -> APIResponse | None:
    try:
        resposta = direto.get(url, headers=cabecalhos, timeout=ESPERA_DIRETO_MS, fail_on_status_code=False)
    except ErroPlaywright:
        return None
    return resposta if resposta.status == 200 else None


def limpar() -> None:
    global _total
    with _trava:
        _arquivos.clear()
        _total = 0


def _obter(url: str) -> tuple[int, dict[str, str], bytes] | None:
    with _trava:
        item = _arquivos.get(url)
        if not item:
            return None
        guardado_em, status, cabecalhos, corpo = item
        if time.monotonic() - guardado_em > VALIDADE_SEGUNDOS:
            _remover(url)
            return None
        return status, cabecalhos, corpo


def _guardar(url: str, status: int, cabecalhos: dict[str, str], corpo: bytes) -> None:
    global _total
    if len(corpo) > MAXIMO_POR_ARQUIVO:
        return
    limpos = {nome: valor for nome, valor in cabecalhos.items() if nome.lower() not in _CABECALHOS_DESCARTADOS}
    with _trava:
        _remover(url)
        while _arquivos and _total + len(corpo) > MAXIMO_TOTAL:
            _remover(next(iter(_arquivos)))
        _arquivos[url] = (time.monotonic(), status, limpos, corpo)
        _total += len(corpo)


def _remover(url: str) -> None:
    global _total
    item = _arquivos.pop(url, None)
    if item:
        _total -= len(item[3])
