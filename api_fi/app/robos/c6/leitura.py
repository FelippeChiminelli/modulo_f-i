"""Converte a etapa 2 do C6 (parcelas e custos detalhados) em ResultadoSimulacao."""

import re
from decimal import Decimal

from app.robos.modelos import OpcaoParcela, PortalIndisponivel, ResultadoSimulacao, Seguro, Tarifa
from app.robos.valores import ler_percentual, ler_reais

_REAIS = r"R\$\s*[\d.]+,\d{2}"
_PARCELA = re.compile(r"(\d+)x de R\$\s*([\d.]+,\d{2})", re.IGNORECASE)
_RECUSA = re.compile(r"Proposta n[ãa]o atende requisitos\s*(.*?)\s*(?:AJUSTAR PROPOSTA|VOLTAR PARA O IN[ÍI]CIO|$)", re.IGNORECASE)
_CELULAR_EM_USO = re.compile(r"celular em uso|celular.{0,60}outro cpf", re.IGNORECASE)
_FRASE_CELULAR = (
    "O número de celular inserido já foi utilizado por outro CPF. "
    "Cadastre outro celular no lead e simule de novo."
)
_GRAUS_DO_CIRCULO = Decimal(320)
_CENTAVOS = Decimal("0.01")
_SEGUROS = ("Seguro proteção financeira", "Seguro proteção premiada")
_TARIFAS = (
    ("Tarifa de avaliação do bem", "Tarifa de avaliação do bem"),
    ("Tarifa de cadastro", "Tarifa de cadastro"),
    ("Registro do contrato", "Registro contrato"),
    ("IOF", r"Imposto \(IOF\)"),
)


def frase_celular_em_uso(texto: str | None) -> str | None:
    """O diálogo pede para trocar o celular ou continuar. Não é queda do site, e nenhum botão é clicado."""
    if texto and _CELULAR_EM_USO.search(texto):
        return _FRASE_CELULAR
    return None


def ler_ofertas(texto: str) -> ResultadoSimulacao:
    plano = " ".join(texto.split())
    recusa = _RECUSA.search(plano)
    if recusa and not _PARCELA.search(plano):
        motivo = recusa.group(1).strip()
        return ResultadoSimulacao(status="reprovado", mensagem=f"Proposta não atende requisitos. {motivo}".strip()[:500])

    chance = re.search(r"(\w+ chances de aprova[çc][ãa]o)", plano, re.IGNORECASE)
    situacao = "aprovado" if chance and chance.group(1).casefold().startswith("altas") else "avaliar"
    parcelas = _parcelas(plano, situacao)
    if not parcelas:
        raise PortalIndisponivel("O C6 não mostrou as parcelas")
    prazo = _prazo(plano) or parcelas[0].prazo
    parcelas.sort(key=lambda parcela: parcela.prazo != prazo)
    custos = plano[plano.rfind("Custos detalhados"):]
    valor_veiculo = _valor_do_veiculo(plano)
    entrada = _reais(custos, "Valor de entrada")
    limites = limites_da_entrada(plano, valor_veiculo, entrada)
    # O card compara com os outros bancos: financiado é o crédito do veículo, sem seguro, tarifa e IOF.
    liberado = _reais(custos, "Valor liberado")

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=_mensagem(plano, chance),
        veiculo=_veiculo(plano),
        valor_veiculo=valor_veiculo,
        entrada=entrada,
        entrada_minima=limites.get("min"),
        entrada_maxima=limites.get("max"),
        valor_liberado=liberado,
        valor_financiado=liberado,
        prazo_selecionado=prazo,
        parcelas=parcelas,
        taxa_mensal=_percentual(custos, r"Taxa % a\.m"),
        taxa_anual=_percentual(custos, r"Taxa % a\.a"),
        cet_mensal=_percentual(custos, r"CET % a\.m"),
        cet_anual=_percentual(custos, r"CET % a\.a"),
        seguros=_seguros(plano, custos),
        tarifas=_tarifas(custos),
        primeiro_vencimento=_vencimento(plano),
        retorno=_retorno(plano),
    )


def limites_da_entrada(texto: str, valor_veiculo: Decimal | None, entrada: Decimal | None) -> dict[str, Decimal]:
    """O círculo da entrada vai de 0 (0°) ao valor do veículo (320°). O marcador da entrada
    atual confere a escala; se não bater, a tela mudou e os limites ficam de fora.
    O giro vem com 3 casas, por isso o valor sai arredondado ao real."""
    achado = re.search(r"Marcadores:((?:\s+\w+=[-\d.]+)+)", texto)
    if not achado or not valor_veiculo:
        return {}
    graus = {nome: Decimal(giro) for nome, giro in re.findall(r"(\w+)=([-\d.]+)", achado.group(1))}
    em_reais = {nome: (giro / _GRAUS_DO_CIRCULO * valor_veiculo).quantize(Decimal(1)).quantize(_CENTAVOS) for nome, giro in graus.items()}
    atual = em_reais.get("current")
    if entrada is None or atual is None or abs(atual - entrada) > valor_veiculo / 100:
        return {}
    return em_reais


def _parcelas(texto: str, situacao: str) -> list[OpcaoParcela]:
    vistas: dict[int, OpcaoParcela] = {}
    for achado in _PARCELA.finditer(texto):
        valor = ler_reais(achado.group(2))
        if valor is not None:
            vistas.setdefault(int(achado.group(1)), OpcaoParcela(prazo=int(achado.group(1)), valor=valor, situacao=situacao))
    return list(vistas.values())


def _prazo(texto: str) -> int | None:
    achado = re.search(r"(\d+) parcelas de R\$", texto)
    return int(achado.group(1)) if achado else None


def nota_entrada_ajustada(texto: str) -> str | None:
    """O C6 troca a entrada sozinho e avisa no diálogo. A frase fica no card, sem o restante do aviso."""
    if not re.search(r"abaixo do m[ií]nimo|alterado automaticamente", texto, re.IGNORECASE):
        return None
    achado = re.search(
        r"De\s+R\$\s*([\d.]+,\d{2})\s+Para\s+R\$\s*([\d.]+,\d{2})",
        texto,
        re.IGNORECASE,
    )
    if not achado:
        return "A entrada informada ficou abaixo do mínimo do C6 e o banco alterou o valor."
    return (
        f"A entrada de R$ {achado.group(1)} ficou abaixo do mínimo do C6; "
        f"a simulação usou R$ {achado.group(2)}."
    )


def _mensagem(texto: str, chance: re.Match[str] | None) -> str | None:
    partes = [chance.group(1) + "."] if chance else []
    seguros = re.search(r"Valores com .+? incluídos\.", texto)
    if seguros:
        partes.append(seguros.group(0))
    nota = nota_entrada_ajustada(texto)
    if nota:
        partes.append(nota)
    return " ".join(partes) or None


def _veiculo(texto: str) -> str | None:
    achado = re.search(r"SIMULAÇÃO DE FINANCIAMENTO\s+(?:[^|]+\|\s*)?(.+?)\s+•", texto)
    return achado.group(1).strip() if achado else None


def _valor_do_veiculo(texto: str) -> Decimal | None:
    achado = re.search(rf"SIMULAÇÃO DE FINANCIAMENTO.+?•\s*({_REAIS})", texto)
    return ler_reais(achado.group(1)) if achado else None


def _vencimento(texto: str) -> str | None:
    achado = re.search(r"Vencimento:\s*(\d{2}/\d{2}/\d{4})", texto)
    return achado.group(1) if achado else None


def _retorno(texto: str) -> str | None:
    achado = re.search(r"Retorno:\s*(\d+(?:[.,]\d+)?\s*%)", texto)
    return achado.group(1).replace(" ", "") if achado else None


def _reais(texto: str, rotulo: str) -> Decimal | None:
    achado = re.search(rf"{rotulo}\s+{_REAIS}", texto, re.IGNORECASE)
    return ler_reais(achado.group(0)) if achado else None


def _percentual(texto: str, rotulo: str) -> Decimal | None:
    achado = re.search(rf"{rotulo}\s+[\d.,]+\s*%", texto, re.IGNORECASE)
    return ler_percentual(achado.group(0)) if achado else None


def _seguros(texto: str, custos: str) -> list[Seguro]:
    seguros = []
    for nome in _SEGUROS:
        mensal = re.search(rf"{nome}(?:(?!Seguro |inclu[íi]d).){{0,120}}?Por apenas ({_REAIS})", texto, re.IGNORECASE)
        total = _reais(custos, nome)
        parcela = ler_reais(mensal.group(1)) if mensal else None
        if parcela is not None and total is not None:
            seguros.append(Seguro(nome=nome, parcela_mensal=parcela, total=total))
    return seguros


def _tarifas(custos: str) -> list[Tarifa]:
    tarifas = []
    for nome, rotulo in _TARIFAS:
        valor = _reais(custos, rotulo)
        if valor:
            tarifas.append(Tarifa(nome=nome, valor=valor))
    return tarifas
