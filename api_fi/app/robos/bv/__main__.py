"""Roda o robô do BV pelo terminal, para testes locais.

    BV_USUARIO=... BV_SENHA=... uv run python -m app.robos.bv \\
        --cpf 00000000000 --placa ABC1D23 --valor 75.900,00 [--versao "SV ... Completo"] [--visivel]
"""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from app.robos.bv.robo import simular
from app.robos.modelos import ErroRobo, PedidoSimulacao, VersaoAmbigua
from app.robos.valores import interpretar_valor_digitado

PASTA_CAPTURAS = Path(".capturas")


def main() -> int:
    argumentos = _ler_argumentos()
    pedido = PedidoSimulacao(
        cpf=argumentos.cpf,
        placa=argumentos.placa,
        valor_veiculo=interpretar_valor_digitado(argumentos.valor),
        uf_licenciamento=argumentos.uf,
        faixa_km=argumentos.km,
        versao=argumentos.versao,
    )
    usuario = os.environ.get("BV_USUARIO") or input("Usuário BV: ")
    senha = os.environ.get("BV_SENHA") or getpass.getpass("Senha BV: ")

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
    parser = argparse.ArgumentParser(description="Simulação no portal parceiro BV")
    parser.add_argument("--cpf", required=True)
    parser.add_argument("--placa", required=True)
    parser.add_argument("--valor", required=True, help="Ex.: 75.900,00")
    parser.add_argument("--versao", help="Trecho da versão, quando a placa traz mais de uma")
    parser.add_argument("--uf", help="Estado de licenciamento, ex.: SC")
    parser.add_argument("--km", help="Faixa de km exatamente como no portal, ex.: 'Até 120 mil'")
    parser.add_argument("--proxy", help="SOCKS5 do agente da loja, ex.: 127.0.0.1:20000")
    parser.add_argument("--visivel", action="store_true", help="Abre o navegador na tela")
    parser.add_argument("--canal", help="'chrome' para usar o Google Chrome instalado")
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(main())
