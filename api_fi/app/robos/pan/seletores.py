"""Telas do go!PAN Veículos. A proposta é aberta só para leitura, sem contratar."""

import re

URL_LOGIN = "https://veiculos.bancopan.com.br/login"
URL_INICIO = "**/captura/inicio"
URL_COMPARADOR = "**/comparador**"

COOKIES = "#onetrust-reject-all-handler"
USUARIO = "#login"
SENHA = "#password"
BOTAO_ENTRAR = "Entrar"
# Validação do reCAPTCHA e emissão do token, no gateway do Pan.
API_LOGIN = re.compile(r"/auxiliar/v\d+/recaptcha|/autenticacao/")

TITULO_AGENTE = "h1.doc-verify__modal__title"
AGENTE = "#certifiedAgent-value"
AGENTE_PRIMEIRO = "#certifiedAgent-0"
OPERADOR = "#commercialOperator-value"
OPERADOR_PRIMEIRO = "#commercialOperator-0"
SALVAR_AGENTE = "form.doc-verify__modal button.mahoe-button__primary"

CPF = "input[placeholder='000.000.000-00']"
CELULAR = "input[formcontrolname='cellNumber']"
NASCIMENTO = "input[formcontrolname='bornDate']"
PLACA = "input[aria-controls='listbox-plate']"
SEM_VEICULO = "Sem veículo para esta placa"
VALOR = "input[inputid='value']"
ENTRADA = "input[inputid='requestedEntry']"
UF = "input[placeholder='UF']"
BOTAO_SIMULAR = "Simular"
BOTAO_CARREGANDO = "Carregando"
BOTAO_VER_PROPOSTA = "Visualizar proposta"
TITULO_RECUSA = "Proposta recusada"
MODAL_PRE_ANALISE = "app-modal-pre-analysis"
FECHAR_PRE_ANALISE = "app-modal-pre-analysis button.pan-mahoe-modal__close"
CONTINUAR_PRE_ANALISE = "app-modal-pre-analysis button.pan-mahoe-button--continue"
