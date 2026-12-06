"""Roda o robô do Daycoval pelo terminal, para testes locais.

    DAYCOVAL_USUARIO=... DAYCOVAL_SENHA=... uv run python -m app.robos.daycoval \\
        --cpf 00000000000 --placa ABC1D23 --valor 80.900,00 --entrada 40.000,00 \\
        --nascimento 1997-02-11 --uf SC --ano 2018 --marca Nissan --modelo KICKS \\
        --versao "SV 1.6 16V FlexStar 5p Aut."
"""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from app.robos.daycoval.robo import simular
from app.robos.modelos import ErroRobo, PedidoSimulacao
from app.robos.valores import interpretar_valor_digitado

PASTA_CAPTURAS = Path(".capturas")
_CODIGOS = ("codigo_promotora", "codigo_loja", "codigo_vendedor", "codigo_operador")


def main() -> int:
    argumentos = _ler_argumentos()
    pedido = PedidoSimulacao(
        cpf=argumentos.cpf,
        placa=argumentos.placa,
        valor_veiculo=interpretar_valor_digitado(argumentos.valor),
        entrada=interpretar_valor_digitado(argumentos.entrada) if argumentos.entrada else None,
        data_nascimento=argumentos.nascimento,
        uf_licenciamento=argumentos.uf,
        ano_modelo=argumentos.ano,
        marca=argumentos.marca,
        modelo=argumentos.modelo,
        versao=argumentos.versao,
        combustivel=argumentos.combustivel,
    )
    usuario = os.environ.get("DAYCOVAL_USUARIO") or input("Usuário Daycoval: ")
    senha = os.environ.get("DAYCOVAL_SENHA") or getpass.getpass("Senha Daycoval: ")
    codigos = {chave: os.environ.get(f"DAYCOVAL_{chave.upper()}", "") for chave in _CODIGOS}

    try:
        resultado = simular(
            pedido,
            usuario,
            senha,
            argumentos.proxy,
            argumentos.visivel,
            PASTA_CAPTURAS,
            argumentos.canal,
            codigos,
        )
    except ErroRobo as erro:
        print(json.dumps({"erro": type(erro).__name__, "mensagem": str(erro)}, ensure_ascii=False, indent=2))
        return 1

    print(resultado.model_dump_json(indent=2))
    return 0


def _ler_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulação no portal Daycoval")
    parser.add_argument("--cpf", required=True)
    parser.add_argument("--placa", required=True)
    parser.add_argument("--valor", required=True, help="Ex.: 80.900,00")
    parser.add_argument("--entrada", help="Ex.: 40.000,00")
    parser.add_argument("--nascimento", required=True, help="AAAA-MM-DD")
    parser.add_argument("--uf", default="SC")
    parser.add_argument("--ano", required=True, type=int)
    parser.add_argument("--marca", required=True)
    parser.add_argument("--modelo", required=True)
    parser.add_argument("--versao")
    parser.add_argument("--combustivel")
    parser.add_argument("--proxy", help="SOCKS5 do agente da loja, ex.: 127.0.0.1:20000")
    parser.add_argument("--visivel", action="store_true")
    parser.add_argument("--canal", help="'chrome' para usar o Google Chrome instalado")
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(main())
