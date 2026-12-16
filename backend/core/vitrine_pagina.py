"""Página pública da vitrine (/vitrine/<apelido>/): HTML pronto, sem login e sem depender do SPA.

O link fica na bio do Instagram: em qualquer situação a resposta é uma página amigável.
Só entra no template o que o público pode ver; ids, custos e dados do cadastro ficam aqui.
"""
import re
import secrets
from urllib.parse import quote, urlsplit

from django.conf import settings
from django.http import HttpResponsePermanentRedirect
from django.shortcuts import render
from django.views.decorators.http import require_safe

from . import planos
from .apelidos import formato_valido
from .fields import url_relativa_media
from .models import Loja, Vitrine
from .vitrine import (itens_visiveis_vitrine, link_da_vitrine, link_whatsapp, mensagem_do_item, sem_acento, texto_preco,
                      token_previa_valido, whatsapp_da_vitrine)

SITE_DUKON = "https://dukon.tech"
COR_TOPO, COR_DESTAQUE = "#13201C", "#1F6F54"  # as mesmas do tema padrão do sistema
_RE_COR = re.compile(r"#[0-9A-Fa-f]{6}")


def _cor_valida(valor, padrao):
    return valor if _RE_COR.fullmatch(valor or "") else padrao


def _cor(loja, campo, padrao):
    return _cor_valida(getattr(getattr(loja, "tema", None), campo, ""), padrao)


def _escapar_css(texto):
    """Texto para dentro de url("...") no <style>: o que não for letra, número ou ._~:/- vira escape do CSS.

    Ali dentro o escape de HTML não vale; assim, nem aspas nem "</style>" saem da string.
    """
    return re.sub(r"[^A-Za-z0-9._~:/-]", lambda c: f"\\{ord(c[0]):x} ", texto)


def _texto_sobre(cor):
    """Branco ou escuro: o que tiver mais contraste com a cor (luminância relativa do WCAG)."""
    canais = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canais)
    return "#FFFFFF" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.18 else "#111111"


def _base(request):
    return settings.FRONTEND_URL or request.build_absolute_uri("/").rstrip("/")


def _responder(request, contexto, status=200, cache="no-cache"):
    nonce = secrets.token_urlsafe(16)
    contexto = {"nonce": nonce, "site_dukon": SITE_DUKON, "cor_topo": COR_TOPO, "cor_destaque": COR_DESTAQUE,
                **contexto}
    # Sobre a capa (escurecida), o texto é sempre branco.
    contexto["sobre_topo"] = "#FFFFFF" if contexto.get("capa_css") else _texto_sobre(contexto["cor_topo"])
    contexto["sobre_destaque"] = _texto_sobre(contexto["cor_destaque"])
    resposta = render(request, "core/vitrine.html", contexto, status=status)
    origem = urlsplit(_base(request))
    resposta["Cache-Control"] = cache
    resposta["Content-Security-Policy"] = (
        f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
        f"img-src 'self' {origem.scheme}://{origem.netloc}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    return resposta


def _cartoes(loja, vitrine, numero, base):
    """Cartões e categorias, só com o que aparece na página. `grupo` é a posição da categoria no filtro."""
    cartoes, categorias, grupos = [], [], {}
    for item in itens_visiveis_vitrine(loja):
        grupo = None
        if item["categoria"]:
            chave = sem_acento(item["categoria"])  # "Películas" e "peliculas" são a mesma
            if chave not in grupos:
                grupos[chave] = len(categorias)
                categorias.append(item["categoria"])
            grupo = grupos[chave]
        cartoes.append({
            "nome": item["nome"], "descricao": item["descricao"], "preco": texto_preco(item["preco"]),
            "foto": base + item["foto"] if item["foto"] else None, "esgotado": item["esgotado"],
            "destaque": item["destaque"], "grupo": grupo,
            "link": link_whatsapp(numero, mensagem_do_item(loja, vitrine, item)) if numero else None,
        })
    return cartoes, categorias


@require_safe
def pagina_vitrine(request, apelido=""):
    minusculo = apelido.lower()
    if minusculo != apelido and formato_valido(minusculo):
        # Relativo: vale em /vitrine/LOJA/ e também em dukon.tech/LOJA, onde o Caddy esconde o /vitrine/.
        consulta = request.META.get("QUERY_STRING", "")
        return HttpResponsePermanentRedirect(f"../{quote(minusculo)}/" + (f"?{consulta}" if consulta else ""))

    loja = None
    if formato_valido(apelido):  # antes do banco: o PostgreSQL dá erro com caractere nulo
        loja = Loja.objects.select_related("tema", "vitrine").filter(slug=apelido).first()
    if loja is None:
        return _responder(request, {"estado": "nao_encontrada", "titulo": "Loja não encontrada", "noindex": True},
                          status=404)

    base = _base(request)
    vitrine = getattr(loja, "vitrine", None) or Vitrine(loja=loja)
    numero = whatsapp_da_vitrine(loja, vitrine)
    logo, capa = url_relativa_media(loja.logo), url_relativa_media(vitrine.capa)
    contexto = {
        "titulo": loja.nome, "logo": base + logo if logo else None,
        "iniciais": "".join(p[0] for p in loja.nome.split()[:2]).upper(),
        # O plano não é conferido aqui: loja que baixou de plano mantém o visual gravado, só não o edita.
        "cor_topo": _cor_valida(vitrine.cor_topo, _cor(loja, "cor_menu", COR_TOPO)),
        "cor_destaque": _cor(loja, "cor_destaque", COR_DESTAQUE),
        "capa_css": _escapar_css(base + capa) if capa else "", "logo_fundo_branco": vitrine.logo_fundo_branco,
    }

    tem_plano = planos.loja_tem(loja, "vitrine")
    previa = tem_plano and token_previa_valido(loja, request.GET.get("previa"))
    if not previa and not (tem_plano and vitrine.publicada):
        return _responder(request, {
            **contexto, "estado": "indisponivel", "noindex": True,
            "whatsapp": link_whatsapp(numero, f"Olá! Vim pelo link da {loja.nome}.") if numero else None,
        })

    cartoes, categorias = _cartoes(loja, vitrine, numero, base)
    return _responder(request, {
        **contexto, "estado": "catalogo", "noindex": previa, "previa": previa, "sobre": vitrine.sobre,
        "whatsapp": link_whatsapp(numero, vitrine.saudacao or f"Olá! Vi o catálogo da {loja.nome}.") if numero else None,
        "cartoes": cartoes, "categorias": categorias, "og_url": link_da_vitrine(loja),
    }, cache="no-store" if previa else "public, max-age=60")
