"""Telas do Omni+ (omni-mais.omni.com.br), módulo Rodas, CDC pessoa física.

A simulação para em "resultado-simulacao". O "Continuar" dela segue para a proposta; não é
clicado. O CPF cria uma proposta em "Simulação" (rascunho), igual à que a loja cria à mão, e o
telefone dispara o WhatsApp do Open Finance para o cliente.
"""

URL_LOGIN = "https://omni-mais.omni.com.br/login"

USUARIO = "[formcontrolname=username]"
SENHA = "[formcontrolname=password]"
BOTAO_ENTRAR = "Continuar"
API_LOGIN = "/login-omnifacil/api/user/login"

# Os botões do Omni não expõem nome acessível: só o filtro por texto acha.
BOTAO = "button"
BOTAO_VISIVEL = "button:visible"
BOTAO_NOVA = "Nova Simulação"
BOTAO_CONTINUAR = "Continuar"
BOTAO_AUTOMOVEIS = "Automóveis"
BOTAO_NOVA_SIMULACAO = "Iniciar nova simulação"
CDC = "input[type=radio][value=CDC]"
PESSOA_FISICA = "input[type=radio][value='1']"

CPF = "input[placeholder='Número do CPF do cliente']:visible"
TELEFONE = "[formcontrolname=telephone]"
NASCIMENTO = "input[placeholder='Data de nascimento']"
PLACA = "[formcontrolname=plate]"
VALOR_VEICULO = "[formcontrolname=vehicleValue]"
ENTRADA = "[formcontrolname=downPayment]"
PRAZO_SELECIONADO = ".card--selected"

URL_TELEFONE = "/telefone"
URL_VEICULO = "/dados-veiculo"
URL_VALOR = "/valor-veiculo"
URL_RESULTADO = "/resultado-simulacao"

API_ANALISE = "/analysis/check"
API_PLACA = "/vehicle/plate-decoding"
API_SIMULACAO = "/simulation/details"

AVISO = "omni-dialog, .omni-dialog, [role=dialog], [role=alert], .omni-toast, .toast"
# Comunicado de novidades que abre depois do login e cobre os botões.
COMUNICADO = "app-announcement-dialog"
FECHAR_COMUNICADO = ".announcement-dialog-panel .omni-dialog_close button"
