"""Sobe o print da tela de erro para o Storage e apaga a cópia local, que tem dados do cliente.

O arquivo fica em fi-capturas/{empresa_id}/{simulacao_id}.png. Quem abre é a mesma pessoa
que já pode ver a simulação (o vendedor dono, ou o admin da loja).
"""

import logging
import shutil
import tempfile
from pathlib import Path

from app.core.supabase_client import get_supabase

log = logging.getLogger(__name__)

BUCKET = "fi-capturas"


def pasta_da_simulacao(base: str, simulacao_id: str) -> Path:
    """Uma pasta por simulação. Sem pasta configurada, usa o temporário: o servidor deixa
    WORKER_PASTA_CAPTURAS vazio para não guardar dados de cliente no disco."""
    raiz = Path(base) if base else Path(tempfile.gettempdir()) / "fi-capturas"
    return raiz / simulacao_id


def publicar(pasta: Path | None, empresa_id: str | None, simulacao_id: str) -> str | None:
    """Devolve o caminho no Storage, ou None quando não há print ou o envio falhou."""
    png = _mais_recente(pasta)
    if png is None or not empresa_id:
        if empresa_id:
            log.warning("Simulação %s terminou sem print", simulacao_id)
        descartar(pasta)
        return None
    caminho = f"{empresa_id}/{simulacao_id}.png"
    try:
        get_supabase().storage.from_(BUCKET).upload(
            caminho,
            png.read_bytes(),
            file_options={"content-type": "image/png", "upsert": "true"},
        )
    except Exception:
        log.exception("Não enviei o print da simulação %s", simulacao_id)
        caminho = None
    descartar(pasta)
    return caminho


def apagar_publicada(empresa_id: str | None, simulacao_id: str) -> None:
    """A tentativa seguinte deu certo: o print do erro anterior sai do Storage."""
    if not empresa_id:
        return
    try:
        get_supabase().storage.from_(BUCKET).remove([f"{empresa_id}/{simulacao_id}.png"])
    except Exception:
        log.exception("Não apaguei o print da simulação %s", simulacao_id)


def descartar(pasta: Path | None) -> None:
    if pasta and pasta.is_dir():
        shutil.rmtree(pasta, ignore_errors=True)


def _mais_recente(pasta: Path | None) -> Path | None:
    if pasta is None or not pasta.is_dir():
        return None
    pngs = list(pasta.glob("*.png"))
    return max(pngs, key=lambda arquivo: arquivo.stat().st_mtime) if pngs else None
