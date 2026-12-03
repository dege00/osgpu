"""Painel de personalização do sistema.

O tema é global e público para leitura (a tela de login precisa dele antes de haver usuário).
Escrever exige a senha do dono (`PAINEL_TEMA_SENHA_HASH`), conferida só no servidor, que devolve
um token assinado de curta duração. Trocar a senha invalida os tokens já emitidos.
"""
import hashlib
import logging

from django.conf import settings
from django.core import signing
from django.core.files.storage import default_storage
from django.db import transaction
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from .models import COR_HEX, TemaSistema
from .tema_arquivos import MAX_IMAGEM_BYTES, MAX_LOGO_BYTES, processar_imagem, processar_video
from .tema_senha import verificar

logger = logging.getLogger(__name__)

SALT_TOKEN = "painel-tema"
VALIDADE_TOKEN_SEGUNDOS = 30 * 60
ARQUIVOS = ("logo", "login_imagem", "login_video")
CAMPOS_PUBLICOS = ("logo", "cor_menu", "cor_destaque", "login_fundo_tipo", "login_cor", "login_imagem",
                   "login_video", "caixa_vertical", "caixa_horizontal", "caixa_opacidade")


class PainelDesativado(APIException):
    status_code = status.HTTP_404_NOT_FOUND
    default_detail = {"detail": "O painel de tema não está ativado neste servidor.", "codigo": "painel_desativado"}


def serializar(tema):
    dados = {c: getattr(tema, c) for c in CAMPOS_PUBLICOS if c not in ARQUIVOS}
    for c in ARQUIVOS:
        arquivo = getattr(tema, c)
        dados[c] = arquivo.url if arquivo else ""  # caminho relativo (/media/tema/...)
    return dados


def ip_de(request):
    return BaseThrottle().get_ident(request)


def painel_ativo():
    return bool(settings.PAINEL_TEMA_SENHA_HASH)


def _marca_senha():
    return hashlib.sha256(settings.PAINEL_TEMA_SENHA_HASH.encode()).hexdigest()


def exigir_token(request):
    if not painel_ativo():
        raise PainelDesativado()
    try:
        dados = signing.loads(request.headers.get("X-Tema-Token", ""), salt=SALT_TOKEN, max_age=VALIDADE_TOKEN_SEGUNDOS)
        valido = dados.get("senha") == _marca_senha()  # token de uma senha antiga deixa de valer
    except signing.BadSignature:  # inclui SignatureExpired
        valido = False
    if not valido:
        raise PermissionDenied("Sessão do painel inválida ou expirada. Digite a senha de novo.")


def marcado(request, nome):
    return str(request.data.get(nome, "")).lower() in ("1", "true", "on", "sim")


class CamposTema(serializers.Serializer):
    """Valida os campos simples: valor inválido vira erro 400 (nunca é ignorado em silêncio)."""
    cor_menu = serializers.RegexField(COR_HEX.regex, required=False)
    cor_destaque = serializers.RegexField(COR_HEX.regex, required=False)
    login_cor = serializers.RegexField(COR_HEX.regex, required=False)
    login_fundo_tipo = serializers.ChoiceField(choices=[c for c, _ in TemaSistema.FUNDOS], required=False)
    caixa_vertical = serializers.ChoiceField(choices=[c for c, _ in TemaSistema.VERTICAL], required=False)
    caixa_horizontal = serializers.ChoiceField(choices=[c for c, _ in TemaSistema.HORIZONTAL], required=False)
    caixa_opacidade = serializers.IntegerField(min_value=60, max_value=100, required=False)


class TemaBase(APIView):
    authentication_classes = []  # público: um token de login vencido no navegador não pode causar 401
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser, JSONParser]


class TemaView(TemaBase):
    def get(self, request):
        return Response(serializar(TemaSistema.carregar()), headers={"Cache-Control": "no-cache"})

    def patch(self, request):
        exigir_token(request)
        tema = TemaSistema.carregar()
        campos = CamposTema(data=request.data, partial=True)
        campos.is_valid(raise_exception=True)

        novos = {}
        for campo in ("logo", "login_imagem"):
            arquivo = request.FILES.get(campo)
            if arquivo:
                limite = (512, MAX_LOGO_BYTES) if campo == "logo" else (1920, MAX_IMAGEM_BYTES)
                novos[campo] = processar_imagem(arquivo, campo, *limite)
        if request.FILES.get("login_video"):
            novos["login_video"] = processar_video(request.FILES["login_video"])

        remover = {c for c in ARQUIVOS if marcado(request, f"remover_{c}") and c not in novos}
        for campo, valor in campos.validated_data.items():
            setattr(tema, campo, valor)
        # tudo é validado ANTES de gravar qualquer arquivo: um erro nunca deixa arquivo órfão nem apaga o antigo
        for tipo, campo in (("imagem", "login_imagem"), ("video", "login_video")):
            existe = campo in novos or (bool(getattr(tema, campo)) and campo not in remover)
            if tema.login_fundo_tipo == tipo and not existe:
                raise serializers.ValidationError({campo: f"Envie o arquivo para usar {tipo} como fundo."})

        antigos = []
        with transaction.atomic():
            for campo in ARQUIVOS:
                atual = getattr(tema, campo)
                if campo in novos:
                    antigos.append(atual.name)
                    atual.save(novos[campo].name, novos[campo], save=False)
                elif campo in remover and atual:
                    antigos.append(atual.name)
                    setattr(tema, campo, "")
            tema.save()
        for nome in filter(None, antigos):
            default_storage.delete(nome)
        logger.info("Tema alterado (campos: %s) ip=%s", sorted(set(campos.validated_data) | set(novos) | remover),
                    ip_de(request))
        return Response(serializar(tema))


class DesbloquearTema(TemaBase):
    # só a tentativa de senha é limitada (5/min por IP); salvar e restaurar exigem o token e não têm limite
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "tema"

    def post(self, request):
        if not painel_ativo():
            raise PainelDesativado()
        if not verificar(str(request.data.get("senha", "")), settings.PAINEL_TEMA_SENHA_HASH):
            logger.warning("Senha incorreta no painel de tema ip=%s", ip_de(request))
            raise PermissionDenied("Senha incorreta.")
        logger.info("Painel de tema desbloqueado ip=%s", ip_de(request))
        return Response({"token": signing.dumps({"senha": _marca_senha()}, salt=SALT_TOKEN),
                         "expira_em": VALIDADE_TOKEN_SEGUNDOS})


class RestaurarTema(TemaBase):
    def post(self, request):
        exigir_token(request)
        tema = TemaSistema.carregar()
        antigos = [getattr(tema, c).name for c in ARQUIVOS]
        for campo in CAMPOS_PUBLICOS:
            setattr(tema, campo, TemaSistema._meta.get_field(campo).get_default())
        tema.save()
        for nome in filter(None, antigos):
            default_storage.delete(nome)
        logger.info("Tema restaurado ao padrão ip=%s", ip_de(request))
        return Response(serializar(tema))
