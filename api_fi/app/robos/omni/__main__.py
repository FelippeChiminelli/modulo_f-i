"""Roda o robô do Omni+ pelo terminal, para testes locais.

O telefone recebe o WhatsApp do Open Finance: use só os seus dados.

    OMNI_USUARIO=... OMNI_SENHA=... uv run python -m app.robos.omni --canal chrome \\
        --cpf 00000000000 --placa ABC1D23 --valor 69.900,00 --entrada 20.000,00 --celular 47999999999
"""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from app.robos.modelos import ErroRobo, PedidoSimulacao
from app.robos.omni.robo import simular
from app.robos.valores import interpretar_valor_digitado

PASTA_CAPTURAS = Path(".capturas")


def main() -> int:
    argumentos = _ler_argumentos()
    pedido = PedidoSimulacao(
        cpf=argumentos.cpf,
        placa=argumentos.placa,
        valor_veiculo=interpretar_valor_digitado(argumentos.valor),
        entrada=interpretar_valor_digitado(argumentos.entrada) if argumentos.entrada else None,
        telefone=argumentos.celular,
    )
    usuario = os.environ.get("OMNI_USUARIO") or input("Usuário Omni: ")
    senha = os.environ.get("OMNI_SENHA") or getpass.getpass("Senha Omni: ")

    try:
        resultado = simular(pedido, usuario, senha, argumentos.proxy, argumentos.visivel, PASTA_CAPTURAS, argumentos.canal)
    except ErroRobo as erro:
        saida = {"erro": type(erro).__name__, "mensagem": str(erro), "mensagem_banco": erro.mensagem_banco}
        print(json.dumps(saida, ensure_ascii=False, indent=2))
        return 1

    print(resultado.model_dump_json(indent=2))
    return 0


def _ler_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulação no Omni+")
    parser.add_argument("--cpf", required=True)
    parser.add_argument("--placa", required=True)
    parser.add_argument("--valor", required=True, help="Ex.: 69.900,00")
    parser.add_argument("--entrada", help="Ex.: 20.000,00")
    parser.add_argument("--celular", required=True, help="Com DDD, só números")
    parser.add_argument("--proxy", help="SOCKS5 do agente da loja, ex.: 127.0.0.1:20000")
    parser.add_argument("--visivel", action="store_true")
    parser.add_argument("--canal", default="chrome")
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(main())
