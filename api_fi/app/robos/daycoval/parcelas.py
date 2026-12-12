"""Espera os cards de parcela do Daycoval, parando cedo quando o cálculo do banco falha.

Sem as parcelas, o portal deixa o carregamento girando na tela; o motivo só vem na
resposta do CalcularParcelasCompleta (ex.: "Token inválido" ou HTTP 504).
"""

import re
import time
from collections.abc import Iterator
from contextlib import contextmanager

from playwright.sync_api import Page, Response

from app.robos.daycoval import seletores as s
from app.robos.json_portal import json_da_resposta
from app.robos.modelos import PortalIndisponivel

# O gateway do Daycoval devolve 504 por volta de 60 s; a espera precisa passar disso para ler o motivo.
ESPERA_PARCELAS_MS = 90_000
_INTERVALO_MS = 500
# O portal repete o motivo e anexa os valores: "Token inválido – Token inválido - VlVenda: ...".
_SEPARADOR = re.compile(r"\s[-\u2013\u2014\ufffd]\s")


@contextmanager
def ouvir_calculo(pagina: Page) -> Iterator[list[str]]:
    """Guarda as recusas do cálculo de parcelas enquanto o bloco roda."""
    recusas: list[str] = []

    def _ao_responder(resposta: Response) -> None:
        if s.API_PARCELAS not in resposta.url:
            return
        if resposta.status >= 500:
            recusas.append(f"o servidor do banco não respondeu (HTTP {resposta.status})")
            return
        recusa = recusa_do_calculo(json_da_resposta(resposta))
        if recusa:
            recusas.append(recusa)

    pagina.on("response", _ao_responder)
    try:
        yield recusas
    finally:
        pagina.remove_listener("response", _ao_responder)


def esperar_parcelas(pagina: Page, recusas: list[str]) -> None:
    limite = time.monotonic() + ESPERA_PARCELAS_MS / 1000
    parcela = pagina.locator(s.PARCELA).first
    while time.monotonic() < limite:
        if recusas:
            falha = PortalIndisponivel("O Daycoval não calculou as parcelas.")
            falha.mensagem_banco = f"O Daycoval recusou o cálculo das parcelas: {recusas[-1]}"
            raise falha
        if parcela.is_visible():
            return
        pagina.wait_for_timeout(_INTERVALO_MS)
    raise PortalIndisponivel("O Daycoval não mostrou as parcelas a tempo.")


def recusa_do_calculo(corpo) -> str | None:
    """'Token inválido – Token inválido - VlVenda: 65196 - ...' -> 'Token inválido'."""
    if not isinstance(corpo, dict) or corpo.get("IsResponseOk") is not False:
        return None
    mensagens = [str(m) for m in corpo.get("ErrorMessage") or [] if m]
    if not mensagens:
        return "erro sem descrição"
    return _SEPARADOR.split(mensagens[0].strip())[0].strip() or mensagens[0].strip()
