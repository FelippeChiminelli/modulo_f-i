"""Telas do BBC Digital (originação de veículos). Login pelo Keycloak e fluxo em três telas.

A simulação para na tela "Simulação". O "Avançar" dela segue para os dados do cliente e a
proposta; não é clicado. O "Avançar" dos bens cria um rascunho, igual ao que a loja faz à mão.
"""

import re

URL_INICIO = "https://veiculos.bancobbcdigital.com.br/propostas"
HOST_PORTAL = "veiculos.bancobbcdigital.com.br"
HOST_LOGIN = "auth.bbcdigital.com.br"

USUARIO = "input[name=email]"
SENHA = "input[name=password]"
BOTAO_ENTRAR = "Faça seu login"
ERRO_LOGIN = "#input-error, [id*=error], [class*=alert], [role=alert]"
BLOQUEIO = re.compile(r"you have been blocked|unable to access", re.IGNORECASE)
# Desafio ou recusa da Cloudflare em português, na abertura ou depois do login.
DESAFIO_HUMANO = re.compile(
    r"n[aã]o foi poss[ií]vel confirmar que voc[eê] [eé] humano|"
    r"confirme que [eé] humano|"
    r"executando verifica[cç][aã]o de seguran[cç]a",
    re.IGNORECASE,
)

BOTAO_NOVA = "Iniciar nova proposta"
CPF = "input[name=document]"
CELULAR = "input[name=phone]"
BOTAO_AVANCAR = "Avançar"
AVISO = ".MuiAlert-message, .MuiSnackbarContent-message, .MuiDialog-paper, [role=alert]"

BOTAO_ADICIONAR = "Adicionar bem"
SUBTOTAL = "Subtotal dos bens listados"
UF = "[role=combobox]"
PLACA = "input[name=plate]"
BOTAO_PESQUISAR = "Pesquisar"
CARTAO = "Valor de mercado"
SEM_VEICULO = "Não conseguimos achar o veículo"
BOTAO_CARTAO = "button[class*=card-edit-button]"
VALOR_VENDA = "input[name=sellValue]"
BOTAO_CONFIRMAR_BEM = "Adicionar Bem"
ENTRADA = "input[name=monetaryDownPaymentValue]"
# Tour de novidades (driver.js) que escurece a tela e cobre os botões; o × só fecha.
DICA = ".driver-popover"
FECHAR_DICA = ".driver-popover-close-btn"

API_SIMULACAO = "/v1/funding/simulation"
