"""Roda o robô do Carbank pelo terminal, para testes locais.

Com a pré-análise, cada execução cria uma simulação no Carbank: use só os seus dados.

    CARBANK_USUARIO=... CARBANK_SENHA=... uv run python -m app.robos.carbank --canal chrome \\
        --cpf 00000000000 --placa ABC1D23 --valor 69.900,00 --nascimento 1990-01-31 \\
        --celular 47999999999 --nome "Fulano de Tal" --email fulano@exemplo.com --km 30000
"""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from app.robos.carbank.robo import simular
from app.robos.modelos import ErroRobo, PedidoSimulacao, VersaoAmbigua
from app.robos.valores import interpretar_valor_digitado

PASTA_CAPTURAS = Path(".capturas")


def main() -> int:
    argumentos = _ler_argumentos()
    pedido = PedidoSimulacao(
        cpf=argumentos.cpf,
        placa=argumentos.placa,
        valor_veiculo=interpretar_valor_digitado(argumentos.valor),
        entrada=interpretar_valor_digitado(argumentos.entrada) if argumentos.entrada else None,
        data_nascimento=argumentos.nascimento,
        telefone=argumentos.celular,
        nome=argumentos.nome,
        email=argumentos.email,
        quilometragem=argumentos.km,
        versao=argumentos.versao,
    )
    usuario = os.environ.get("CARBANK_USUARIO") or input("Usuário Carbank: ")
    senha = os.environ.get("CARBANK_SENHA") or getpass.getpass("Senha Carbank: ")

    try:
        resultado = simular(pedido, usuario, senha, argumentos.proxy, argumentos.visivel, PASTA_CAPTURAS, argumentos.canal)
    except ErroRobo as erro:
        saida = {"erro": type(erro).__name__, "mensagem": str(erro), "mensagem_banco": erro.mensagem_banco}
        if isinstance(erro, VersaoAmbigua):
            saida["opcoes"] = erro.opcoes
        print(json.dumps(saida, ensure_ascii=False, indent=2))
        return 1

    print(resultado.model_dump_json(indent=2))
    return 0


def _ler_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulação no Carbank (Banco VW)")
    parser.add_argument("--cpf", required=True)
    parser.add_argument("--placa", required=True)
    parser.add_argument("--valor", required=True, help="Ex.: 69.900,00")
    parser.add_argument("--entrada", help="Ex.: 20.000,00")
    parser.add_argument("--nascimento", required=True, help="AAAA-MM-DD ou DD/MM/AAAA")
    parser.add_argument("--celular", required=True, help="Com DDD, só números")
    parser.add_argument("--nome", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--km", type=int, required=True)
    parser.add_argument("--versao", help="Texto da versão, quando a placa traz mais de uma")
    parser.add_argument("--proxy", help="SOCKS5 do agente da loja, ex.: 127.0.0.1:20000")
    parser.add_argument("--visivel", action="store_true")
    parser.add_argument("--canal", default="chrome")
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(main())
