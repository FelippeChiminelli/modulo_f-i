"""Telas do Bradesco Turbo (originação lojista). Mesma plataforma do C6, em quatro etapas.

A simulação para na etapa 3. "Próximo" segue para Dados adicionais e a proposta; não é clicado.
Nos painéis, "Continuar" (retorno do lojista) e "Ok, entendi" (tarifas) também não.
"""

import re

URL_LOGIN = "https://turbo.bradesco/originacaolojista/login"
PAINEL = "**/shopkeeper-panel**"
SIMULACAO = "**/originacaolojista/simulation**"

USUARIO = "[formcontrolname=username]"
SENHA = "[formcontrolname=password]"
BOTAO_ENTRAR = "Entrar"
# Aviso depois do login quando a senha está para vencer; "Trocar senha depois" só adia o aviso.
SENHA_EXPIRANDO = re.compile(r"senha expira em (\d+) dias?", re.IGNORECASE)
TROCAR_SENHA_DEPOIS = re.compile(r"trocar senha depois", re.IGNORECASE)
ERRO_LOGIN = (
    "app-alert-message[type=error], mat-error, .mat-mdc-snack-bar-container, mat-dialog-container, [role=alert]"
)
# O primeiro "Nova proposta" da página é um link escondido no menu lateral.
BOTAO_NOVA = "text=Nova proposta >> visible=true"

CPF = "[formcontrolname=numeroDocumento]"
CELULAR = "[formcontrolname=celular]"
BOTAO_AVANCAR = "Avançar"

UF = "[formcontrolname=ufDeLicenciamento]"
PLACA = "[formcontrolname=plateNumber]"
VEICULO = "[formcontrolname=searchVehicle]"
VALOR = "[formcontrolname=valorDoVeiculo]"
ENTRADA = "[formcontrolname=valorDeEntrada]"
CAIXAS = "mat-checkbox"
# Autorização de consulta ao SCR e ciência da consulta de dados: sem elas o Avançar não libera.
CONSENTIMENTOS = re.compile(r"autoriza|ciente", re.IGNORECASE)
DIALOGO = "mat-dialog-container, [role=dialog]"
OPCAO_VERSAO = "mat-radio-button"
OPCAO_VERSAO_SIMPLES = "label:has(input[type='radio'])"
PEDIDO_VERSAO = re.compile(r"diferentes versões", re.IGNORECASE)
BOTAO_CONFIRMAR = "Confirmar"
ERROS_CAMPO = "mat-error"

CUSTOS = "Custos detalhados"
# O painel repete rótulos da tela ("Seguro Proteção Financeira"); a leitura usa só o que vem dele.
INICIO_CUSTOS = "Condições do financiamento"
RECALCULANDO = "Recalculando valores"
PARCELA_NA_TELA = re.compile(r"\d+x de R\$\s*[\d.]+,\d{2}")
LOJISTA = "Retorno do lojista"
RETORNO = "[formcontrolname=rePercentage]"
VENCIMENTO = "[formcontrolname=dataDeVencimento]"
FECHAR = "close"
