"""Telas do AutoFin Creditas. A simulação para nas parcelas.

Iniciar financiamento segue para o crédito. Simular novamente abre outra proposta.
Nenhum dos dois é clicado.
"""

import re

URL_LOGIN = "https://autofin.prod.creditas.io/sign-in"

USUARIO = "#username"
SENHA = "#password"
BOTAO_LOGIN = "#login"
BOTAO_NOVA = "Nova simulação"
BOTAO_CONTINUAR = "Continuar"

CPF = "#CPF"
RECUSA_CPF = re.compile(r"n[ãa]o alcan[çc]ou os requisitos", re.IGNORECASE)
PLACA = "#plate"
MARCA = "[name='brand']"
MODELO = "[name='model']"
OPCAO = "[role='option']"
UF = "[name='licensingState']"
PRECO = "#priceField"
MOTORISTA_NAO = "#performsPaidActivityNo"

ENTRADA = "#currentDownValueField"
VENCIMENTO = "[id='Melhor dia de pagamento']"
PARCELA_48 = "#radio-installments-48"

ESTADOS = {
    "AC": "Acre",
    "AL": "Alagoas",
    "AP": "Amapá",
    "AM": "Amazonas",
    "BA": "Bahia",
    "CE": "Ceará",
    "DF": "Distrito Federal",
    "ES": "Espírito Santo",
    "GO": "Goiás",
    "MA": "Maranhão",
    "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais",
    "PA": "Pará",
    "PB": "Paraíba",
    "PR": "Paraná",
    "PE": "Pernambuco",
    "PI": "Piauí",
    "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul",
    "RO": "Rondônia",
    "RR": "Roraima",
    "SC": "Santa Catarina",
    "SP": "São Paulo",
    "SE": "Sergipe",
    "TO": "Tocantins",
}
