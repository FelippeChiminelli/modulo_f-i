from pathlib import Path
from typing import Protocol

from app.robos.bbc import robo as robo_bbc
from app.robos.bradesco import robo as robo_bradesco
from app.robos.bv import robo as robo_bv
from app.robos.carbank import robo as robo_carbank
from app.robos.c6 import robo as robo_c6
from app.robos.creditas import robo as robo_creditas
from app.robos.daycoval import robo as robo_daycoval
from app.robos.itau import robo as robo_itau
from app.robos.omni import robo as robo_omni
from app.robos.pan import robo as robo_pan
from app.robos.safra import robo as robo_safra
from app.robos.santander import robo as robo_santander
from app.robos.modelos import PedidoSimulacao, ResultadoSimulacao


class Robo(Protocol):
    def __call__(
        self,
        pedido: PedidoSimulacao,
        usuario: str,
        senha: str,
        proxy_socks: str | None = None,
        visivel: bool = False,
        pasta_capturas: Path | None = None,
        canal: str | None = None,
    ) -> ResultadoSimulacao: ...


# Código do banco em fi_bancos -> robô que simula no portal dele.
ROBOS: dict[str, Robo] = {
    "655": robo_bv.simular,
    "341": robo_itau.simular,
    "033": robo_santander.simular,
    "623": robo_pan.simular,
    "342": robo_creditas.simular,
    "707": robo_daycoval.simular,
    "336": robo_c6.simular,
    "237": robo_bradesco.simular,
    "378": robo_bbc.simular,
    "613": robo_omni.simular,
    "393": robo_carbank.simular,
    "422": robo_safra.simular,
}
