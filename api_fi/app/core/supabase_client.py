import threading

from supabase import Client, create_client

from app.core.config import get_config_base

# Um cliente por thread: a conexão HTTP/2 do httpx não é segura entre threads e,
# depois de um "connection reset", continua no pool falhando em toda requisição.
_local = threading.local()


def get_supabase() -> Client:
    """Retorna o cliente Supabase (service role key) da thread atual."""
    cliente = getattr(_local, "cliente", None)
    if cliente is None:
        settings = get_config_base()
        cliente = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
        _local.cliente = cliente
    return cliente


def descartar_supabase() -> None:
    """Força a thread atual a abrir uma conexão nova na próxima chamada."""
    _local.cliente = None
