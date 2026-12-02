"""Telas do Credline Itaú. O login é o Keycloak do Itaú, dentro de um iframe."""

URL_ENTRADA = "https://www.credlineitau.com.br/register"
URL_INICIO = "https://www.credlineitau.com.br/"
URL_SIMULADOR = "**/new-simulator**"

FRAME_LOGIN = "iframe"
USUARIO = "#username"
SENHA = "#password"
BOTAO_ENTRAR = "#kc-login"

BOTAO_SIMULADOR = "Novo Simulador PF"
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
VALOR_FINANCIADO = "[data-cy='vehicle-value-description']"
PARCELA = "p.ids-label"
BOTAO_MAIS_PRAZOS = "Mostrar mais"
TITULO_PRAZOS = "Prazos e parcelas"
