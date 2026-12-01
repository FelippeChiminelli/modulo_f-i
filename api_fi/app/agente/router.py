from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, status

from app.agente import servico
from app.agente.schemas import ConfigTunel, DispositivoAtivado, NovaAtivacao, Sinal
from app.core.seguranca import ChaveInvalida

router = APIRouter(prefix="/agente", tags=["Agente"])

SegredoAgente = Annotated[str, Header(alias="X-Agente-Segredo")]


@router.post("/ativacoes", response_model=DispositivoAtivado, status_code=status.HTTP_201_CREATED)
def ativar(pedido: NovaAtivacao) -> DispositivoAtivado:
    try:
        return servico.ativar(pedido)
    except ChaveInvalida as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(erro)) from erro
    except servico.NaoAutorizado as erro:
        raise HTTPException(
            status.HTTP_410_GONE, "Pacote já usado ou expirado; baixe um novo no Aucta"
        ) from erro


@router.post("/dispositivos/{dispositivo_id}/sinal", response_model=ConfigTunel)
def registrar_sinal(dispositivo_id: UUID, sinal: Sinal, segredo: SegredoAgente) -> ConfigTunel:
    try:
        return servico.registrar_sinal(str(dispositivo_id), segredo, sinal.versao_agente)
    except servico.NaoAutorizado as erro:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Dispositivo revogado ou desconhecido"
        ) from erro
