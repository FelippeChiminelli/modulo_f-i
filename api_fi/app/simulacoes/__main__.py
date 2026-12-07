"""Worker da fila de simulações: uv run --extra robo python -m app.simulacoes

Cada thread reserva uma simulação por vez; com WORKER_CONCORRENCIA=2 dois bancos
(ou dois vendedores) simulam em paralelo. Cada thread mantém o próprio navegador aberto.
"""

import logging
import socket
import threading
import time

from app.core.config import ConfigWorker, get_config_worker
from app.core.supabase_client import descartar_supabase
from app.robos.navegador import fechar_navegador
from app.simulacoes import repositorio
from app.simulacoes.processador import ERRO_INESPERADO, processar

log = logging.getLogger("app.simulacoes")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(threadName)s %(levelname)s %(message)s")
    config = get_config_worker()
    parar = threading.Event()
    threads = [
        threading.Thread(target=_laco, args=(config, parar, f"{socket.gethostname()}-{n}"), name=f"worker-{n}")
        for n in range(config.WORKER_CONCORRENCIA)
    ]
    for thread in threads:
        thread.start()
    log.info("Worker de simulações iniciado com %d threads", len(threads))
    proxima_varredura = 0.0
    try:
        while any(thread.is_alive() for thread in threads):
            agora = time.monotonic()
            if agora >= proxima_varredura:
                _encerrar_travadas(config)
                proxima_varredura = agora + 15
            time.sleep(1)
    except KeyboardInterrupt:
        log.info("Encerrando após as simulações em andamento")
        parar.set()
        for thread in threads:
            thread.join()


def _encerrar_travadas(config: ConfigWorker) -> None:
    try:
        encerradas = repositorio.expirar_travadas(config.WORKER_LIMITE_SEGUNDOS)
    except Exception as erro:
        log.warning("Falha ao encerrar simulações travadas: %r", erro)
        descartar_supabase()
        return
    if encerradas:
        log.info("%d simulação(ões) encerrada(s) por tempo esgotado", encerradas)


def _laco(config: ConfigWorker, parar: threading.Event, worker_id: str) -> None:
    try:
        _atender_fila(config, parar, worker_id)
    finally:
        fechar_navegador()


def _atender_fila(config: ConfigWorker, parar: threading.Event, worker_id: str) -> None:
    while not parar.is_set():
        try:
            simulacao = repositorio.reservar_simulacao(worker_id)
        except Exception as erro:
            log.warning("Falha ao consultar a fila: %r", erro)
            descartar_supabase()
            simulacao = None
        if simulacao is None:
            parar.wait(config.WORKER_INTERVALO_SEGUNDOS)
            continue
        log.info("Simulação %s no banco %s", simulacao["id"], simulacao["banco"])
        try:
            processar(simulacao, config)
        except Exception:
            log.exception("Falha ao gravar o desfecho da simulação %s", simulacao["id"])
            try:
                repositorio.finalizar_simulacao(
                    simulacao["id"], "erro", erro=ERRO_INESPERADO, erro_tipo="inesperado"
                )
            except Exception:
                log.exception("Não foi possível gravar o erro da simulação %s", simulacao["id"])


if __name__ == "__main__":
    main()
