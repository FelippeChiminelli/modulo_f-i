import hmac
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, status
from fastapi.responses import PlainTextResponse

from app.agente import servico
from app.core.config import get_settings

router = APIRouter(prefix="/interno", include_in_schema=False)


@router.get("/chaves-autorizadas", response_class=PlainTextResponse)
def chaves_autorizadas(
    fingerprint: Annotated[str, Query(max_length=100)],
    token: Annotated[str, Header(alias="X-Interno-Token")],
) -> str:
    if not hmac.compare_digest(token, get_settings().INTERNO_TOKEN):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED)

    linha = servico.linha_authorized_keys(fingerprint)
    if linha is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return linha
