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
from datetime import datetime, time, timedelta

from django.db.models import F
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
    ("vitrine", "Vitrine (catálogo público)"),
]

TODOS = [chave for chave, _ in RECURSOS]

# Grátis: sem PDF/impressão, sem assinatura do cliente e sem a tela Ajustes (troca a própria senha
# pelo link da tela Início).
# Básico: tem a tela Ajustes (plano e senha), mas não a administração da loja (dados, logotipo,
# checklist, usuários) nem a exportação. A troca da própria senha vale em todos os planos.
_GRATIS = ["os", "clientes", "servicos", "link_cliente", "whatsapp"]
_BASICO = _GRATIS + ["pdf", "assinatura", "estoque", "financeiro", "ajustes", "vitrine"]

# Vitrine: itens = produtos visíveis + serviços ativos marcados; fotos = produtos com foto.
PLANOS = {
    "gratis": {"rotulo": "Grátis", "recursos": _GRATIS, "limite_os_mes": 10, "limite_usuarios": 1,
               "limite_itens_vitrine": 0, "limite_fotos_vitrine": 0},
    "basico": {"rotulo": "Básico", "recursos": _BASICO, "limite_os_mes": None, "limite_usuarios": 1,
               "limite_itens_vitrine": 30, "limite_fotos_vitrine": 20},
    "completo": {"rotulo": "Completo", "recursos": TODOS, "limite_os_mes": None, "limite_usuarios": 3,
                 "limite_itens_vitrine": None, "limite_fotos_vitrine": 80},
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
    "vitrine.editar": "vitrine",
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


def limite_itens_vitrine(loja):
    return _limite(loja, "limite_itens_vitrine")


def limite_fotos_vitrine(loja):
    return _limite(loja, "limite_fotos_vitrine")


def _os_existentes_no_mes(loja_id, dia):
    """OS que existem hoje no banco, criadas no mês de `dia` (fuso da loja = TIME_ZONE)."""
    from .models import OrdemServico

    primeiro = dia.replace(day=1)
    proximo = (primeiro + timedelta(days=32)).replace(day=1)
    inicio, fim = (timezone.make_aware(datetime.combine(d, time.min)) for d in (primeiro, proximo))
    return OrdemServico.objects.filter(loja_id=loja_id, criado_em__gte=inicio, criado_em__lt=fim).count()


def os_criadas_no_mes(loja, hoje=None):
    """OS que a loja criou no mês, pelo contador UsoMensalOS: apagar, cancelar ou pagar não diminui.

    Sem contador ainda (nenhuma OS criada no mês desde que ele existe), vale a quantidade de OS
    existentes no mês. Só lê: quem grava é iniciar_contador_os/registrar_os_criada.
    """
    from .models import UsoMensalOS

    hoje = hoje or timezone.localdate()
    criadas = UsoMensalOS.objects.filter(loja=loja, ano=hoje.year, mes=hoje.month).values_list("criadas", flat=True).first()
    return _os_existentes_no_mes(loja.pk, hoje) if criadas is None else criadas


def iniciar_contador_os(loja_id):
    """Contador do mês corrente; se não existe, nasce com as OS que a loja já tem no mês."""
    from .models import UsoMensalOS

    hoje = timezone.localdate()
    return UsoMensalOS.objects.get_or_create(
        loja_id=loja_id, ano=hoje.year, mes=hoje.month,
        defaults={"criadas": lambda: _os_existentes_no_mes(loja_id, hoje)})[0]


def registrar_os_criada(loja_id):
    """Soma 1 no contador do mês. Chamar ANTES de gravar a OS (senão ela entraria também na
    contagem inicial), na mesma transação e com a loja travada (OrdemServico.save)."""
    from .models import UsoMensalOS

    uso = iniciar_contador_os(loja_id)
    UsoMensalOS.objects.filter(pk=uso.pk).update(criadas=F("criadas") + 1)


def _uso(usados, limite):
    return {"usados": usados, "limite": limite, "restantes": None if limite is None else max(limite - usados, 0)}


def uso_vitrine(loja):
    """Itens (produtos visíveis + serviços ativos marcados) e fotos (produtos com foto, mesmo ocultos)."""
    from .models import ProdutoVitrine, Servico

    produtos = ProdutoVitrine.objects.filter(loja=loja)
    itens = produtos.filter(mostrar=True).count() + Servico.objects.filter(loja=loja, ativo=True, na_vitrine=True).count()
    fotos = produtos.exclude(foto="").exclude(foto__isnull=True).count()
    return {"itens": _uso(itens, limite_itens_vitrine(loja)), "fotos": _uso(fotos, limite_fotos_vitrine(loja))}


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


def _texto_vitrine(loja):
    if not loja_tem(loja, "vitrine"):
        return "não incluída no plano"
    uso = uso_vitrine(loja)
    return ", ".join(f"{u['usados']} {'(sem limite)' if u['limite'] is None else 'de ' + str(u['limite'])} {nome}"
                     for nome, u in uso.items())


def resumo_da_loja(loja):
    """Texto curto para os comandos: identificação, plano e limites. Sem senhas nem dados pessoais."""
    return "\n".join([
        f"Loja id {loja.pk}: {loja.nome}",
        f"  Apelido (slug): {loja.slug or '(sem)'}",
        f"  Plano: {rotulo_do_plano(loja)} ({loja.plano})",
        f"  OS por mês: {_texto_limite(loja, 'limite_os_mes', 'OS')}",
        f"  Usuários: {_texto_limite(loja, 'limite_usuarios', 'usuário(s)')}",
        f"  Vitrine: {_texto_vitrine(loja)}",
    ])


def uso_os(loja):
    usadas = os_criadas_no_mes(loja)
    limite = limite_os_mes(loja)
    return {"usadas": usadas, "limite": limite, "restantes": None if limite is None else max(limite - usadas, 0)}
