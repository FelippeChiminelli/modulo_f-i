"""Código de acesso pedido pelo banco no login (ex.: código de uso único do Itaú).

O robô chama `pedir(aviso)` com o navegador parado na tela do código. A simulação segue
processando, com o aviso do código no resultado, para a fila não entregar a vaga a outro banco.
O vendedor digita o código no CRM e o robô segue com ele.
"""

import time

from app.robos.modelos import PedirCodigo
from app.simulacoes import repositorio

# Precisa caber no WORKER_LIMITE_SEGUNDOS (300 s), que vale também para a espera.
ESPERA_CODIGO_S = 120
INTERVALO_S = 2


def pedido_de_codigo(simulacao_id: str) -> PedirCodigo:
    def pedir(aviso: str | None = None) -> str | None:
        repositorio.consumir_codigo(simulacao_id)  # descarta código de um pedido anterior
        if not repositorio.aguardar_codigo(simulacao_id, aviso):
            return None
        limite = time.monotonic() + ESPERA_CODIGO_S
        while time.monotonic() < limite:
            codigo = repositorio.consumir_codigo(simulacao_id)
            if codigo:
                return codigo if repositorio.retomar_processamento(simulacao_id) else None
            time.sleep(INTERVALO_S)
        repositorio.retomar_processamento(simulacao_id)
        return None

    return pedir
