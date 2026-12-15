from collections.abc import Callable
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.robos.valores import anual_composta

# Recebe o aviso para o vendedor (ex.: código recusado) e devolve o código digitado, ou None se não veio.
PedirCodigo = Callable[[str | None], str | None]


class PedidoSimulacao(BaseModel):
    cpf: str
    placa: str
    valor_veiculo: Decimal
    data_nascimento: str | None = None
    entrada: Decimal | None = None
    uf_licenciamento: str | None = None
    telefone: str | None = None
    faixa_km: str | None = None
    versao: str | None = None
    empresa: str | None = None
    # O Daycoval não consulta a placa. Quando o carro está no estoque, o processador preenche.
    ano_modelo: int | None = None
    marca: str | None = None
    modelo: str | None = None
    combustivel: str | None = None
    # Pedidos só pelo Carbank.
    nome: str | None = None
    email: str | None = None
    quilometragem: int | None = None


class OpcaoParcela(BaseModel):
    prazo: int
    valor: Decimal
    situacao: Literal["aprovado", "avaliar", "desconhecida"]


class Seguro(BaseModel):
    nome: str
    parcela_mensal: Decimal
    total: Decimal


class Tarifa(BaseModel):
    nome: str
    valor: Decimal


class ResultadoSimulacao(BaseModel):
    status: Literal["aprovado", "reprovado"]
    mensagem: str | None = None
    veiculo: str | None = None
    valor_veiculo: Decimal | None = None
    entrada: Decimal | None = None
    entrada_minima: Decimal | None = None
    entrada_maxima: Decimal | None = None
    valor_liberado: Decimal | None = None
    valor_financiado: Decimal | None = None
    prazo_selecionado: int | None = None
    parcelas: list[OpcaoParcela] = Field(default_factory=list)
    taxa_mensal: Decimal | None = None
    taxa_anual: Decimal | None = None
    cet_mensal: Decimal | None = None
    cet_anual: Decimal | None = None
    seguros: list[Seguro] = Field(default_factory=list)
    tarifas: list[Tarifa] = Field(default_factory=list)
    primeiro_vencimento: str | None = None
    tabela_comercial: str | None = None
    retorno: str | None = None

    @model_validator(mode="after")
    def _completar_anuais(self) -> "ResultadoSimulacao":
        """Banco que só mostra a taxa mensal: a anual sai da composta. A informada pelo banco vale mais."""
        if self.taxa_anual is None and self.taxa_mensal is not None:
            self.taxa_anual = anual_composta(self.taxa_mensal)
        if self.cet_anual is None and self.cet_mensal is not None:
            self.cet_anual = anual_composta(self.cet_mensal)
        return self


class ErroRobo(Exception):
    """Falha que impede o robô de concluir a simulação por causa dos dados da simulação.

    A mensagem diz ao vendedor o que corrigir. mensagem_banco guarda o aviso que o portal
    mostrou na tela, quando houver; o CRM mostra os dois.
    """

    mensagem_banco: str | None = None


class CredencialInvalida(ErroRobo):
    pass


class CadastroLoja(ErroRobo):
    """O cadastro da loja no banco ou na credencial do CRM impede a simulação (códigos, loja, produtos)."""


class PortalIndisponivel(ErroRobo):
    pass


class ForaDoHorario(ErroRobo):
    """O banco só aceita login em horário comercial; a simulação deve ser reagendada."""


class ComputadorDesconectado(ErroRobo):
    """O banco recusou o IP do servidor; a simulação precisa sair pelo computador da loja."""


def exigir_internet_da_loja(proxy_socks: str | None, banco: str) -> None:
    """Pan (Akamai) e BBC (Cloudflare) recusam o IP do servidor antes do login.
    Sem o túnel da loja, nem abrimos o site: a tentativa só repete a trava."""
    if proxy_socks:
        return
    raise ComputadorDesconectado(
        f"O {banco} bloqueia o acesso pela internet do servidor. "
        "Deixe o computador da loja conectado ao Aucta Agente e simule de novo."
    )


class VersaoAmbigua(ErroRobo):
    """A placa trouxe mais de uma versão; o vendedor precisa escolher."""

    def __init__(self, opcoes: list[str]):
        super().__init__(f"{len(opcoes)} versões encontradas para a placa")
        self.opcoes = opcoes
