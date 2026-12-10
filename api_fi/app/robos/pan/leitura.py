"""Converte o cartão do comparador do Pan em ResultadoSimulacao."""

import re
from decimal import Decimal

from app.robos.modelos import ErroRobo, OpcaoParcela, PortalIndisponivel, ResultadoSimulacao

_PARCELA = re.compile(
    r"(\d+)\s*x\s*R\$\s*([\d.]+,\d{2})\s*(Aprovado|Avaliar|Reprovado)?",
    re.IGNORECASE,
)
_REAIS = re.compile(r"R\$\s*([\d.]+)(?:,(\d{1,2}))?")
_MODELO = re.compile(r"([A-Z]{2,}(?:\s+\S+){1,14}?)\s+(20\d{2})\s+-\s+R\$")
_RECUSA = re.compile(r"reprovad|recusad|negad|n[ãa]o aprov|n[ãa]o conseguimos aprovar|sem oferta", re.IGNORECASE)
_SITUACAO = {"aprovado": "aprovado", "avaliar": "avaliar", "reprovado": "desconhecida"}


def digitos_nascimento(valor: str) -> str:
    """AAAA-MM-DD ou DD/MM/AAAA viram os 8 dígitos da máscara de data."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
        ano, mes, dia = valor.split("-")
        return f"{dia}{mes}{ano}"
    digitos = re.sub(r"\D", "", valor)
    if len(digitos) != 8:
        raise ErroRobo("Data de nascimento inválida")
    return digitos


def digitos_telefone(valor: str) -> str:
    """Celular com DDD. Aceita o 55 na frente, como o CRM grava o telefone do lead."""
    digitos = re.sub(r"\D", "", valor or "")
    if digitos.startswith("55") and len(digitos) in (12, 13):
        digitos = digitos[2:]
    if len(digitos) not in (10, 11):
        raise ErroRobo("Informe o celular do cliente com DDD.")
    return digitos


def ler_ofertas(texto: str) -> ResultadoSimulacao:
    plano = " ".join(texto.split())
    parcelas = _parcelas(plano)
    if not parcelas and _RECUSA.search(plano):
        return ResultadoSimulacao(status="reprovado", mensagem=plano[:500], veiculo=nome_do_veiculo(plano))
    if not parcelas:
        raise PortalIndisponivel("O Pan não mostrou as parcelas")

    return ResultadoSimulacao(
        status="reprovado" if _RECUSA.search(plano) else "aprovado",
        veiculo=nome_do_veiculo(plano),
        valor_veiculo=_rotulo(plano, "Venda"),
        entrada=_rotulo(plano, "Entrada"),
        valor_financiado=_rotulo(plano, "Financiado"),
        prazo_selecionado=parcelas[0].prazo,
        parcelas=parcelas,
    )


def nome_do_veiculo(texto: str) -> str | None:
    achados = list(_MODELO.finditer(" ".join(texto.split())))
    if not achados:
        return None
    achado = achados[-1]
    return f"{achado.group(1)} {achado.group(2)}"


def _parcelas(texto: str) -> list[OpcaoParcela]:
    vistas: dict[int, OpcaoParcela] = {}
    for achado in _PARCELA.finditer(texto):
        prazo = int(achado.group(1))
        valor = _reais(f"R$ {achado.group(2)}")
        if valor is None:
            continue
        situacao = _SITUACAO.get((achado.group(3) or "aprovado").casefold(), "aprovado")
        vistas.setdefault(prazo, OpcaoParcela(prazo=prazo, valor=valor, situacao=situacao))
    return list(vistas.values())


def _rotulo(texto: str, nome: str) -> Decimal | None:
    achado = re.search(rf"{nome}:\s*(R\$\s*[\d.]+(?:,\d{{1,2}})?)", texto, re.IGNORECASE)
    return _reais(achado.group(1)) if achado else None


def _reais(texto: str) -> Decimal | None:
    achado = _REAIS.search(texto)
    if not achado:
        return None
    inteiro = achado.group(1).replace(".", "")
    centavos = (achado.group(2) or "00").ljust(2, "0")
    return Decimal(f"{inteiro}.{centavos}")
