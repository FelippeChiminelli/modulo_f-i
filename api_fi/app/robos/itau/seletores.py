"""Telas do Credline Itaú. O login é o Keycloak do Itaú, dentro de um iframe."""

URL_ENTRADA = "https://www.credlineitau.com.br/register"
URL_INICIO = "https://www.credlineitau.com.br/"
URL_SIMULADOR = "**/new-simulator**"

FRAME_LOGIN = "iframe"
USUARIO = "#username"
SENHA = "#password"
BOTAO_ENTRAR = "#kc-login"
CODIGO_USO_UNICO = "#otp"
ERRO_LOGIN = "#input-error, .kc-feedback-text"

BOTAO_SIMULADOR = "Novo Simulador PF"
# O X (sem texto) dos avisos da home: comissão, bloqueio de cadastro.
FECHAR_DIALOGO = "mat-dialog-container .dialog-header-close"
CPF = "[data-cy='client-document']"
BOTAO_CONTINUAR = "Continuar"

ABA_PLACA = "Placa"
USADO = "[data-cy='used-car']"
PLACA = "[data-cy='vehicle-identification']"
BOTAO_BUSCAR = "Buscar veículo"
VERSAO = "[formcontrolname='vehicle']"
# Mensagens que o portal mostra quando a busca da placa falha (placa não encontrada, serviço fora).
AVISOS_VEICULO = (
    "[role='alert']",
    "mat-error",
    "mat-snack-bar-container",
    "[class*='ids-alert']",
    "[class*='ids-toast']",
    "[class*='ids-feedback']",
    "[class*='error-message']",
)
VALOR = "[data-cy='vehicle-value']"
ENTRADA = "[data-cy='entry-value']"
BOTAO_SIMULAR = "[data-cy='create-simulation-button']"
# Modais abertos só para leitura: o de retorno tem o botão "Alterar retorno", que nunca é acionado.
MODAL = "[role=dialog], ids-modal, .cdk-overlay-container"
MODAL_CET = "[data-cy='open-cet-modal']"
TITULO_CET = "Custo Efetivo Total"
MODAL_RETORNO = "[data-cy='open-return-modal']"
TITULO_RETORNO = "Alterar o retorno"
PARCELA = "p.ids-label"
BOTAO_MAIS_PRAZOS = "Mostrar mais"
TITULO_PRAZOS = "Prazos e parcelas"
