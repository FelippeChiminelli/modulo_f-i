"""Telas do C6 Auto (originação lojista). A simulação para na etapa 2 de 3, com as parcelas.

CONTINUAR segue para a proposta e CONFIRMAR, nas configurações do lojista, muda o retorno.
Nenhum dos dois é clicado. O Confirmar do modal de UF só segue a simulação.
"""

import re

URL_LOGIN = "https://c6auto.com.br/originacaolojista/login"
AREA_LOGADA = re.compile(r"/originacaolojista/(shopkeeper-panel|pre-analysis|simulation)")

BOTAO_INICIAR = "#submit-button"
USUARIO = "#username"
SENHA = "#password"
BOTAO_ACESSAR = "#kc-login"
ERRO_LOGIN = "#input-error, .alert-error, .kc-feedback-text"
BOTAO_NOVA = "CRIAR UMA NOVA PROPOSTA"
# Login com várias lojas: "Qual loja você quer acessar hoje?". AVANÇAR só confirma a loja.
PERGUNTA_LOJA = re.compile(r"qual loja voc[eê] quer acessar", re.IGNORECASE)
BOTAO_AVANCAR_LOJA = re.compile(r"^avan[cç]ar$", re.IGNORECASE)
# Aviso "Sua senha expira em N dias" depois do login; adiar só fecha o aviso.
BOTAO_TROCAR_DEPOIS = "TROCAR SENHA DEPOIS"
# Comunicado de campanha que o C6 abre por cima do painel; o X só fecha.
COMUNICADO = "app-massive-communication-modal"
FECHAR_COMUNICADO = "app-massive-communication-modal [mat-dialog-close]"

CPF = "[formcontrolname=numeroDocumento]"
CELULAR = "[formcontrolname=celular]"
NASCIMENTO = "[formcontrolname=dataDeNascimento]"
UF = "[formcontrolname=ufDeLicenciamento]"
PLACA = "[formcontrolname=plateNumber]"
MARCA = "[formcontrolname=marca]"
MODELO = "[formcontrolname=modelo]"
VALOR = "[formcontrolname=valorDoVeiculo]"
ENTRADA = "[formcontrolname=valorDeEntrada]"
ERROS_CAMPO = "mat-error"
BOTAO_SIMULAR = "SIMULAR"

PARCELA = re.compile(r"^\s*\d+x de R\$")
PARCELA_RESUMO = re.compile(r"(\d+) parcelas de R\$\s*([\d.]+,\d{2})")
PARCELA_CUSTOS = re.compile(r"Parcelas (\d+)x de R\$\s*([\d.]+,\d{2})")
RECUSA = "Proposta não atende requisitos"
INDISPONIVEL = "Sistema indisponível"
CUSTOS = "Custos detalhados"
# Entrada mínima, recomendada e máxima só aparecem como pontos no círculo da entrada.
MARCADORES = "wl-slider circle.marker"
LOJISTA = "Configurações do lojista"
RETORNO = "[formcontrolname=percentage]"
FECHAR = "close"
