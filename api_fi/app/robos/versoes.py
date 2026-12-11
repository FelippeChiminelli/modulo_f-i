"""Escolha da versão do veículo quando a placa traz mais de uma no portal do banco."""


def indice_da_versao(opcoes: list[str], versao: str | None) -> int | None:
    """Uma opção só: ela. Várias: a que bate com a versão escolhida pelo vendedor."""
    if len(set(opcoes)) == 1:
        return 0
    if not versao:
        return None
    procurada = " ".join(versao.split()).casefold()
    for comparar in (lambda t: t.casefold() == procurada, lambda t: procurada in t.casefold()):
        for indice, texto in enumerate(opcoes):
            if comparar(texto):
                return indice
    return None
