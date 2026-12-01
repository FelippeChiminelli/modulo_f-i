from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.seguranca import TAMANHO_MINIMO_SEGREDO


class NovaAtivacao(BaseModel):
    token: str = Field(min_length=32, max_length=200)
    nome_dispositivo: str = Field(min_length=1, max_length=80)
    sistema: Literal["windows", "macos"]
    ssh_public_key: str = Field(max_length=200)
    segredo: str = Field(min_length=TAMANHO_MINIMO_SEGREDO, max_length=200)


class ConfigTunel(BaseModel):
    host: str
    porta: int
    usuario: str
    host_fingerprint: str
    porta_remota: int


class DispositivoAtivado(BaseModel):
    dispositivo_id: UUID
    tunel: ConfigTunel


class Sinal(BaseModel):
    versao_agente: str = Field(max_length=40)
