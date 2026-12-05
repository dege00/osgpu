from django.db.models import Q

from .models import OrdemServico


def ordens_visiveis(user):
    """OS que o usuário pode acessar: da loja dele; sem "os.ver_todas", só as dele ou sem técnico."""
    qs = OrdemServico.objects.filter(loja_id=user.loja_id)
    if not user.pode("os.ver_todas"):
        qs = qs.filter(Q(tecnico=user) | Q(tecnico__isnull=True))
    return qs
