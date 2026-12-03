"""Hash da senha do painel de tema.

Formato novo, usado por `gerar_senha_tema`: `pbkdf2_sha256:<iteracoes>:<salt>:<hash>`. Ele não tem o caractere `$`,
que o Docker Compose e o shell podem tratar como variável ao ler o arquivo `.env` (e cortar o hash no meio).

Hashes antigos do Django (`pbkdf2_sha256$...`) continuam sendo aceitos, para não invalidar quem já configurou o painel.
"""
import hashlib
import hmac
import secrets

from django.contrib.auth.hashers import check_password

ITERACOES = 600_000
PREFIXO = "pbkdf2_sha256:"


def gerar_hash(senha, iteracoes=ITERACOES):
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(salt), iteracoes).hex()
    return f"{PREFIXO}{iteracoes}:{salt}:{h}"


def verificar(senha, armazenado):
    """Compara em tempo constante; hash ausente ou malformado nunca valida."""
    if not armazenado or not isinstance(armazenado, str):
        return False
    if armazenado.startswith(PREFIXO):
        try:
            _, iteracoes, salt, esperado = armazenado.split(":")
            calculado = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(salt), int(iteracoes)).hex()
        except ValueError:
            return False
        return hmac.compare_digest(calculado, esperado)
    if "$" in armazenado:  # formato do Django (versões anteriores do painel)
        return check_password(senha, armazenado)
    return False
