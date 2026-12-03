"""Validação e preparo dos arquivos do tema (logo, papel de parede e vídeo)."""
import uuid
from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps
from rest_framework.exceptions import ValidationError

from .imagens import ERROS_IMAGEM, FORMATOS, MARCAS_HEIC, MAX_PIXELS

MB = 1024 * 1024
MAX_LOGO_BYTES = 2 * MB
MAX_IMAGEM_BYTES = 10 * MB
MAX_VIDEO_BYTES = 10 * MB
EXTENSOES = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
MARCAS_AUDIO = {b"M4A ", b"M4B ", b"M4P ", b"F4A ", b"F4B "}
ASSINATURA_EBML = b"\x1a\x45\xdf\xa3"  # início de arquivos WebM/Matroska


def _erro(campo, mensagem):
    return ValidationError({campo: mensagem})


def processar_imagem(arquivo, campo, max_lado, max_bytes):
    """Aceita só PNG/JPEG/WEBP reais, reduz ao tamanho máximo e regrava (descarta EXIF e dados extras)."""
    if arquivo.size > max_bytes:
        raise _erro(campo, f"O arquivo deve ter no máximo {max_bytes // MB} MB.")
    mensagem = "Envie uma imagem PNG, JPG ou WEBP."
    try:
        arquivo.seek(0)
        with Image.open(arquivo) as teste:
            if teste.format not in FORMATOS:
                raise _erro(campo, mensagem)
            if teste.width * teste.height > MAX_PIXELS:
                raise _erro(campo, "A imagem tem resolução alta demais. Reduza-a e tente de novo.")
            teste.verify()
        arquivo.seek(0)
        img = Image.open(arquivo)
        formato = img.format
        img = ImageOps.exif_transpose(img)
        img.thumbnail((max_lado, max_lado), Image.LANCZOS)  # só reduz, nunca amplia
        tem_alfa = img.mode in ("RGBA", "LA") or "transparency" in img.info
        if formato == "PNG" and campo != "logo" and not tem_alfa:
            formato = "JPEG"  # foto em PNG sem transparência fica muito mais leve em JPEG
        if formato == "JPEG" and img.mode != "RGB":
            img = img.convert("RGB")
        if formato in ("PNG", "WEBP") and img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA" if tem_alfa else "RGB")
        buf = BytesIO()
        opcoes = {"quality": 85, "optimize": True} if formato in ("JPEG", "WEBP") else {"optimize": True}
        img.save(buf, format=formato, **opcoes)
    except ERROS_IMAGEM:
        raise _erro(campo, mensagem) from None
    return ContentFile(buf.getvalue(), name=f"{uuid.uuid4().hex}{EXTENSOES[formato]}")


def processar_video(arquivo, campo="login_video"):
    """Aceita só MP4 ou WebM de verdade (confere os primeiros bytes, não a extensão) de até 10 MB."""
    if arquivo.size > MAX_VIDEO_BYTES:
        raise _erro(campo, f"O vídeo deve ter no máximo {MAX_VIDEO_BYTES // MB} MB.")
    arquivo.seek(0)
    cabecalho = arquivo.read(64)
    arquivo.seek(0)
    if cabecalho[4:8] == b"ftyp" and cabecalho[8:12] not in MARCAS_HEIC | MARCAS_AUDIO:
        extensao = ".mp4"
    elif cabecalho[:4] == ASSINATURA_EBML and b"webm" in cabecalho:
        extensao = ".webm"
    else:
        raise _erro(campo, "Envie um vídeo MP4 ou WEBM.")
    return ContentFile(arquivo.read(), name=f"{uuid.uuid4().hex}{extensao}")
