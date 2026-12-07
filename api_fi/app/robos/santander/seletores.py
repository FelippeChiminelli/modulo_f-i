"""Telas do Portal Auto do Santander (Pioneer)."""

URL_LOGIN = "https://brpioneer.accenture.com/originacao-auto/login"
URL_LOJA = "**/select-store"
URL_INICIO = "**/showcase"
URL_FINANCIAMENTO = "**/proposal/step-personal"
URL_OFERTAS = "**/proposal/step-offers"

CPF = "[formcontrolname='documentNumber']"
SENHA = "[formcontrolname='password']"
NASCIMENTO = "[formcontrolname='dateOfBirth']"
PLACA = "[formcontrolname='searchPlate']"
VALOR_VEICULO = "[formcontrolname='vehicleAmount']"
ESTADO_VEICULO = "[formcontrolname='vehicleZeroKm']"
# O select de modelo só aparece quando a placa traz mais de um carro e não tem formcontrolname.
MODELO = "mat-select:not([formcontrolname])"
VARIOS_MODELOS = "Encontramos mais de um modelo"
ENTRADA = "[formcontrolname='entryValue']"

BOTAO_ENTRAR = "Entrar"
BOTAO_CONTINUAR = "Continuar"
BOTAO_CONCORDAR = "Concordar e continuar"
BUSCA_PLACA = "Busca por placa"

LOJA = "app-pion-autocomplete input"
OPCAO_LOJA = "mat-option, [role='option']"

TIPO_FINANCIAMENTO = "Financiamento"
