"""API do lojista para a vitrine (autenticada; cada loja só vê o que é dela)."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.urls import reverse
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from . import planos
from .imagens import processar_foto_vitrine
from .models import ProdutoVitrine, Servico, Vitrine, apagar_arquivo_apos_commit
from .serializers import ProdutoVitrineSerializer, ServicoVitrineSerializer, VitrineSerializer
from .views import ESCRITA, LojaViewSet, PorPlanoEFuncao, exigir
from .vitrine import (MINUTOS_PREVIA, exigir_vaga_foto, exigir_vaga_item, gerar_token_previa, link_da_vitrine,
                      normalizar_whatsapp, travar_loja, whatsapp_da_vitrine)

FUNCAO = "vitrine.editar"


def exigir_apelido(loja):
    if not loja.slug:
        raise ValidationError({"code": "sem_apelido",
                               "detail": "Sua loja ainda não tem um apelido (endereço próprio). Fale com o suporte."})


class VitrineView(APIView):
    """Configuração, uso do plano e link."""
    permission_classes = [PorPlanoEFuncao]
    recursos = {"*": "vitrine"}
    funcoes = exigir(FUNCAO, ("get", "patch"))

    @staticmethod
    def _resposta(loja, vitrine):
        return Response({
            **VitrineSerializer(vitrine).data,
            "whatsapp_efetivo": whatsapp_da_vitrine(loja, vitrine),
            "link": link_da_vitrine(loja),
            "uso": planos.uso_vitrine(loja),
        })

    def get(self, request):
        loja = request.user.loja
        return self._resposta(loja, Vitrine.objects.filter(loja=loja).first() or Vitrine(loja=loja))

    def patch(self, request):
        with transaction.atomic():
            loja = travar_loja(request.user.loja_id)
            vitrine, _ = Vitrine.objects.get_or_create(loja=loja)
            s = VitrineSerializer(vitrine, data=request.data, partial=True)
            s.is_valid(raise_exception=True)
            dados = s.validated_data
            if dados.get("whatsapp"):
                dados["whatsapp"] = normalizar_whatsapp(dados["whatsapp"])
                if not dados["whatsapp"]:
                    raise ValidationError({"code": "whatsapp_vitrine",
                                           "detail": "WhatsApp inválido. Informe o DDD e o número."})
            vitrine = s.save()
            if vitrine.publicada and ("publicada" in dados or "whatsapp" in dados):
                self._exigir_publicavel(loja, vitrine)  # o erro desfaz a transação
        return self._resposta(loja, vitrine)

    @staticmethod
    def _exigir_publicavel(loja, vitrine):
        exigir_apelido(loja)
        if not whatsapp_da_vitrine(loja, vitrine):
            raise ValidationError({"code": "whatsapp_vitrine",
                                   "detail": "Informe um WhatsApp válido, com DDD, para publicar a vitrine."})


class VitrinePreviaView(APIView):
    """Link temporário para o lojista ver a página mesmo sem publicar ("Ver como cliente")."""
    permission_classes = [PorPlanoEFuncao]
    recursos = {"*": "vitrine"}
    funcoes = exigir(FUNCAO, ("get",))

    def get(self, request):
        loja = request.user.loja
        exigir_apelido(loja)
        return Response({"link": f"{reverse('vitrine', args=[loja.slug])}?previa={gerar_token_previa(loja)}",
                         "validade_minutos": MINUTOS_PREVIA})


class ProdutoVitrineViewSet(LojaViewSet):
    queryset = ProdutoVitrine.objects.all()
    serializer_class = ProdutoVitrineSerializer
    search_fields = ["nome", "categoria"]
    parser_classes = [JSONParser]
    recursos = {"*": "vitrine"}
    funcoes = exigir(FUNCAO, ESCRITA + ("list", "retrieve", "foto", "remover_foto"))

    def _travar_produto(self, loja, pk):
        # Relido dentro da trava: edição e envio de foto ao mesmo tempo não se sobrescrevem.
        return get_object_or_404(ProdutoVitrine.objects.select_for_update(), pk=pk, loja=loja)

    def perform_create(self, serializer):
        with transaction.atomic():
            loja = travar_loja(self.request.user.loja_id)
            if serializer.validated_data.get("mostrar", True):
                exigir_vaga_item(loja)
            serializer.save(loja=loja)

    def perform_update(self, serializer):
        with transaction.atomic():
            loja = travar_loja(self.request.user.loja_id)
            atual = self._travar_produto(loja, serializer.instance.pk)
            if serializer.validated_data.get("mostrar", atual.mostrar) and not atual.mostrar:
                exigir_vaga_item(loja)
            serializer.instance = atual
            serializer.save()

    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def foto(self, request, pk=None):
        """Envia ou troca a foto (campo "foto")."""
        produto = self.get_object()
        conteudo = processar_foto_vitrine(request.FILES.get("foto"))  # fora da trava: é a parte demorada
        novo = None
        try:
            with transaction.atomic():
                loja = travar_loja(request.user.loja_id)
                produto = self._travar_produto(loja, produto.pk)
                if not produto.foto:  # trocar não gasta vaga
                    exigir_vaga_foto(loja)
                apagar_arquivo_apos_commit(produto.foto)
                produto.foto.save("foto.webp", conteudo, save=False)
                novo = produto.foto
                produto.save(update_fields=["foto", "atualizado_em"])
        except Exception:
            if novo:  # o banco voltou atrás: não deixa arquivo órfão
                novo.storage.delete(novo.name)
            raise
        return Response(self.get_serializer(produto).data)

    @foto.mapping.delete
    def remover_foto(self, request, pk=None):
        produto = self.get_object()
        with transaction.atomic():
            produto = self._travar_produto(travar_loja(request.user.loja_id), produto.pk)
            apagar_arquivo_apos_commit(produto.foto)
            produto.foto = None
            produto.save(update_fields=["foto", "atualizado_em"])
        return Response(self.get_serializer(produto).data)


class VitrineServicosView(APIView):
    """Serviços ativos da loja; POST {"ids": [...], "valor": true|false} marca ou desmarca todos de uma vez."""
    permission_classes = [PorPlanoEFuncao]
    recursos = {"*": "vitrine"}
    funcoes = exigir(FUNCAO, ("get", "post"))

    def get(self, request):
        servicos = Servico.objects.filter(loja=request.user.loja, ativo=True)
        return Response(ServicoVitrineSerializer(servicos, many=True).data)

    def post(self, request):
        dados = request.data if isinstance(request.data, dict) else {}
        ids, valor = dados.get("ids"), dados.get("valor")
        if not isinstance(ids, list) or not ids or len(ids) > 500 or any(
                type(i) is not int or not 0 < i < 2 ** 63 for i in ids):
            raise ValidationError({"ids": "Lista de ids inválida (de 1 a 500 serviços)."})
        if type(valor) is not bool:
            raise ValidationError({"valor": "Envie true ou false."})
        ids = set(ids)
        with transaction.atomic():
            loja = travar_loja(request.user.loja_id)
            servicos = Servico.objects.filter(loja=loja, id__in=ids)
            if valor:
                servicos = servicos.filter(ativo=True)
            if servicos.count() != len(ids):
                raise ValidationError({"ids": "Há serviços inativos ou que não são desta loja."})
            novos = servicos.filter(na_vitrine=False).count() if valor else 0
            if novos:
                exigir_vaga_item(loja, novos)
            servicos.update(na_vitrine=valor)
        return self.get(request)
