"""Ícones do app instalável (PWA) de cada loja.

A logo da loja (Loja.logo) é transformada em quatro PNGs guardados em
/media/pwa/<id>/: os ícones do manifest (192, 512 e maskable 512) e o
apple-touch-icon do iPhone. Tudo é gerado localmente com Pillow, sem depender
de serviço externo, e sempre sobre fundo sólido (o iPhone recusa ícone com
transparência).

Sem logo, nada é gerado e o manifest usa os ícones padrão do OSGPU.
"""
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps, UnidentifiedImageError

# Nome do arquivo -> lado (quadrado) em pixels.
TAMANHOS = {
    "pwa-192.png": 192,
    "pwa-512.png": 512,
    "pwa-maskable-512.png": 512,
    "apple-touch-icon.png": 180,
}
ARQUIVOS_MANIFEST = ("pwa-192.png", "pwa-512.png", "pwa-maskable-512.png")
ARQUIVOS = tuple(TAMANHOS)
# Fração do lado ocupada pela logo. 60% deixa a margem de respiro e mantém o
# conteúdo dentro da zona segura do ícone maskable.
FRACAO_CONTEUDO = 0.60
# Acima desta luminância a logo é considerada clara e ganha fundo escuro.
LIMIAR_LOGO_CLARA = 0.72
ERROS_IMAGEM = (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError)


def _nome(loja, arquivo):
    return f"pwa/{loja.pk}/{arquivo}"


def url_icone(loja, arquivo):
    """URL pública (/media/...) de um ícone gerado."""
    return f"{settings.MEDIA_URL.rstrip('/')}/pwa/{loja.pk}/{arquivo}"


def icones_existem(loja):
    """True só se todos os arquivos do manifest existem e a loja tem logo."""
    if not loja or not loja.logo:
        return False
    return all(default_storage.exists(_nome(loja, nome)) for nome in ARQUIVOS)


def _cor_media(img):
    """Cor média RGB e luminância, considerando só os pixels visíveis (alfa >= 32)."""
    pequena = img.copy()
    pequena.thumbnail((64, 64))
    soma = [0, 0, 0]
    peso = 0
    for r, g, b, a in pequena.getdata():
        if a < 32:
            continue
        soma[0] += r * a
        soma[1] += g * a
        soma[2] += b * a
        peso += a
    if not peso:
        return (255, 255, 255), 1.0
    media = tuple(round(c / peso) for c in soma)
    luminancia = (0.2126 * media[0] + 0.7152 * media[1] + 0.0722 * media[2]) / 255
    return media, luminancia


def _fundo(img):
    """Branco para logos escuras; tom escuro da própria logo quando ela é clara."""
    media, luminancia = _cor_media(img)
    if luminancia <= LIMIAR_LOGO_CLARA:
        return (255, 255, 255)
    # Escurece a cor média até virar um fundo com contraste para a logo clara.
    return tuple(max(0, min(255, round(c * 0.30))) for c in media)


def _desenhar(img, lado, fundo):
    alvo = max(1, round(lado * FRACAO_CONTEUDO))
    largura, altura = img.size
    escala = min(alvo / largura, alvo / altura)
    nw = max(1, round(largura * escala))
    nh = max(1, round(altura * escala))
    # LANCZOS serve tanto para reduzir quanto para ampliar logos minúsculas.
    redimensionada = img.resize((nw, nh), Image.LANCZOS)
    icone = Image.new("RGB", (lado, lado), fundo)  # RGB: sem canal alfa
    icone.paste(redimensionada, ((lado - nw) // 2, (lado - nh) // 2), redimensionada)
    return icone


def _salvar(loja, arquivo, dados):
    nome = _nome(loja, arquivo)
    if default_storage.exists(nome):  # sobrescreve o arquivo antigo com o mesmo nome
        default_storage.delete(nome)
    default_storage.save(nome, ContentFile(dados))


def gerar_icones_pwa(loja):
    """Gera (ou regera) os ícones a partir de Loja.logo.

    Devolve True quando gravou os arquivos e False quando a loja não tem logo
    ou a imagem é inválida (nesse caso o manifest segue com os ícones padrão).
    """
    if not loja or not loja.logo:
        return False
    try:
        with loja.logo.open("rb") as fh:
            img = Image.open(fh)
            # Converte já para RGBA (força a leitura) e aplica a rotação do EXIF.
            img = ImageOps.exif_transpose(img).convert("RGBA")
    except ERROS_IMAGEM:
        return False

    fundo = _fundo(img)
    for arquivo, lado in TAMANHOS.items():
        icone = _desenhar(img, lado, fundo)
        buf = BytesIO()
        icone.save(buf, format="PNG", optimize=True)
        _salvar(loja, arquivo, buf.getvalue())
    return True
