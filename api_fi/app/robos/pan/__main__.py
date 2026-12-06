"""Roda o robô do Pan pelo terminal, para testes locais.

    PAN_USUARIO=... PAN_SENHA=... uv run python -m app.robos.pan \\
        --cpf 00000000000 --nascimento 1997-02-11 --telefone 47999999999 \\
        --placa ABC1D23 --valor 80.900,00 --entrada 40.000,00 --uf SC
"""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from app.robos.modelos import ErroRobo, PedidoSimulacao
from app.robos.pan.robo import simular
from app.robos.valores import interpretar_valor_digitado

PASTA_CAPTURAS = Path(".capturas")


def main() -> int:
    argumentos = _ler_argumentos()
    pedido = PedidoSimulacao(
        cpf=argumentos.cpf,
        placa=argumentos.placa,
        valor_veiculo=interpretar_valor_digitado(argumentos.valor),
        data_nascimento=argumentos.nascimento,
        entrada=interpretar_valor_digitado(argumentos.entrada) if argumentos.entrada else None,
        uf_licenciamento=argumentos.uf,
        telefone=argumentos.telefone,
    )
    usuario = os.environ.get("PAN_USUARIO") or input("Usuário Pan: ")
    senha = os.environ.get("PAN_SENHA") or getpass.getpass("Senha Pan: ")

    try:
        resultado = simular(
            pedido,
            usuario,
            senha,
            argumentos.proxy,
            argumentos.visivel,
            PASTA_CAPTURAS,
            argumentos.canal,
        )
    except ErroRobo as erro:
        print(json.dumps({"erro": type(erro).__name__, "mensagem": str(erro)}, ensure_ascii=False, indent=2))
        return 1

    print(resultado.model_dump_json(indent=2))
    return 0


def _ler_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulação no go!PAN Veículos")
    parser.add_argument("--cpf", required=True)
    parser.add_argument("--nascimento", required=True, help="AAAA-MM-DD")
    parser.add_argument("--telefone", required=True, help="Celular com DDD")
    parser.add_argument("--placa", required=True)
    parser.add_argument("--valor", required=True, help="Ex.: 80.900,00")
    parser.add_argument("--entrada", help="Ex.: 40.000,00")
    parser.add_argument("--uf", default="SC")
    parser.add_argument("--proxy", help="SOCKS5 do agente da loja, ex.: 127.0.0.1:20000")
    parser.add_argument("--visivel", action="store_true")
    parser.add_argument("--canal", help="'chrome' para usar o Google Chrome instalado")
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(main())
