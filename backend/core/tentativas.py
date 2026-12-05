"""Bloqueio por senha errada, contado por usuário (o limite por IP do DRF continua valendo à parte).

4 erros: espera 10 minutos. Mais 4: espera 30 minutos. Mais 4: a conta é desativada e só um
administrador libera (botão "Ativar" em Usuários ou "manage.py desbloquear_usuario").
Um login certo zera a contagem.
"""
import math
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Usuario
from .sessoes import invalidar_tokens

POR_RODADA = 4
ESPERAS = {4: timedelta(minutes=10), 8: timedelta(minutes=30)}   # nº de erros -> tempo de espera
LIMITE = 12                                                       # nº de erros que desativa a conta

MSG_BLOQUEADO = "Usuário bloqueado por excesso de tentativas. Peça ao administrador para liberar o acesso."


def _minutos(ate):
    return max(1, math.ceil((ate - timezone.now()).total_seconds() / 60))


def msg_espera(ate):
    m = _minutos(ate)
    return f"Muitas tentativas com senha errada. Tente de novo em {m} minuto{'s' if m > 1 else ''}."


def impedimento(username):
    """Se o usuário não pode tentar agora, devolve (status, mensagem); senão None."""
    u = Usuario.objects.filter(username=username).only("is_active", "login_falhas", "login_bloqueado_ate").first()
    if not u:
        return None
    if not u.is_active:
        return 403, MSG_BLOQUEADO
    if u.login_bloqueado_ate and u.login_bloqueado_ate > timezone.now():
        return 429, msg_espera(u.login_bloqueado_ate)
    return None


def registrar_falha(username):
    """Conta um erro de senha. Devolve (status, mensagem) para a resposta, ou None se o usuário não existe."""
    with transaction.atomic():
        u = Usuario.objects.select_for_update().filter(username=username).first()
        if not u:
            return None
        u.login_falhas += 1
        campos = ["login_falhas"]
        if u.login_falhas >= LIMITE:
            u.is_active = False
            u.login_bloqueado_ate = None
            campos += ["is_active", "login_bloqueado_ate"]
        elif u.login_falhas in ESPERAS:
            u.login_bloqueado_ate = timezone.now() + ESPERAS[u.login_falhas]
            campos.append("login_bloqueado_ate")
        u.save(update_fields=campos)

    if not u.is_active:
        invalidar_tokens(u)
        return 403, MSG_BLOQUEADO
    if u.login_falhas in ESPERAS:
        return 429, msg_espera(u.login_bloqueado_ate)
    restam = POR_RODADA - u.login_falhas % POR_RODADA
    return 401, f"Usuário ou senha incorretos. Resta{'m' if restam > 1 else ''} {restam} tentativa{'s' if restam > 1 else ''}."


def zerar(usuario):
    """Zera a contagem (login certo ou desbloqueio pelo administrador)."""
    if usuario.login_falhas or usuario.login_bloqueado_ate:
        Usuario.objects.filter(pk=usuario.pk).update(login_falhas=0, login_bloqueado_ate=None)
        usuario.login_falhas, usuario.login_bloqueado_ate = 0, None
