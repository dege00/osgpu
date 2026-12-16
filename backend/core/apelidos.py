"""Apelidos (slug) das lojas: formato, apelidos reservados e unicidade.

A mesma lista de reservados existe no frontend em `frontend/src/utils/apelidos.js`.
Mantenha as duas listas iguais.
"""
import re

# Endereços que o sistema já usa (rotas fixas do SPA, arquivos e o prefixo da API).
# Nenhuma loja pode receber um apelido igual a um destes.
APELIDOS_RESERVADOS = (
    "login", "os", "clientes", "estoque", "servicos", "financeiro", "usuarios",
    "configuracoes", "r", "api", "admin", "media", "static", "assets", "sw.js",
    "manifest.webmanifest", "favicon.ico", "robots.txt", "senha", "vitrine",
    "minha-loja",
)

_RESERVADOS = frozenset(APELIDOS_RESERVADOS)
# 1 a 40 caracteres: minúsculas, números e hífen, sem hífen no começo nem no fim.
_RE_APELIDO = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?")


def formato_valido(valor):
    return bool(_RE_APELIDO.fullmatch(valor))


def erro_apelido(valor, ignorar_pk=None):
    """Devolve a mensagem de erro do apelido ou None se estiver tudo certo.

    Vazio é permitido (vira None no banco). `ignorar_pk` evita acusar a própria
    loja como duplicada ao editar uma loja existente.
    """
    v = (valor or "").strip()
    if v == "":
        return None
    if len(v) > 40:
        return "O apelido pode ter no máximo 40 caracteres."
    if not formato_valido(v):
        return "Use só minúsculas, números e hífen, sem acento e sem hífen no começo ou no fim."
    if v in _RESERVADOS:
        return "Este apelido é reservado pelo sistema."
    from .models import Loja
    iguais = Loja.objects.filter(slug=v)
    if ignorar_pk is not None:
        iguais = iguais.exclude(pk=ignorar_pk)
    if iguais.exists():
        return "Já existe uma loja com este apelido."
    return None
