"""Telas do portal Daycoval. A simulação para nas parcelas.

Cadastrar Proposta grava a operação no banco. Esse botão não é clicado.
"""

URL_LOGIN = "https://portalfinanceiraveiculos.com.br/login"
URL_NOVA = "https://portalfinanceiraveiculos.com.br/simulacao/nova"
ROTA_BANNER = "**/CMS/ListarBanner**"
BANNER_VAZIO = {"SerializedObject": '{"Banners":[]}', "ErrorMessage": [], "IsResponseOk": True, "StatusCode": 200}

EMAIL = "#email"
SENHA = "#password"
BOTAO_ENTRAR = "Entrar"
LINK_NOVA = "Nova Simulação"

PROMOTORA = "CodPromotora"
LOJA = "CodLoja"
VENDEDOR = "CodVendedor"
OPERADOR = "CodOperador"

TIPO_PESSOA = "Pessoa Física"
OPERACAO = "Financiamento"
CATEGORIA = "Leves"

ANO = "AnoModelo"
MARCA = "CodFabricante"
MODELO = "CodModelo"
VERSAO = "CodVersao"
COMBUSTIVEL = "CodCombustivel"

NASCIMENTO = "DataNascimento"
UF = "CodUf"
PRODUTO = "CodTabelaProduto"
TABELA = "CodTabelaFinanciamento"
VALOR = "VeiculoValor"
ENTRADA = "VeiculoEntrada"
VENCIMENTO = "VencimentoData"
FINANCIADO = "VlrFinanciado"
PARCELA = "p.parcela"
API_PARCELAS = "/Api/Funcao/CalcularParcelasCompleta"
BOTAO_RECALCULAR = "Recalcular parcela"

# A categoria Leves usa o produto de leves. Utilitário fica de fora.
PRODUTO_LEVES = "LEVES"
