"""Frases que dizem ao vendedor o que fazer quando a simulação não sai.

O CRM mostra a mensagem do erro como está. Cada uma termina dizendo onde corrigir: no lead
(dados do cliente), na simulação (veículo e valores), na credencial (cadastro da loja) ou
em outro banco, quando este não atende o veículo.
"""

NO_LEAD = "Corrija no lead e simule de novo."
NA_SIMULACAO = "Ajuste na simulação e simule de novo."
NA_CREDENCIAL = "Corrija em F&I › Credenciais dos bancos e simule de novo."
OUTROS_BANCOS = "Para este veículo, use os outros bancos."
SUPORTE = "Avise o suporte do Aucta."

ENTRADA_MAIOR_QUE_VALOR = f"A entrada precisa ser menor que o valor do veículo. {NA_SIMULACAO}"
SEM_UF = f"Informe a UF de licenciamento do veículo. {NA_SIMULACAO}"
NASCIMENTO_INVALIDO = f"A data de nascimento do cliente está inválida. {NO_LEAD}"


def seguros_incluidos(nomes: list[str]) -> str | None:
    """Seguros que o banco já deixa marcados entram no valor financiado e nas parcelas."""
    if not nomes:
        return None
    if len(nomes) == 1:
        return f"Valores com {nomes[0]} incluído."
    return f"Valores com {', '.join(nomes[:-1])} e {nomes[-1]} incluídos."


def falta_do_cliente(banco: str, campo: str) -> str:
    """banco com artigo: "O C6", "A Creditas"."""
    return f"{banco} exige {campo} do cliente. Cadastre no lead e simule de novo."


def placa_nao_encontrada(banco: str) -> str:
    return (
        f"{banco} não encontrou o veículo pela placa. Confira a placa na simulação; "
        "se estiver certa, este banco não tem o veículo no cadastro dele."
    )


def dados_recusados(banco: str, detalhe: str) -> str:
    return f"{banco} não aceitou os dados: {detalhe}. Corrija no lead ou na simulação e simule de novo."
