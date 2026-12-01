"""Worker da fila de simulações: uv run --extra robo python -m app.simulacoes

Cada thread reserva uma simulação por vez; com WORKER_CONCORRENCIA=2 dois bancos
(ou dois vendedores) simulam em paralelo, cada um no seu navegador.
"""

import logging
import socket
import threading
import time

from app.core.config import ConfigWorker, get_config_worker
from app.simulacoes import repositorio
from app.simulacoes.processador import processar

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
    try:
        while any(thread.is_alive() for thread in threads):
            time.sleep(1)
    except KeyboardInterrupt:
        log.info("Encerrando após as simulações em andamento")
        parar.set()
        for thread in threads:
            thread.join()


def _laco(config: ConfigWorker, parar: threading.Event, worker_id: str) -> None:
    while not parar.is_set():
        try:
            simulacao = repositorio.reservar_simulacao(worker_id)
        except Exception:
            log.exception("Falha ao consultar a fila")
            simulacao = None
        if simulacao is None:
            parar.wait(config.WORKER_INTERVALO_SEGUNDOS)
            continue
        log.info("Simulação %s no banco %s", simulacao["id"], simulacao["banco"])
        try:
            processar(simulacao, config)
        except Exception:
            log.exception("Falha ao gravar o desfecho da simulação %s", simulacao["id"])


if __name__ == "__main__":
    main()
