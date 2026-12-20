"""Telas do portal Turbo da Safra Financeira (financeira.safra.com.br).

O "SIMULAR" salva uma simulação no Safra e roda a pré-análise (Farol Turbo), como a loja faz
à mão. O "AVANÇAR" da tela de resultado segue para a proposta; não é clicado.
"""

import re

URL_HOME = "https://financeira.safra.com.br/portal-veiculos/home"
URL_LOGADO = re.compile(r"/portal-veiculos/(home|pessoa-fisica)")
URL_SIMULADOR = re.compile(r"/veiculos-pf/simulacao")

USUARIO = "input#usuario"
SENHA = "input[name=senha]"
BOTAO_ENTRAR = "button.entrar"

CARTAO_PESSOA_FISICA = 'article:has-text("Pessoa Física")'
BOTAO_FINANCIAMENTOS = 'button:has-text("Financiamentos")'

CPF = "#cpfProponente"
CELULAR = "input[placeholder=Celular]"
USADO = "button[name=Usado]"
PLACA = "#placa"
VALOR_VEICULO = "#valorVeiculo"
VALOR_ENTRADA = "#valorEntrada"
# Na tela do Farol o campo da entrada muda de id; o RECALCULAR só aparece depois de alterá-la.
VALOR_ENTRADA_RESULTADO = "#valor-entrada"
# O texto aparece em maiúsculas só pelo CSS.
BOTAO_SIMULAR = re.compile(r"^\s*simular\s*$", re.IGNORECASE)
BOTAO_RECALCULAR = re.compile(r"^\s*recalcular\s*$", re.IGNORECASE)
MARCA_RESULTADO = "SFR"

API_SERASA = "/Consultas/ConsultaSerasaCadastralPF"
API_VEICULO = "/Veiculo/ObterDadosVeiculo"
API_SALVAR = "/simulacao/SalvarSimulacaoFinanciamento"
API_FAROL = "/simulacao/ProcessamentoFarolTurbo"

SEM_TABELA = re.compile(r"n[aã]o contempla", re.IGNORECASE)

AVISOS = ("[role=alert]", "[role=dialog]", ".toast", "[class*=modal]", "[class*=alert]", "[class*=erro]")
