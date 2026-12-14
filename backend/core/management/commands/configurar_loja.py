"""Configura o endereço próprio (slug), a logo, o plano/limites e o tema de login de uma loja.

Só mexe na Loja informada (slug, logo, plano, limites) e na linha de TemaLoja dela. Pode ser rodado de novo
com segurança (idempotente): não cria lojas nem usuários e mantém o que já está gravado.
"""
import argparse
import os
import re

from django.core.files import File
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.exceptions import ValidationError as DRFValidationError

from core import planos
from core.apelidos import erro_apelido
from core.imagens import MAX_IMAGEM_BYTES, reduzir_imagem
from core.models import Loja, TemaLoja
from core.pwa import gerar_icones_pwa

COR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
MAX_VIDEO_BYTES = 25 * 1024 * 1024
EXTENSOES_VIDEO = {".mp4", ".webm", ".ogv"}


def _assinatura_video_ok(extensao, dados):
    """Confere os primeiros bytes: evita salvar um arquivo qualquer com extensão de vídeo."""
    if extensao in {".mp4", ".m4v", ".mov"}:
        return dados[4:8] == b"ftyp"
    if extensao == ".webm":
        return dados[:4] == b"\x1aE\xdf\xa3"
    if extensao == ".ogv":
        return dados[:4] == b"OggS"
    return False


def _limite(valor):
    """Número inteiro >= 0 (0 = sem limite)."""
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        numero = -1
    if numero < 0:
        raise argparse.ArgumentTypeError(f'"{valor}" não é um número inteiro >= 0 (use 0 para sem limite).')
    return numero


def _arquivo_igual(arquivo, dados):
    if not arquivo:
        return False
    try:
        with arquivo.open("rb") as fh:
            return fh.read() == dados
    except (OSError, ValueError):
        return False


class Command(BaseCommand):
    help = ("Configura o apelido (slug), a logo, o plano/limites e o tema de login de uma loja. "
            "Idempotente: pode rodar de novo; não cria nada além do tema da própria loja.")

    def add_arguments(self, parser):
        parser.add_argument("--loja-id", type=int, required=True, help="Id da loja (core_loja).")
        parser.add_argument("--slug", default=None, help="Apelido do endereço (ex.: arthurgpu).")
        parser.add_argument("--cor-destaque", default=None, help="Cor de destaque em #RRGGBB.")
        parser.add_argument("--cor-menu", default=None, help="Cor do menu em #RRGGBB.")
        parser.add_argument("--login-video", default=None, help="Caminho do vídeo de login (.mp4/.webm/.ogv, até 25 MB).")
        parser.add_argument("--login-imagem", default=None, help="Caminho da imagem de login (JPEG/PNG/WEBP, até 20 MB).")
        parser.add_argument("--logo", default=None,
                            help="Caminho da logo da loja (JPEG/PNG/WEBP, até 20 MB). Gera os ícones do PWA.")
        parser.add_argument("--plano", default=None, help=f"Plano da loja: {', '.join(planos.PLANOS)}.")
        parser.add_argument("--limite-os", type=_limite, default=None,
                            help="Exceção ao limite de OS por mês do plano (0 = sem limite). Sem o argumento, não altera.")
        parser.add_argument("--limite-usuarios", type=_limite, default=None,
                            help="Exceção ao limite de usuários do plano (0 = sem limite). Sem o argumento, não altera.")

    def handle(self, *args, **options):
        try:
            loja = Loja.objects.get(pk=options["loja_id"])
        except Loja.DoesNotExist:
            raise CommandError(f'Loja com id {options["loja_id"]} não encontrada.') from None

        # Tudo é validado antes de gravar: com um argumento inválido, nada muda.
        if options["plano"] is not None:
            try:
                planos.validar_plano(options["plano"])
            except ValueError as e:
                raise CommandError(str(e)) from None
        for opcao in ("limite_os", "limite_usuarios"):  # call_command(...=x) não passa pelo type do argparse
            if options[opcao] is not None:
                try:
                    options[opcao] = _limite(options[opcao])
                except argparse.ArgumentTypeError as e:
                    raise CommandError(f"--{opcao.replace('_', '-')} inválido: {e}") from None

        novo_slug = None
        if options["slug"] is not None:
            novo_slug = options["slug"].strip() or None
            erro = erro_apelido(novo_slug, ignorar_pk=loja.pk)
            if erro:
                raise CommandError(f"Slug inválido: {erro}")

        for campo in ("cor_menu", "cor_destaque"):
            valor = options[campo]
            if valor is not None and not COR_RE.match(valor):
                raise CommandError(f"--{campo.replace('_', '-')} inválido: use uma cor no formato #RRGGBB.")

        dados_imagem = None
        nome_imagem = None
        if options["login_imagem"]:
            caminho = options["login_imagem"]
            if not os.path.isfile(caminho):
                raise CommandError(f"Arquivo de imagem não encontrado: {caminho}")
            if os.path.getsize(caminho) > MAX_IMAGEM_BYTES:
                raise CommandError("A imagem deve ter no máximo 20 MB.")
            try:
                with open(caminho, "rb") as fh:
                    reduzida = reduzir_imagem(File(fh, name=os.path.basename(caminho)), max_largura=1600)
                nome_imagem = reduzida.name
                dados_imagem = reduzida.read()
            except DRFValidationError:
                raise CommandError("Imagem inválida. Envie JPEG, PNG ou WebP.") from None

        dados_logo = None
        nome_logo = None
        if options["logo"]:
            caminho = options["logo"]
            if not os.path.isfile(caminho):
                raise CommandError(f"Arquivo de logo não encontrado: {caminho}")
            if os.path.getsize(caminho) > MAX_IMAGEM_BYTES:
                raise CommandError("A logo deve ter no máximo 20 MB.")
            try:
                with open(caminho, "rb") as fh:
                    reduzida = reduzir_imagem(File(fh, name=os.path.basename(caminho)), max_largura=600)
                nome_logo = reduzida.name
                dados_logo = reduzida.read()
            except DRFValidationError:
                raise CommandError("Logo inválida. Envie JPEG, PNG ou WebP.") from None

        dados_video = None
        if options["login_video"]:
            caminho = options["login_video"]
            if not os.path.isfile(caminho):
                raise CommandError(f"Arquivo de vídeo não encontrado: {caminho}")
            extensao = os.path.splitext(caminho)[1].lower()
            if extensao not in EXTENSOES_VIDEO:
                raise CommandError("O vídeo deve ser .mp4, .webm ou .ogv.")
            if os.path.getsize(caminho) > MAX_VIDEO_BYTES:
                raise CommandError("O vídeo deve ter no máximo 25 MB.")
            with open(caminho, "rb") as fh:
                dados_video = fh.read()
            if not _assinatura_video_ok(extensao, dados_video):
                raise CommandError("O arquivo não parece ser um vídeo válido da extensão informada.")

        alterados = []
        antigos = []
        with transaction.atomic():
            campos = []
            if options["slug"] is not None:
                loja.slug = novo_slug
                campos.append("slug")
            if dados_logo is not None:
                loja.logo.save(nome_logo, ContentFile(dados_logo), save=False)
                campos.append("logo")
                alterados.append("logo")
            for opcao, campo in (("plano", "plano"), ("limite_os", "limite_os_mes"), ("limite_usuarios", "limite_usuarios")):
                if options[opcao] is not None and getattr(loja, campo) != options[opcao]:
                    setattr(loja, campo, options[opcao])
                    campos.append(campo)
                    alterados.append(opcao.replace("_", "-"))
            if campos:
                loja.save(update_fields=campos)

            tema, _ = TemaLoja.objects.get_or_create(loja=loja)
            for campo in ("cor_menu", "cor_destaque"):
                if options[campo] is not None and getattr(tema, campo) != options[campo]:
                    setattr(tema, campo, options[campo])
                    alterados.append(campo.replace("_", "-"))

            if dados_imagem is not None and not _arquivo_igual(tema.login_imagem, dados_imagem):
                if tema.login_imagem:
                    antigos.append(tema.login_imagem)
                tema.login_imagem.save(nome_imagem, ContentFile(dados_imagem), save=False)
                alterados.append("login-imagem")

            if dados_video is not None and not _arquivo_igual(tema.login_video, dados_video):
                if tema.login_video:
                    antigos.append(tema.login_video)
                tema.login_video.save(os.path.basename(options["login_video"]), ContentFile(dados_video), save=False)
                alterados.append("login-video")

            tema.save()

        for arquivo in antigos:
            try:
                arquivo.delete(save=False)
            except OSError:
                pass

        if dados_logo is not None:
            gerar_icones_pwa(loja)

        self.stdout.write(self.style.SUCCESS(
            f'Loja "{loja.nome}" (id {loja.pk}) configurada. Apelido: {loja.slug or "(sem)"}. '
            f'Campos alterados: {", ".join(alterados) if alterados else "nenhum"}.'
        ))
        self.stdout.write(planos.resumo_da_loja(loja))
