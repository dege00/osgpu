import os
import re
import secrets
import uuid
from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models, transaction
from django.db.models import Max
from django.db.models.functions import Lower
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import ValidationError

from . import planos
from .imagens import reduzir_imagem


def gerar_token():
    return secrets.token_urlsafe(8)


def _extensao_segura(filename, padrao=".jpg"):
    ext = os.path.splitext(filename or "")[1].lower()
    return ext if ext in {".jpg", ".jpeg", ".png", ".webp"} else padrao


def caminho_foto(instance, filename):
    """Nome aleatório: dificulta a enumeração de fotos de outras lojas."""
    return f"fotos/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{_extensao_segura(filename)}"


def caminho_assinatura(instance, filename):
    return f"assinaturas/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.png"


def caminho_tema(instance, filename):
    return f"tema/{uuid.uuid4().hex}{_extensao_segura(filename)}"


def caminho_tema_video(instance, filename):  # só a migração 0007 usa (o vídeo de login saiu do tema)
    extensao = os.path.splitext(filename or "")[1].lower()
    return f"tema/{uuid.uuid4().hex}{extensao if extensao in {'.mp4', '.webm', '.ogv'} else '.mp4'}"


def caminho_logo(instance, filename):
    return f"logos/{uuid.uuid4().hex}{_extensao_segura(filename)}"


def caminho_login_imagem(instance, filename):
    return f"tema_loja/imagem/{uuid.uuid4().hex}{_extensao_segura(filename)}"


def caminho_login_video(instance, filename):
    extensao = os.path.splitext(filename or "")[1].lower()
    return f"tema_loja/video/{uuid.uuid4().hex}{extensao if extensao in {'.mp4', '.webm', '.ogv'} else '.mp4'}"


def caminho_foto_vitrine(instance, filename):
    """Foto de produto ou capa: sempre WebP (core/imagens.py), com nome novo a cada envio.

    A pasta é um código fixo da loja, e não o id dela: o endereço aparece na página pública.
    """
    pasta = salted_hmac("core.vitrine.pasta", str(instance.loja_id)).hexdigest()[:16]
    return f"vitrine/{pasta}/{uuid.uuid4().hex}.webp"


class Loja(models.Model):
    """Cada assistência técnica = 1 loja (multiempresa / SaaS)."""
    nome = models.CharField(max_length=120)
    # Apelido usado no endereço próprio da loja (ex.: /arthurgpu). Vazio = sem endereço próprio.
    slug = models.CharField(max_length=40, unique=True, null=True, blank=True)
    telefone = models.CharField(max_length=20, blank=True)
    documento = models.CharField("CNPJ/CPF", max_length=20, blank=True)
    endereco = models.CharField(max_length=200, blank=True)
    # Loja nova nasce sem termo (a loja escreve o seu); as que já existiam mantêm o texto gravado.
    termo_garantia = models.TextField(blank=True, default="")
    checklist_padrao_criado = models.BooleanField(default=False)
    logo = models.ImageField(upload_to=caminho_logo, blank=True, null=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    # Plano contratado (core/planos.py). Lojas criadas antes dos planos foram para "completo".
    plano = models.CharField(max_length=12, choices=planos.ESCOLHAS, default=planos.PLANO_PADRAO)
    # Exceções ao limite do plano: vazio = vale o do plano; 0 = sem limite; N = limite N.
    limite_os_mes = models.PositiveIntegerField("Limite de OS por mês", null=True, blank=True)
    limite_usuarios = models.PositiveIntegerField("Limite de usuários", null=True, blank=True)
    # Plano básico: o lojista pode trocar o nome da loja uma única vez (o admin do Django pode desmarcar).
    nome_alterado = models.BooleanField("Nome já alterado pelo lojista (plano básico)", default=False)

    def clean(self):
        from django.core.exceptions import ValidationError as DjangoValidationError

        from .apelidos import erro_apelido
        erro = erro_apelido(self.slug, ignorar_pk=self.pk)
        if erro:
            raise DjangoValidationError({"slug": erro})

    def save(self, *args, **kwargs):
        # "" colidiria com o índice único; nenhum apelido deve ser guardado como texto vazio.
        if self.slug == "":
            self.slug = None
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome


class TemaLoja(models.Model):
    """Identidade visual opcional de uma loja (login e cores). Sem ele, vale o tema global."""
    loja = models.OneToOneField(Loja, on_delete=models.CASCADE, related_name="tema")
    cor_menu = models.CharField(max_length=7, blank=True, default="")
    cor_destaque = models.CharField(max_length=7, blank=True, default="")
    login_imagem = models.ImageField(upload_to=caminho_login_imagem, blank=True, null=True)
    login_video = models.FileField(upload_to=caminho_login_video, blank=True, null=True)

    def __str__(self):
        return f"Tema de {self.loja}"


class Usuario(AbstractUser):
    class Cargo(models.TextChoices):
        ADMIN = "admin", "Administrador"
        ATENDENTE = "atendente", "Atendente"
        TECNICO = "tecnico", "Técnico"

    loja = models.ForeignKey(Loja, null=True, blank=True, on_delete=models.CASCADE, related_name="usuarios")
    cargo = models.CharField(max_length=12, choices=Cargo.choices, default=Cargo.ADMIN)
    telefone = models.CharField(max_length=20, blank=True)
    # Funções liberadas para o usuário (chaves de core/funcoes.py). O cargo é só um rótulo,
    # exceto "admin", que tem todas as funções e é o único que gerencia usuários.
    funcoes = models.JSONField(default=list, blank=True)
    # Senha errada no login (core/tentativas.py): erros seguidos e até quando precisa esperar.
    login_falhas = models.PositiveSmallIntegerField(default=0)
    login_bloqueado_ate = models.DateTimeField(null=True, blank=True)

    @property
    def eh_admin(self):
        return self.cargo == self.Cargo.ADMIN or self.is_superuser

    @property
    def funcoes_efetivas(self):
        # Funções marcadas (admin = todas) que também valem no plano da loja (core/planos.py).
        from .funcoes import TODAS
        marcadas = set(TODAS) if self.eh_admin else set(self.funcoes or [])
        return [f for f in TODAS if f in marcadas and planos.funcao_no_plano(self.loja, f)]

    def pode(self, funcao):
        marcada = self.eh_admin or funcao in (self.funcoes or [])
        return marcada and planos.funcao_no_plano(self.loja, funcao)


class PorLoja(models.Model):
    loja = models.ForeignKey(Loja, on_delete=models.CASCADE, related_name="+")

    class Meta:
        abstract = True


class Cliente(PorLoja):
    nome = models.CharField(max_length=120)
    telefone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    documento = models.CharField("CPF/CNPJ", max_length=20, blank=True)
    observacoes = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Peca(PorLoja):
    nome = models.CharField(max_length=120)
    sku = models.CharField("Código / código de barras", max_length=60, blank=True)
    custo = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    preco = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    quantidade = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    minimo = models.IntegerField("Estoque mínimo", default=1, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Servico(PorLoja):
    nome = models.CharField(max_length=120)
    preco = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    ativo = models.BooleanField(default=True)
    na_vitrine = models.BooleanField("Aparece na vitrine", default=False)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Vitrine(models.Model):
    """Catálogo público da loja. Criada no primeiro PATCH; sem ela valem os padrões abaixo."""
    loja = models.OneToOneField(Loja, on_delete=models.CASCADE, related_name="vitrine")
    publicada = models.BooleanField(default=False)
    whatsapp = models.CharField(max_length=20, blank=True, default="")  # vazio = telefone da loja
    saudacao = models.CharField(max_length=150, blank=True, default="")
    sobre = models.CharField("Sobre (endereço, horário)", max_length=300, blank=True, default="")
    # Aparência do topo: só o plano Completo edita (core/vitrine_views.py), mas o que foi gravado continua valendo.
    cor_topo = models.CharField(max_length=7, blank=True, default="", validators=[
        RegexValidator(r"^#[0-9A-Fa-f]{6}\Z", "Cor inválida. Use o formato #RRGGBB.")])  # vazio = cor do tema
    capa = models.ImageField(upload_to=caminho_foto_vitrine, blank=True, null=True)
    logo_fundo_branco = models.BooleanField("Fundo branco atrás da logo", default=False)

    def __str__(self):
        return f"Vitrine de {self.loja}"


class ProdutoVitrine(PorLoja):
    """Produto anunciado na vitrine. Não tem ligação com o estoque (Peca)."""
    nome = models.CharField(max_length=80)
    descricao = models.CharField(max_length=300, blank=True, default="")
    # Vazio = "Consulte".
    preco = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                validators=[MinValueValidator(0)])
    categoria = models.CharField(max_length=40, blank=True, default="")
    foto = models.ImageField(upload_to=caminho_foto_vitrine, blank=True, null=True)
    mensagem = models.CharField("Mensagem do WhatsApp", max_length=300, blank=True, default="")
    mostrar = models.BooleanField(default=True)
    esgotado = models.BooleanField(default=False)
    destaque = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-destaque", "categoria", "nome", "id"]

    def __str__(self):
        return self.nome


def apagar_arquivo_apos_commit(arquivo):
    """Apaga o arquivo só se a transação for gravada (um erro não deixa o banco sem a foto)."""
    if arquivo:
        storage, nome = arquivo.storage, arquivo.name
        transaction.on_commit(lambda: storage.delete(nome), robust=True)


@receiver(post_delete, sender=ProdutoVitrine)
def apagar_foto_do_produto(sender, instance, **kwargs):
    # Sinal, e não delete(): vale também na exclusão em lote e em cascata (excluir a loja).
    apagar_arquivo_apos_commit(instance.foto)


@receiver(post_delete, sender=Vitrine)
def apagar_capa_da_vitrine(sender, instance, **kwargs):
    apagar_arquivo_apos_commit(instance.capa)


class OrdemServico(PorLoja):
    class Status(models.TextChoices):
        ORCAMENTO = "orcamento", "Orçamento"
        EM_ANALISE = "em_analise", "Em análise"
        AGUARDANDO_PECA = "aguardando_peca", "Aguardando peça"
        EM_SERVICO = "em_servico", "Em serviço"
        FINALIZADO = "finalizado", "Finalizado"
        PAGO = "pago", "Pago"
        CANCELADO = "cancelado", "Cancelado"

    class Categoria(models.TextChoices):
        CELULAR = "celular", "Celular"
        OUTRO = "outro", "Outro"

    numero = models.PositiveIntegerField(editable=False)
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name="ordens")
    tecnico = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    categoria = models.CharField(max_length=10, choices=Categoria.choices, default=Categoria.OUTRO)
    tipo_aparelho = models.CharField(max_length=40, default="")
    marca = models.CharField(max_length=60, blank=True)
    modelo = models.CharField(max_length=60, blank=True)
    numero_serie = models.CharField("Nº de série", max_length=40, blank=True)
    imei = models.CharField("IMEI", max_length=40, blank=True)
    senha_aparelho = models.CharField(max_length=60, blank=True)
    acessorios = models.CharField(max_length=200, blank=True)
    defeito = models.TextField("Defeito relatado")
    laudo = models.TextField("Laudo técnico", blank=True)
    checklist = models.TextField("Estado do aparelho na entrada / checklist", blank=True)
    checklist_itens = models.JSONField("Respostas do checklist na entrada", default=list, blank=True)
    observacao_entrada = models.TextField("Observações da entrada", blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.EM_ANALISE)
    token = models.CharField(max_length=16, default=gerar_token, unique=True, editable=False)
    assinatura = models.ImageField(upload_to=caminho_assinatura, blank=True, null=True)
    desconto = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    garantia_dias = models.PositiveIntegerField(default=90)
    previsao_entrega = models.DateField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    entregue_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-criado_em"]
        unique_together = [("loja", "numero")]

    def save(self, *args, **kwargs):
        if self._state.adding:
            with transaction.atomic():
                Loja.objects.select_for_update().get(pk=self.loja_id)  # serializa a numeração e o contador por loja
                if not self.numero:
                    ultimo = OrdemServico.objects.filter(loja=self.loja).aggregate(m=Max("numero"))["m"] or 0
                    self.numero = ultimo + 1
                planos.registrar_os_criada(self.loja_id)  # se a criação falhar, volta junto
                super().save(*args, **kwargs)
                HistoricoStatus.objects.create(os=self, status=self.status)
            return
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        # Apagar não libera vaga: se o mês ainda não tem contador, ele nasce antes de a OS sumir.
        # Sem travar a loja: a linha única por loja+mês já resolve criações simultâneas do contador.
        with transaction.atomic():
            planos.iniciar_contador_os(self.loja_id)
            return super().delete(*args, **kwargs)

    def mudar_status(self, novo):
        if novo == self.status:
            return
        self.status = novo
        if novo == self.Status.PAGO and not self.entregue_em:
            self.entregue_em = timezone.now()
        self.save()
        HistoricoStatus.objects.create(os=self, status=novo)

    @property
    def subtotal(self):
        return sum((i.subtotal for i in self.itens.all()), Decimal("0"))

    @property
    def total(self):
        return max(self.subtotal - self.desconto, Decimal("0"))

    @property
    def custo(self):
        return sum((i.custo_unitario * i.quantidade for i in self.itens.all()), Decimal("0"))

    @property
    def lucro(self):
        return self.total - self.custo

    @property
    def pago(self):
        return sum((p.valor for p in self.lancamentos.all() if p.tipo == "entrada"), Decimal("0"))

    def __str__(self):
        return f"OS #{self.numero} - {self.cliente}"


class UsoMensalOS(PorLoja):
    """Quantas OS a loja criou em cada mês (fuso da loja). Só aumenta; usado no limite do plano (core/planos.py)."""
    ano = models.PositiveSmallIntegerField()
    mes = models.PositiveSmallIntegerField()
    criadas = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["loja", "ano", "mes"], name="uniq_uso_os_loja_mes"),
        ]

    def __str__(self):
        return f"{self.loja}: {self.criadas} OS em {self.mes:02d}/{self.ano}"


class ItemChecklist(PorLoja):
    categoria = models.CharField(max_length=10, choices=OrdemServico.Categoria.choices)
    nome = models.CharField(max_length=80)
    ordem = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordem", "id"]
        constraints = [
            models.UniqueConstraint(Lower("nome"), "loja", "categoria", name="uniq_checklist_loja_cat_nome"),
        ]

    def __str__(self):
        return self.nome


class HistoricoStatus(models.Model):
    os = models.ForeignKey(OrdemServico, on_delete=models.CASCADE, related_name="historico")
    status = models.CharField(max_length=20, choices=OrdemServico.Status.choices)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["criado_em"]


class ItemOS(models.Model):
    class Tipo(models.TextChoices):
        PECA = "peca", "Peça"
        SERVICO = "servico", "Serviço"

    os = models.ForeignKey(OrdemServico, on_delete=models.CASCADE, related_name="itens")
    tipo = models.CharField(max_length=8, choices=Tipo.choices, default=Tipo.SERVICO)
    peca = models.ForeignKey(Peca, null=True, blank=True, on_delete=models.SET_NULL)
    servico = models.ForeignKey(Servico, null=True, blank=True, on_delete=models.SET_NULL)
    descricao = models.CharField(max_length=160)
    quantidade = models.PositiveIntegerField(default=1)
    valor_unitario = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    custo_unitario = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])

    @property
    def subtotal(self):
        return self.valor_unitario * self.quantidade


class FotoOS(models.Model):
    class Tipo(models.TextChoices):
        ENTRADA = "entrada", "Entrada"
        SERVICO = "servico", "Serviço"

    os = models.ForeignKey(OrdemServico, on_delete=models.CASCADE, related_name="fotos")
    imagem = models.ImageField(upload_to=caminho_foto)
    legenda = models.CharField(max_length=120, blank=True)
    visivel_cliente = models.BooleanField(default=False)
    tipo = models.CharField(max_length=8, choices=Tipo.choices, default=Tipo.ENTRADA)
    criado_em = models.DateTimeField(auto_now_add=True)


class Lancamento(PorLoja):
    class Tipo(models.TextChoices):
        ENTRADA = "entrada", "Entrada"
        SAIDA = "saida", "Saída"

    tipo = models.CharField(max_length=8, choices=Tipo.choices)
    descricao = models.CharField(max_length=160)
    valor = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    forma = models.CharField(max_length=20, blank=True, default="dinheiro")
    os = models.ForeignKey(OrdemServico, null=True, blank=True, on_delete=models.SET_NULL, related_name="lancamentos")
    data = models.DateField(default=timezone.localdate)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-data", "-criado_em"]


class Tema(models.Model):
    """Configuração visual global do sistema (singleton)."""

    logo = models.ImageField(upload_to=caminho_tema, blank=True, null=True)
    cor_menu = models.CharField(max_length=7, default="#13201C")
    cor_destaque = models.CharField(max_length=7, default="#1F6F54")

    _COR_RE = None

    @classmethod
    def _cor_re(cls):
        if cls._COR_RE is None:
            cls._COR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
        return cls._COR_RE

    @classmethod
    def carregar(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def para_dict(self, request=None):
        def midia(f):
            if not f:
                return ""
            try:
                url = f.url
            except Exception:
                return ""
            if isinstance(url, str) and url.startswith("/media/"):
                return url
            return ""

        return {
            "logo": midia(self.logo),
            "cor_menu": self.cor_menu,
            "cor_destaque": self.cor_destaque,
        }

    def aplicar(self, data, files):
        erros = {}
        self._arquivos_antigos = []
        for campo in ("cor_menu", "cor_destaque"):
            if campo in data:
                valor = data.get(campo)
                if not self._cor_re().match(str(valor or "")):
                    erros[campo] = "Cor inválida."
                else:
                    setattr(self, campo, valor)

        if str(data.get("remover_logo", "")).strip() in {"1", "true", "True"}:
            if self.logo:
                self._arquivos_antigos.append(self.logo)
            self.logo = None

        arq = files.get("logo")
        if arq:
            if getattr(arq, "size", 0) > 2 * 1024 * 1024:
                erros["logo"] = "Arquivo grande demais."
            else:
                try:
                    arq = reduzir_imagem(arq, max_largura=1200)
                except ValidationError as exc:
                    detalhe = exc.detail.get("imagem") if isinstance(exc.detail, dict) else None
                    erros["logo"] = str(detalhe[0]) if detalhe else "Imagem inválida."
                else:
                    if self.logo:
                        self._arquivos_antigos.append(self.logo)
                    self.logo = arq

        return erros

    def salvar_com_arquivos(self):
        """Salva antes de apagar os arquivos antigos: um erro nunca deixa o banco apontando para arquivos inexistentes."""
        self.save()
        for arq in getattr(self, "_arquivos_antigos", []):
            try:
                arq.delete(save=False)
            except Exception:
                pass
        self._arquivos_antigos = []

    def restaurar_padrao(self):
        self._arquivos_antigos = []
        if self.logo:
            self._arquivos_antigos.append(self.logo)
        self.logo = None
        self.cor_menu = "#13201C"
        self.cor_destaque = "#1F6F54"
