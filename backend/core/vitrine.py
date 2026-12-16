"""Regras da vitrine (catálogo público da loja): WhatsApp, link, vagas do plano e itens visíveis.

Os limites de cada plano ficam em core/planos.py; a API do lojista, em core/vitrine_views.py.
"""
import re
import unicodedata
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from rest_framework.exceptions import PermissionDenied

from . import planos
from .fields import url_relativa_media
from .models import Loja, ProdutoVitrine, Servico, Vitrine
from .pdf import brl

CATEGORIA_SERVICOS = "Serviços"
SALT_PREVIA = "vitrine-previa"
MINUTOS_PREVIA = 30
# 55 + DDD (sem zeros) + 8 ou 9 dígitos.
_RE_WHATSAPP = re.compile(r"55[1-9]{2}\d{8,9}")


def normalizar_whatsapp(texto):
    """Só dígitos, com 55 na frente (ex.: "(086) 99999-0000" -> "5586999990000"), ou None se inválido."""
    digitos = re.sub(r"[^0-9]", "", texto or "").lstrip("0")
    if len(digitos) in (10, 11):  # sem o país; um DDD 55 (RS) também cai aqui
        digitos = "55" + digitos
    return digitos if _RE_WHATSAPP.fullmatch(digitos) else None


def whatsapp_da_vitrine(loja, vitrine=None):
    """Número que recebe os contatos: o da vitrine ou, se vazio, o telefone da loja. None se inválido."""
    vitrine = vitrine or Vitrine.objects.filter(loja=loja).first()
    return normalizar_whatsapp((vitrine and vitrine.whatsapp) or loja.telefone)


def link_da_vitrine(loja):
    return f"{settings.VITRINE_URL_BASE}/{loja.slug}" if loja.slug else None


def texto_preco(preco):
    return "Consulte" if preco is None else brl(preco)


def link_whatsapp(numero, texto):
    return f"https://wa.me/{numero}?text={quote(texto, safe='')}"


def mensagem_do_item(loja, vitrine, item):
    """Texto que o cliente envia ao tocar num item (`item` vem de itens_visiveis_vitrine)."""
    if item["esgotado"]:
        return f"Olá! Vi no catálogo: {item['nome']}. Está esgotado, tem previsão de chegar?"
    inicio = item["mensagem"] or vitrine.saudacao or f"Olá! Vi no catálogo da {loja.nome}:"
    return f"{inicio} {item['nome']} – {texto_preco(item['preco'])}"


def gerar_token_previa(loja):
    return signing.dumps({"loja": loja.pk}, salt=SALT_PREVIA)


def token_previa_valido(loja, token):
    try:
        return signing.loads(token or "", salt=SALT_PREVIA, max_age=MINUTOS_PREVIA * 60) == {"loja": loja.pk}
    except signing.BadSignature:  # inclui o token vencido (SignatureExpired)
        return False


def travar_loja(loja_id):
    """Mesma trava do limite de OS e de usuários: chamar dentro de transaction.atomic(), antes de contar."""
    return Loja.objects.select_for_update().get(pk=loja_id)


def tem_vaga_item(loja, novos=1):
    restantes = planos.uso_vitrine(loja)["itens"]["restantes"]
    return restantes is None or novos <= restantes


def exigir_vaga_item(loja, novos=1):
    if not tem_vaga_item(loja, novos):
        limite = planos.limite_itens_vitrine(loja)
        raise PermissionDenied({
            "code": "limite_itens_vitrine",
            "detail": f"Seu plano permite até {limite} itens na vitrine (produtos visíveis e serviços). "
                      "Oculte algum item ou mude para um plano superior.",
        })


def exigir_vaga_foto(loja):
    if planos.uso_vitrine(loja)["fotos"]["restantes"] == 0:
        limite = planos.limite_fotos_vitrine(loja)
        raise PermissionDenied({
            "code": "limite_fotos_vitrine",
            "detail": f"Seu plano permite até {limite} produtos com foto na vitrine. Remova a foto de outro produto.",
        })


def sem_acento(texto):
    # Ordena igual no SQLite e no PostgreSQL, sem diferenciar acento nem maiúscula.
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).casefold()


def _ordem(item):
    categoria = item["categoria"]
    return (not item["destaque"], not categoria, sem_acento(categoria), sem_acento(item["nome"]),
            item["tipo"], item["id"])


def itens_visiveis_vitrine(loja):
    """Itens que o público vê, já na ordem e dentro dos limites do plano. `preco` None = "Consulte".

    Loja acima do limite (baixou de plano): mostra só os primeiros itens, e só as primeiras fotos.
    Não apaga nada: voltando ao plano maior, tudo reaparece. Não confere se a vitrine está publicada.
    """
    itens = [{
        "tipo": "produto", "id": p.pk, "nome": p.nome, "descricao": p.descricao, "preco": p.preco,
        "categoria": p.categoria, "foto": url_relativa_media(p.foto), "mensagem": p.mensagem,
        "esgotado": p.esgotado, "destaque": p.destaque,
    } for p in ProdutoVitrine.objects.filter(loja=loja, mostrar=True)]
    itens += [{
        "tipo": "servico", "id": s.pk, "nome": s.nome, "descricao": "", "preco": s.preco or None,
        "categoria": CATEGORIA_SERVICOS, "foto": None, "mensagem": "", "esgotado": False, "destaque": False,
    } for s in Servico.objects.filter(loja=loja, ativo=True, na_vitrine=True)]
    itens = sorted(itens, key=_ordem)[:planos.limite_itens_vitrine(loja)]

    com_foto = [i for i in itens if i["foto"]]
    limite_fotos = planos.limite_fotos_vitrine(loja)
    for item in com_foto[limite_fotos:] if limite_fotos is not None else []:
        item["foto"] = None
    return itens
