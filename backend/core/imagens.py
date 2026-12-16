import base64
from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    register_heif_opener = None

MAX_IMAGEM_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 100_000_000  # recusa imagens gigantes antes de decodificar (evita estourar a memória)
ERROS_IMAGEM = (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError)
FORMATOS = {"JPEG", "PNG", "WEBP"}
EXTENSOES = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
MARCAS_HEIC = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"hevm", b"hevs", b"mif1", b"msf1"}


def parece_heic(arquivo):
    if not arquivo or not hasattr(arquivo, "seek"):
        return False
    final = (getattr(arquivo, "name", "") or "").lower()
    if final.endswith((".heic", ".heif")):
        return True
    try:
        arquivo.seek(0)
        cabecalho = arquivo.read(32)
    finally:
        arquivo.seek(0)
    return cabecalho[4:8] == b"ftyp" and cabecalho[8:12] in MARCAS_HEIC


def erro_imagem(arquivo):
    if parece_heic(arquivo):
        return "Formato HEIC/HEIF não suportado aqui. No iPhone, use Ajustes > Câmera > Formatos > Mais compatível, ou envie JPEG, PNG ou WebP."
    return "Envie uma imagem válida (JPEG, PNG ou WebP)."


def validar_imagem(arquivo):
    """Valida tamanho e se o conteúdo é realmente uma imagem suportada."""
    if not arquivo:
        raise ValidationError({"imagem": "Envie uma imagem."})
    if arquivo.size > MAX_IMAGEM_BYTES:
        raise ValidationError({"imagem": "A imagem deve ter no máximo 20 MB."})
    try:
        arquivo.seek(0)
        with Image.open(arquivo) as img:
            if img.width * img.height > MAX_PIXELS:
                raise ValidationError({"imagem": "A imagem tem resolução alta demais. Reduza-a e tente de novo."})
            img.verify()
    except ERROS_IMAGEM:
        raise ValidationError({"imagem": erro_imagem(arquivo)}) from None
    finally:
        arquivo.seek(0)


def reduzir_imagem(arquivo, max_largura=1600, qualidade=85):
    """Redimensiona a imagem para no máximo `max_largura` px de largura."""
    validar_imagem(arquivo)
    arquivo.seek(0)
    img = Image.open(arquivo)
    formato = (img.format or "JPEG").upper()
    if formato not in FORMATOS:
        formato = "JPEG"
    img = ImageOps.exif_transpose(img)  # aplica a rotação da câmera antes de salvar (o EXIF é descartado)
    if img.width > max_largura:
        altura = max(1, round(img.height * max_largura / img.width))
        img = img.resize((max_largura, altura), Image.LANCZOS)
    if formato == "JPEG" and img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    buf = BytesIO()
    salvar = {"format": formato}
    if formato in ("JPEG", "WEBP"):
        salvar.update(quality=qualidade, optimize=True)
    img.save(buf, **salvar)
    return ContentFile(buf.getvalue(), name=f"imagem{EXTENSOES.get(formato, '.jpg')}")


MAX_FOTO_VITRINE_BYTES = 8 * 1024 * 1024
MAX_FOTO_VITRINE_PIXELS = 40_000_000
LADO_FOTO_VITRINE = 800
TAMANHO_CAPA = (1600, 600)


def _webp_da_vitrine(arquivo, campo, nome, reduzir):
    """Confere o conteúdo e devolve um WebP sem metadados (GPS). `reduzir` devolve a imagem no tamanho e na rotação certos."""
    if not arquivo:
        raise ValidationError({campo: f"Envie uma {nome}."})
    if arquivo.size > MAX_FOTO_VITRINE_BYTES:
        raise ValidationError({campo: f"A {nome} deve ter no máximo 8 MB."})
    try:
        arquivo.seek(0)
        # `formats` limita os decodificadores: o que vale é o conteúdo, não a extensão.
        with Image.open(arquivo, formats=["JPEG", "PNG", "WEBP"]) as aberta:
            original = aberta
            if original.width * original.height > MAX_FOTO_VITRINE_PIXELS:
                raise ValidationError({campo: f"A {nome} deve ter no máximo 40 megapixels."})
            if original.mode == "P":  # paleta só reduz com serrilhado
                original = original.convert("RGBA" if "transparency" in original.info else "RGB")
            img = reduzir(original)
            transparente = "A" in img.getbands() or "transparency" in img.info
            img = img.convert("RGBA" if transparente else "RGB")
    except (*ERROS_IMAGEM, SyntaxError):  # o leitor de PNG usa SyntaxError para arquivo corrompido
        raise ValidationError({campo: "Formato HEIC não suportado: envie em JPG ou PNG." if parece_heic(arquivo)
                               else f"Envie uma {nome} válida (JPG, PNG ou WebP)."}) from None
    img.info = {}  # sem EXIF, XMP nem perfil de cor
    buf = BytesIO()
    img.save(buf, format="WEBP", quality=80)
    return ContentFile(buf.getvalue(), name=f"{campo}.webp")


def _reduzir_foto(original):
    # Reduz antes de girar: o limite é quadrado (dá o mesmo resultado) e gasta menos memória.
    original.thumbnail((LADO_FOTO_VITRINE, LADO_FOTO_VITRINE), Image.LANCZOS)
    return ImageOps.exif_transpose(original)


def _recortar_capa(original):
    """Corta no centro, na proporção de TAMANHO_CAPA, sem ampliar imagem pequena."""
    deitada = original.getexif().get(0x0112) in (5, 6, 7, 8)  # a câmera girou 90 graus: largura e altura trocadas
    largura, altura = TAMANHO_CAPA[::-1] if deitada else TAMANHO_CAPA
    escala = min(1, original.width / largura, original.height / altura)
    tamanho = max(1, round(largura * escala)), max(1, round(altura * escala))
    original.draft(None, tamanho)  # JPEG enorme já é aberto menor
    # Corta e reduz antes de girar (gasta menos memória); o corte é central, então dá o mesmo resultado.
    return ImageOps.exif_transpose(ImageOps.fit(original, tamanho, Image.LANCZOS))


def processar_foto_vitrine(arquivo):
    """Foto de produto: até 800 px."""
    return _webp_da_vitrine(arquivo, "foto", "foto", _reduzir_foto)


def processar_capa_vitrine(arquivo):
    """Banner do topo da vitrine: até 1600x600."""
    return _webp_da_vitrine(arquivo, "capa", "imagem", _recortar_capa)


def processar_assinatura(data_url):
    """Valida a assinatura em data URL e devolve PNG normalizado."""
    if not data_url or "base64," not in data_url:
        raise ValidationError({"assinatura": "Assinatura inválida."})
    bruto = data_url.split("base64,", 1)[1]
    try:
        conteudo = base64.b64decode(bruto, validate=False)
    except (ValueError, TypeError):
        raise ValidationError({"assinatura": "Assinatura inválida."}) from None
    if len(conteudo) > MAX_IMAGEM_BYTES:
        raise ValidationError({"assinatura": "A assinatura deve ter no máximo 20 MB."})
    try:
        with Image.open(BytesIO(conteudo)) as img:
            img.verify()
    except ERROS_IMAGEM:
        raise ValidationError({"assinatura": "Assinatura inválida."}) from None
    img = Image.open(BytesIO(conteudo)).convert("RGBA")
    if img.width > 1200:
        altura = max(1, round(img.height * 1200 / img.width))
        img = img.resize((1200, altura), Image.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return ContentFile(buf.getvalue(), name="assinatura.png")
