import uuid

import pytest
from fastapi.testclient import TestClient

from app.agente import repositorio
from app.core.seguranca import fingerprint_chave_publica, hash_segredo, normalizar_chave_publica
from app.main import app

SEGREDO = "s" * 40
TOKEN = "t" * 64


class BancoEmMemoria:
    """Imita fi_ativar_dispositivo: token de uso único, um dispositivo ativo por vendedor."""

    def __init__(self):
        self.ativacoes: dict[str, dict] = {}
        self.dispositivos: dict[str, dict] = {}
        self.sinais: list[tuple[str, str]] = []
        self.proxima_porta = 20001

    def gerar_ativacao(self, token=TOKEN, profile_id="vendedor-1"):
        self.ativacoes[hash_segredo(token)] = {"profile_id": profile_id, "usada": False}

    def ativar_dispositivo(self, dados):
        ativacao = self.ativacoes.get(dados["p_token_hash"])
        if not ativacao or ativacao["usada"]:
            return None
        for dispositivo in self.dispositivos.values():
            if dispositivo["profile_id"] == ativacao["profile_id"]:
                dispositivo["status"] = "revogado"
        dispositivo = {
            "id": str(uuid.uuid4()),
            "profile_id": ativacao["profile_id"],
            "status": "ativo",
            "porta_tunel": self.proxima_porta,
            "ssh_public_key": dados["p_ssh_public_key"],
            "ssh_fingerprint": dados["p_ssh_fingerprint"],
            "segredo_hash": dados["p_segredo_hash"],
        }
        self.proxima_porta += 1
        self.dispositivos[dispositivo["id"]] = dispositivo
        ativacao["usada"] = True
        return {"novo_dispositivo_id": dispositivo["id"], "porta": dispositivo["porta_tunel"]}

    def buscar_dispositivo_ativo_por_fingerprint(self, fingerprint):
        return next(
            (d for d in self.dispositivos.values()
             if d["ssh_fingerprint"] == fingerprint and d["status"] == "ativo"),
            None,
        )


@pytest.fixture
def banco(monkeypatch):
    memoria = BancoEmMemoria()
    monkeypatch.setattr(repositorio, "ativar_dispositivo", memoria.ativar_dispositivo)
    monkeypatch.setattr(repositorio, "buscar_dispositivo", memoria.dispositivos.get)
    monkeypatch.setattr(
        repositorio, "buscar_dispositivo_ativo_por_fingerprint",
        memoria.buscar_dispositivo_ativo_por_fingerprint,
    )
    monkeypatch.setattr(repositorio, "registrar_sinal", lambda i, v: memoria.sinais.append((i, v)))
    return memoria


@pytest.fixture
def cliente():
    return TestClient(app)


def _ativar(cliente, chave, token=TOKEN):
    return cliente.post("/agente/ativacoes", json={
        "token": token, "nome_dispositivo": "PC Loja", "sistema": "windows",
        "ssh_public_key": chave, "segredo": SEGREDO,
    })


def test_ativacao_e_sinal_de_vida(cliente, banco, chave_ssh):
    publica, fingerprint = chave_ssh
    banco.gerar_ativacao()

    resposta = _ativar(cliente, publica)
    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["tunel"]["porta_remota"] == 20001
    assert corpo["tunel"]["host_fingerprint"] == "SHA256:hostteste"

    dispositivo = banco.dispositivos[corpo["dispositivo_id"]]
    assert dispositivo["segredo_hash"] == hash_segredo(SEGREDO)
    assert dispositivo["ssh_fingerprint"] == fingerprint
    assert SEGREDO not in str(dispositivo)

    sinal = cliente.post(
        f"/agente/dispositivos/{corpo['dispositivo_id']}/sinal",
        json={"versao_agente": "0.1.0"}, headers={"X-Agente-Segredo": SEGREDO},
    )
    assert sinal.status_code == 200
    assert banco.sinais == [(corpo["dispositivo_id"], "0.1.0")]


def test_token_desconhecido_ou_reusado(cliente, banco, chave_ssh):
    assert _ativar(cliente, chave_ssh[0]).status_code == 410

    banco.gerar_ativacao()
    assert _ativar(cliente, chave_ssh[0]).status_code == 201
    assert _ativar(cliente, chave_ssh[0]).status_code == 410


def test_nova_ativacao_revoga_computador_anterior(cliente, banco, chave_ssh):
    banco.gerar_ativacao()
    primeiro = _ativar(cliente, chave_ssh[0]).json()["dispositivo_id"]
    banco.gerar_ativacao(token="u" * 64)
    _ativar(cliente, chave_ssh[0], token="u" * 64)

    sinal = cliente.post(
        f"/agente/dispositivos/{primeiro}/sinal",
        json={"versao_agente": "0.1.0"}, headers={"X-Agente-Segredo": SEGREDO},
    )
    assert banco.dispositivos[primeiro]["status"] == "revogado"
    assert sinal.status_code == 401


def test_dispositivo_revogado_perde_chave_autorizada(cliente, banco, chave_ssh):
    publica, fingerprint = chave_ssh
    banco.gerar_ativacao()
    dispositivo_id = _ativar(cliente, publica).json()["dispositivo_id"]
    banco.dispositivos[dispositivo_id]["status"] = "revogado"

    chave = cliente.get(
        "/interno/chaves-autorizadas", params={"fingerprint": fingerprint},
        headers={"X-Interno-Token": "token-interno-teste"},
    )
    assert chave.status_code == 404


def test_chave_autorizada_restrita_a_porta_do_dispositivo(cliente, banco, chave_ssh):
    publica, fingerprint = chave_ssh
    banco.gerar_ativacao()
    _ativar(cliente, publica)

    resposta = cliente.get(
        "/interno/chaves-autorizadas", params={"fingerprint": fingerprint},
        headers={"X-Interno-Token": "token-interno-teste"},
    )
    assert resposta.status_code == 200
    assert resposta.text == (
        'restrict,port-forwarding,permitlisten="127.0.0.1:20001" '
        + normalizar_chave_publica(publica)
    )
    assert fingerprint_chave_publica(normalizar_chave_publica(publica)) == fingerprint


def test_chaves_autorizadas_exige_token_interno(cliente, banco):
    resposta = cliente.get(
        "/interno/chaves-autorizadas", params={"fingerprint": "SHA256:x"},
        headers={"X-Interno-Token": "errado"},
    )
    assert resposta.status_code == 401


def test_rejeita_chave_rsa(cliente, banco):
    banco.gerar_ativacao()
    assert _ativar(cliente, "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQ").status_code == 422
