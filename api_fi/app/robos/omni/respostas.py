"""Respostas da API do Omni+ que o robô lê: análise do cliente, placa e simulação.

O portal decide sozinho quando chama cada uma (a primeira simulação sai segundos depois de a
tela abrir), então o robô escuta todas e espera a que precisa.
"""

import json
import re
import time
from typing import Any, Callable

from playwright.sync_api import Page, Response

from app.robos.modelos import ErroRobo, PortalIndisponivel
from app.robos.omni import seletores as s
from app.robos.tela import aviso_visivel

_ANALISE_PENDENTE = re.compile(r"an[aá]lise pendente|ainda n[aã]o foi conclu[ií]da", re.IGNORECASE)

_ESCUTADAS = (s.API_ANALISE, s.API_PLACA, s.API_SIMULACAO)
_RESULTADOS_DE_RECUSA = {"REFUSED", "REJECTED", "DENIED", "REPROVED", "DECLINED"}


class Respostas:
    def __init__(self, pagina: Page):
        self.pagina = pagina
        self.ultimas: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {api: [] for api in _ESCUTADAS}
        pagina.on("response", self._anotar)

    def _anotar(self, resposta: Response) -> None:
        api = api_escutada(resposta.url, resposta.request.method)
        if api is None:
            return
        try:
            corpo = resposta.json()
        except Exception:
            return
        self.ultimas[api].append((_json(resposta.request.post_data), corpo if isinstance(corpo, dict) else {}))

    def contar(self, api: str) -> int:
        return len(self.ultimas[api])

    def ultima(self, api: str, desde: int = 0) -> tuple[dict[str, Any], dict[str, Any]] | None:
        lista = self.ultimas[api]
        return lista[-1] if len(lista) > desde else None

    def achar(self, api: str, desde: int, condicao: Callable[[dict[str, Any]], bool]):
        """Última resposta recebida depois de `desde` cuja requisição atende a condição."""
        return next((par for par in reversed(self.ultimas[api][desde:]) if condicao(par[0])), None)

    def recusa(self) -> bool:
        """A análise de crédito terminou sem deixar seguir."""
        ultima = self.ultima(s.API_ANALISE)
        if not ultima or ultima[1].get("analysisStatus") != "DONE":
            return False
        corpo = ultima[1]
        pendencia = corpo.get("analysisPending") or {}
        return pendencia.get("proceed") is False or str(corpo.get("analysisResult")).upper() in _RESULTADOS_DE_RECUSA

    def esperar(self, pronto: Callable[[], bool], espera_s: int, etapa: str) -> bool:
        """True quando `pronto`; False se a análise recusou antes. Esgotado o tempo, portal lento.
        Análise pendente não é queda do site: o banco não simulou este cliente."""
        limite = time.monotonic() + espera_s
        while time.monotonic() < limite:
            if pronto():
                return True
            if self.recusa():
                return False
            pendente = aviso_visivel(self.pagina, (s.AVISO,))
            if eh_analise_pendente(pendente):
                falha = ErroRobo("O Omni não concluiu a análise deste cliente.")
                falha.mensagem_banco = pendente
                raise falha
            self.pagina.wait_for_timeout(500)
        raise PortalIndisponivel(f"O Omni não passou {etapa}.")


def api_escutada(url: str, metodo: str) -> str | None:
    """POST em /simulation/ (não só /simulation/details) conta como a simulação do veículo."""
    if metodo == "OPTIONS":
        return None
    if metodo == "POST" and "/simulation/" in url:
        return s.API_SIMULACAO
    return next((api for api in _ESCUTADAS if api in url), None)


def eh_analise_pendente(texto: str | None) -> bool:
    """O diálogo pede para tentar de novo porque a análise do cliente não terminou."""
    return bool(texto and _ANALISE_PENDENTE.search(texto))


def _json(texto: str | None) -> dict[str, Any]:
    try:
        dados = json.loads(texto or "")
    except ValueError:
        return {}
    return dados if isinstance(dados, dict) else {}
