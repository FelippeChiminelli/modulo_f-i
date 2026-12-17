URL_LOGIN = "https://parceiro.bv.com.br/ng-gpar-base-login/"
URL_DASHBOARD = "**/ng-ppar-base-dashboard/**"
URL_SIMULACAO = "https://parceiro.bv.com.br/ng15-ppar-base-portal/simulacao"

CPF = 'input[formcontrolname="documentNumber"]'
PLACA = 'input[formcontrolname="licensePlate"]'
VALOR = 'input[formcontrolname="priceVehicle"]'
# Na tela de condições; o BV recalcula sozinho quando o campo perde o foco.
ENTRADA = 'input[formcontrolname="entry"]'
KM = 'mat-select[formcontrolname="vehicleMileageRange"]'
UF = 'mat-select[formcontrolname="licensingState"]'
VERSAO = "lib-dropdown-versions mat-select"
OPCAO = "mat-option"
BOTAO_ACEITAR_COOKIES = "#onetrust-accept-btn-handler"
# Onde o portal (Angular Material) mostra erros ao usuário.
AVISOS = (
    "mat-snack-bar-container",
    ".mat-mdc-snack-bar-container",
    "mat-dialog-container",
    ".mat-mdc-dialog-container",
    "[role='alert']",
    "mat-error",
)

API_PRE_SIMULACAO = "/simulacao-cdcg-bff/v1/pre-simulacao"
API_BUSCA_VEICULO = "/simulacao-cdcg-bff/v1/busca-veiculo"
API_SIMULACAO = "/simulacao-cdcg-bff/v1/simulacao"

TITULO_HISTORICO = "Histórico de simulação"
TITULO_APROVADO = "Aprovado"
BOTAO_SEGUIR = "Seguir com a simulação"
