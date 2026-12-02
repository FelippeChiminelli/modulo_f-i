"""Roda o robô do Santander pelo terminal, para testes locais.

    SANTANDER_USUARIO=... SANTANDER_SENHA=... uv run python -m app.robos.santander \\
        --cpf 00000000000 --nascimento 1997-02-11 --placa ABC1D23 --valor 70.000,00 \\
        --empresa "FR MULTIMARCAS"
"""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from app.robos.modelos import ErroRobo, PedidoSimulacao
from app.robos.santander.robo import simular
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
        empresa=argumentos.empresa,
    )
    usuario = os.environ.get("SANTANDER_USUARIO") or input("Usuário Santander: ")
    senha = os.environ.get("SANTANDER_SENHA") or getpass.getpass("Senha Santander: ")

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
    parser = argparse.ArgumentParser(description="Simulação no Portal Auto Santander")
    parser.add_argument("--cpf", required=True)
    parser.add_argument("--nascimento", required=True, help="AAAA-MM-DD")
    parser.add_argument("--placa", required=True)
    parser.add_argument("--valor", required=True, help="Ex.: 70.000,00")
    parser.add_argument("--entrada", help="Ex.: 10.000,00. Sem este argumento, fica a entrada da tela.")
    parser.add_argument("--empresa", required=True, help="Nome da empresa no CRM, usado para escolher a loja")
    parser.add_argument("--proxy", help="SOCKS5 do agente da loja, ex.: 127.0.0.1:20000")
    parser.add_argument("--visivel", action="store_true")
    parser.add_argument("--canal", help="'chrome' para usar o Google Chrome instalado")
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(main())
