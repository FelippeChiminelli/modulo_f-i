"""Roda o robô do Itaú pelo terminal, para testes locais.

    ITAU_USUARIO=... ITAU_SENHA=... uv run python -m app.robos.itau \\
        --cpf 00000000000 --placa ABC1D23 --valor 70.000,00 [--entrada 10.000,00] [--visivel]
"""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from app.robos.itau.robo import simular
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
        versao=argumentos.versao,
    )
    usuario = os.environ.get("ITAU_USUARIO") or input("Usuário Itaú: ")
    senha = os.environ.get("ITAU_SENHA") or getpass.getpass("Senha Itaú: ")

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
    except VersaoAmbigua as erro:
        print(json.dumps({"erro": "versao_ambigua", "opcoes": erro.opcoes}, ensure_ascii=False, indent=2))
        return 2
    except ErroRobo as erro:
        print(json.dumps({"erro": type(erro).__name__, "mensagem": str(erro)}, ensure_ascii=False, indent=2))
        return 1

    print(resultado.model_dump_json(indent=2))
    return 0


def _ler_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulação no Credline Itaú")
    parser.add_argument("--cpf", required=True)
    parser.add_argument("--placa", required=True)
    parser.add_argument("--valor", required=True, help="Ex.: 70.000,00")
    parser.add_argument("--entrada", help="Ex.: 10.000,00. Sem este argumento, a entrada fica zerada.")
    parser.add_argument("--versao", help="Trecho da versão, quando a placa traz mais de uma")
    parser.add_argument("--proxy", help="SOCKS5 do agente da loja, ex.: 127.0.0.1:20000")
    parser.add_argument("--visivel", action="store_true", help="Abre o navegador na tela")
    parser.add_argument("--canal", help="'chrome' para usar o Google Chrome instalado")
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(main())
