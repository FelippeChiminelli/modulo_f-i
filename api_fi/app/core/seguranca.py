import base64
import binascii
import hashlib
import hmac
import re

TAMANHO_MINIMO_SEGREDO = 32

_CHAVE_ED25519 = re.compile(r"^ssh-ed25519 ([A-Za-z0-9+/]+={0,2})(?: .*)?$")


class ChaveInvalida(ValueError):
    pass


def normalizar_chave_publica(chave: str) -> str:
    """Aceita só ssh-ed25519 e descarta o comentário.

    A chave vai literalmente para a linha do authorized_keys do gateway, então qualquer
    coisa além de tipo e blob abriria espaço para injetar opções.
    """
    correspondencia = _CHAVE_ED25519.match(chave.strip())
    if not correspondencia:
        raise ChaveInvalida("Chave pública deve ser ssh-ed25519")

    blob_b64 = correspondencia.group(1)
    try:
        blob = base64.b64decode(blob_b64, validate=True)
    except binascii.Error as erro:
        raise ChaveInvalida("Chave pública com base64 inválido") from erro

    if not blob.startswith(b"\x00\x00\x00\x0bssh-ed25519"):
        raise ChaveInvalida("Conteúdo da chave não corresponde a ssh-ed25519")

    return f"ssh-ed25519 {blob_b64}"


def fingerprint_chave_publica(chave_normalizada: str) -> str:
    """Mesmo formato que o sshd entrega no %f do AuthorizedKeysCommand."""
    blob = base64.b64decode(chave_normalizada.split(" ")[1])
    digest = hashlib.sha256(blob).digest()
    return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")


def hash_segredo(segredo: str) -> str:
    return hashlib.sha256(segredo.encode()).hexdigest()


def segredo_confere(segredo: str, hash_armazenado: str) -> bool:
    return hmac.compare_digest(hash_segredo(segredo), hash_armazenado)

