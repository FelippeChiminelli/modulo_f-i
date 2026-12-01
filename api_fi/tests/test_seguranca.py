import pytest

from app.core.seguranca import (
    ChaveInvalida,
    fingerprint_chave_publica,
    hash_segredo,
    normalizar_chave_publica,
    segredo_confere,
)


def test_fingerprint_igual_ao_ssh_keygen(chave_ssh):
    publica, fingerprint_esperado = chave_ssh
    assert fingerprint_chave_publica(normalizar_chave_publica(publica)) == fingerprint_esperado


def test_normalizar_remove_comentario(chave_ssh):
    publica, _ = chave_ssh
    normalizada = normalizar_chave_publica(publica)
    assert "agente@teste" not in normalizada
    assert normalizada.count(" ") == 1


@pytest.mark.parametrize(
    "chave",
    [
        "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQ",
        'command="rm -rf /" ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIA',
        "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIA\nssh-ed25519 AAAA",
        "ssh-ed25519 AAAAB3NzaC1yc2EAAAADAQABAAABAQ==",
        "ssh-ed25519 %%%",
    ],
)
def test_rejeita_chaves_invalidas_ou_com_injecao(chave):
    with pytest.raises(ChaveInvalida):
        normalizar_chave_publica(chave)


def test_segredo_confere():
    assert segredo_confere("abc", hash_segredo("abc"))
    assert not segredo_confere("abd", hash_segredo("abc"))

