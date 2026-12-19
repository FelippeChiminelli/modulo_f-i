"""Telas do Carbank (digital.bancovw.com.br), simulador do Banco VW.

Com a pré-análise ligada, o "Calcular" cria uma simulação no Carbank (POST /api/v1/simulacao),
a mesma que a loja cria à mão. O "Eu quero esse" dos cartões segue para a proposta; não é clicado.
"""

import re

URL_LOGIN = "https://digital.bancovw.com.br/FrontEnd/login"
URL_SIMULADOR = re.compile(r"/FrontEnd/simulador")

USUARIO = "Usuário"
SENHA = "Senha"
BOTAO_ENTRAR = "Entrar"
API_LOGIN = "/api/v2/token"

PRE_ANALISE = "#flagPreAnalise"
NOME = "#nomeCliente"
EMAIL = "#emailCliente"
CPF = "#cpfCliente"
NASCIMENTO = "#dataNascimento"
CELULAR = "#celularCliente"
PLACA = "#Placa"
QUILOMETRAGEM = "#Quilometragem"
MODELO_VAZIO = "#CodigoModelo .ngx-select__placeholder"
MODELO_ABRIR = "#CodigoModelo .ngx-select__toggle"
MODELO_OPCAO = "#CodigoModelo .ngx-select__item"
VERSAO_ABRIR = "#versao .ngx-select__toggle"
VERSAO_OPCAO = "#versao .ngx-select__item"
VALOR_VEICULO = "#ValorFinanciado"
VALOR_ENTRADA = "#ValorEntrada"
PERCENTUAL_ENTRADA = "#PercentualEntrada"
BOTAO_CALCULAR = "Calcular"
ERRO_CAMPO = ".text-danger:visible"

API_EMAIL = "/api/v1/email/validacao"
API_PLACA = "/api/v1/autorizador/veicular/"
API_SIMULACAO = "/api/v1/simulacao"

# O primeiro cartão é o Financiamento Convencional, o único que o robô lê.
CARTAO_OFERTA = ".oferta-box"
AVISO_CARTAO = ".alert-danger"
REGUA_SLIDER = "app-regua-pre-analise input.custom-range"

BOTAO_PRAZOS = "+ prazos"
MODAL = ".modal.show"
FECHAR_MODAL = ".modal.show .close"
PRAZO_NO_MODAL = re.compile(r"\d{1,3}\s*X\s*R\$", re.IGNORECASE)
VENCIMENTO = "Vencimento da 1ª parcela"

AVISOS = (".toast-message", ".alert-danger", ".modal.show .modal-body")
