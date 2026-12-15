"""Catálogo dos planos de cada loja: recursos liberados e limites.

O plano diz o que a LOJA contratou; as funções (core/funcoes.py) dizem o que cada
USUÁRIO pode fazer dentro da loja. Os números e listas de cada plano ficam só aqui.

Exceções por loja (campos de Loja): limite_os_mes e limite_usuarios.
    None -> vale o limite do plano
    0    -> sem limite (usado nas lojas que já existiam antes dos planos)
    N    -> limite N
Nas funções abaixo, None no resultado significa "sem limite".

Para criar um recurso novo: adicione em RECURSOS (o plano completo ganha automaticamente)
e inclua nos outros planos se fizer sentido. Nunca renomeie uma chave de plano sem uma
migration que converta o valor gravado nas lojas.
"""
from datetime import datetime, time

from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

RECURSOS = [
    ("os", "Ordens de serviço"),
    ("clientes", "Clientes"),
    ("servicos", "Serviços"),
    ("link_cliente", "Link de acompanhamento do cliente"),
    ("whatsapp", "Envio pelo WhatsApp"),
    ("pdf", "PDF e impressão da OS"),
    ("assinatura", "Assinatura do cliente na OS"),
    ("estoque", "Estoque de peças"),
    ("financeiro", "Financeiro"),
    ("exportar", "Exportar para Excel"),
    ("usuarios", "Usuários extras"),
    ("ajustes", "Tela de ajustes (plano e senha)"),
    ("administracao", "Dados da loja, logotipo, checklist e usuários"),
]

TODOS = [chave for chave, _ in RECURSOS]

# Grátis: sem PDF/impressão, sem assinatura do cliente e sem a tela Ajustes (troca a própria senha
# pelo link da tela Início).
# Básico: tem a tela Ajustes (plano e senha), mas não a administração da loja (dados, logotipo,
# checklist, usuários) nem a exportação. A troca da própria senha vale em todos os planos.
_GRATIS = ["os", "clientes", "servicos", "link_cliente", "whatsapp"]
_BASICO = _GRATIS + ["pdf", "assinatura", "estoque", "financeiro", "ajustes"]

PLANOS = {
    "gratis": {"rotulo": "Grátis", "recursos": _GRATIS, "limite_os_mes": 10, "limite_usuarios": 1},
    "basico": {"rotulo": "Básico", "recursos": _BASICO, "limite_os_mes": None, "limite_usuarios": 1},
    "completo": {"rotulo": "Completo", "recursos": TODOS, "limite_os_mes": None, "limite_usuarios": 3},
}

PLANO_PADRAO = "gratis"
ESCOLHAS = [(chave, p["rotulo"]) for chave, p in PLANOS.items()]

# Função (core/funcoes.py) -> recurso do plano que ela exige. Função fora daqui não depende
# do plano (os.receber, por exemplo, vale em todos). Usado por Usuario.pode/funcoes_efetivas.
RECURSO_DA_FUNCAO = {
    "financeiro.ver": "financeiro",
    "financeiro.lancar": "financeiro",
    "dados.exportar": "exportar",
    "estoque.editar": "estoque",
    "loja.configurar": "administracao",
}

MENSAGEM_PLANO = "Recurso disponível em um plano superior."


class RecursoForaDoPlano(PermissionDenied):
    """403 com code="plano", para o frontend diferenciar de "peça ao administrador"."""

    def __init__(self, detail=MENSAGEM_PLANO):
        super().__init__({"detail": detail, "code": "plano"})


def _plano(loja):
    # Plano desconhecido cai no grátis: na dúvida, libera o mínimo.
    return PLANOS.get(getattr(loja, "plano", None), PLANOS[PLANO_PADRAO])


def rotulo_do_plano(loja):
    return _plano(loja)["rotulo"]


def recursos_do_plano(loja):
    """Recursos liberados para a loja, na ordem do catálogo."""
    liberados = set(_plano(loja)["recursos"])
    return [r for r in TODOS if r in liberados]


def loja_tem(loja, recurso):
    return recurso in set(_plano(loja)["recursos"])


def exigir_recurso(loja, recurso):
    """Levanta 403 code="plano" se o plano da loja não inclui o recurso."""
    if not loja_tem(loja, recurso):
        raise RecursoForaDoPlano()


def funcao_no_plano(loja, funcao):
    """A função vale no plano da loja? (só as do RECURSO_DA_FUNCAO dependem do plano)."""
    recurso = RECURSO_DA_FUNCAO.get(funcao)
    return recurso is None or loja_tem(loja, recurso)


def _limite(loja, campo):
    excecao = getattr(loja, campo, None)
    if excecao is not None:
        return excecao or None  # 0 = sem limite
    return _plano(loja)[campo]


def limite_os_mes(loja):
    return _limite(loja, "limite_os_mes")


def limite_usuarios(loja):
    return _limite(loja, "limite_usuarios")


def os_criadas_no_mes(loja, hoje=None):
    """OS da loja criadas desde o dia 1º do mês corrente (fuso da loja = TIME_ZONE)."""
    from .models import OrdemServico

    hoje = hoje or timezone.localdate()
    inicio = timezone.make_aware(datetime.combine(hoje.replace(day=1), time.min))
    return OrdemServico.objects.filter(loja=loja, criado_em__gte=inicio).count()


def validar_plano(valor):
    """Devolve a chave do plano ou levanta ValueError com mensagem clara (usado pelos comandos)."""
    if valor not in PLANOS:
        raise ValueError(f'Plano inválido: "{valor}". Use um destes: {", ".join(PLANOS)}.')
    return valor


def _texto_limite(loja, campo, unidade):
    excecao = getattr(loja, campo)
    if excecao == 0:
        return "sem limite (exceção da loja)"
    if excecao is not None:
        return f"{excecao} {unidade} (exceção da loja)"
    do_plano = PLANOS.get(loja.plano, PLANOS[PLANO_PADRAO])[campo]
    return "sem limite (do plano)" if do_plano is None else f"{do_plano} {unidade} (do plano)"


def resumo_da_loja(loja):
    """Texto curto para os comandos: identificação, plano e limites. Sem senhas nem dados pessoais."""
    return "\n".join([
        f"Loja id {loja.pk}: {loja.nome}",
        f"  Apelido (slug): {loja.slug or '(sem)'}",
        f"  Plano: {rotulo_do_plano(loja)} ({loja.plano})",
        f"  OS por mês: {_texto_limite(loja, 'limite_os_mes', 'OS')}",
        f"  Usuários: {_texto_limite(loja, 'limite_usuarios', 'usuário(s)')}",
    ])


def uso_os(loja):
    usadas = os_criadas_no_mes(loja)
    limite = limite_os_mes(loja)
    return {"usadas": usadas, "limite": limite, "restantes": None if limite is None else max(limite - usadas, 0)}
