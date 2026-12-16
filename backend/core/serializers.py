import re

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from . import planos
from .fields import RelativeImageField
from .funcoes import validar_funcoes
from .imagens import MAX_IMAGEM_BYTES, erro_imagem, reduzir_imagem, validar_imagem
from .permissoes import ordens_visiveis
from .pwa import gerar_icones_pwa
from .models import (Cliente, FotoOS, HistoricoStatus, ItemChecklist, ItemOS, Lancamento, Loja, OrdemServico, Peca,
                     ProdutoVitrine, Servico, Usuario, Vitrine)


class ImagemLimitada(RelativeImageField):
    """Checa o tamanho antes de tentar decodificar a imagem."""

    def to_internal_value(self, data):
        if getattr(data, "size", 0) > MAX_IMAGEM_BYTES:
            raise serializers.ValidationError("A imagem deve ter no máximo 20 MB.")
        try:
            return super().to_internal_value(data)
        except (serializers.ValidationError, DjangoValidationError):
            raise serializers.ValidationError(erro_imagem(data)) from None


class OcultaCustos:
    """Remove os campos de custo/lucro (leitura e escrita) de quem não tem a função "custos.ver".

    Sem request no contexto também oculta: o padrão é não expor.
    """
    campos_custo = ()

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated and user.pode("custos.ver")):
            for campo in self.campos_custo:
                fields.pop(campo, None)
        return fields


class LojaSerializer(serializers.ModelSerializer):
    logo = ImagemLimitada(required=False, allow_null=True)
    slug = serializers.ReadOnlyField()
    tema = serializers.SerializerMethodField()
    # Plano: só leitura. O lojista não muda o próprio plano nem os limites (PATCH /auth/eu/ ignora).
    plano = serializers.ReadOnlyField()
    plano_rotulo = serializers.SerializerMethodField()
    recursos = serializers.SerializerMethodField()
    uso_os = serializers.SerializerMethodField()
    nome_alterado = serializers.ReadOnlyField()

    class Meta:
        model = Loja
        fields = ["id", "nome", "telefone", "documento", "endereco", "termo_garantia", "logo", "slug", "tema",
                  "plano", "plano_rotulo", "recursos", "uso_os", "nome_alterado"]

    def get_plano_rotulo(self, loja):
        return planos.rotulo_do_plano(loja)

    def get_recursos(self, loja):
        return planos.recursos_do_plano(loja)

    def get_uso_os(self, loja):
        return planos.uso_os(loja)

    def get_tema(self, loja):
        tema = getattr(loja, "tema", None)
        if not tema:
            return None
        return {"cor_menu": tema.cor_menu, "cor_destaque": tema.cor_destaque}

    def validate_logo(self, arquivo):
        validar_imagem(arquivo)
        return arquivo

    def _processar_logo(self, validated_data):
        if validated_data.get("logo"):
            validated_data["logo"] = reduzir_imagem(validated_data["logo"], max_largura=600)
        return validated_data

    def create(self, validated_data):
        nova_logo = bool(validated_data.get("logo"))
        loja = super().create(self._processar_logo(validated_data))
        if nova_logo:  # logo nova = ícones do PWA regenerados
            gerar_icones_pwa(loja)
        return loja

    def update(self, instance, validated_data):
        nova_logo = bool(validated_data.get("logo"))
        validated_data = self._processar_logo(validated_data)
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        # Grava só os campos enviados (todos editáveis pelo lojista): nunca regrava plano nem
        # limites com um valor antigo em memória, se eles mudarem no banco durante a requisição.
        if validated_data:
            instance.save(update_fields=list(validated_data))
        loja = instance
        if nova_logo:  # trocar a logo substitui os arquivos em /media/pwa/<id>/
            gerar_icones_pwa(loja)
        return loja


class UsuarioSerializer(serializers.ModelSerializer):
    loja = LojaSerializer(read_only=True)
    senha = serializers.CharField(write_only=True, required=False, min_length=6)
    funcoes = serializers.JSONField(required=False)
    permissoes = serializers.ListField(source="funcoes_efetivas", read_only=True)
    bloqueado_por_senha = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = ["id", "username", "first_name", "email", "cargo", "telefone", "loja", "senha", "is_active",
                  "funcoes", "permissoes", "bloqueado_por_senha"]

    def get_bloqueado_por_senha(self, u):
        from .tentativas import LIMITE
        return not u.is_active and u.login_falhas >= LIMITE

    def validate_funcoes(self, valor):
        try:
            return validar_funcoes(valor)
        except ValueError as e:
            raise serializers.ValidationError(str(e)) from None

    def validate(self, data):
        request = self.context.get("request")
        if self.instance and request and self.instance.pk == request.user.pk:
            if data.get("is_active") is False:
                raise serializers.ValidationError({"is_active": "Você não pode desativar o próprio usuário."})
            if data.get("cargo") and data["cargo"] != Usuario.Cargo.ADMIN:
                raise serializers.ValidationError({"cargo": "Você não pode remover seu próprio acesso de administrador."})
        senha = data.get("senha")
        if senha:
            validate_password(senha, self.instance)
        return data

    def create(self, data):
        senha = data.pop("senha", None)
        if not senha:
            raise serializers.ValidationError({"senha": "Informe uma senha inicial."})
        u = Usuario(**data)
        u.set_password(senha)
        u.save()
        return u

    def update(self, instance, data):
        senha = data.pop("senha", None)
        u = super().update(instance, data)
        if senha:
            u.set_password(senha)
            u.save(update_fields=["password"])
        return u


class ClienteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cliente
        fields = ["id", "nome", "telefone", "email", "documento", "observacoes", "criado_em"]


class PecaSerializer(OcultaCustos, serializers.ModelSerializer):
    campos_custo = ("custo",)
    estoque_baixo = serializers.SerializerMethodField()

    class Meta:
        model = Peca
        fields = ["id", "nome", "sku", "custo", "preco", "quantidade", "minimo", "estoque_baixo"]

    def get_estoque_baixo(self, o):
        return o.quantidade <= o.minimo


class ItemChecklistSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemChecklist
        fields = ["id", "categoria", "nome", "ordem"]
        extra_kwargs = {"ordem": {"read_only": True}}

    def validate_nome(self, valor):
        nome = valor.strip()
        if not nome:
            raise serializers.ValidationError("Informe o nome do item.")
        if len(nome) > 80:
            raise serializers.ValidationError("O nome pode ter no máximo 80 caracteres.")
        request = self.context.get("request")
        loja_id = request.user.loja_id if request else None
        categoria = self.initial_data.get("categoria") or getattr(self.instance, "categoria", None)
        if loja_id and categoria:
            iguais = ItemChecklist.objects.filter(loja_id=loja_id, categoria=categoria, nome__iexact=nome)
            if self.instance:
                iguais = iguais.exclude(pk=self.instance.pk)
            if iguais.exists():
                raise serializers.ValidationError("Já existe um item com esse nome.")
        return nome

    def validate(self, data):
        if self.instance:
            return data
        request = self.context.get("request")
        categoria = data.get("categoria")
        if request and categoria and ItemChecklist.objects.filter(loja_id=request.user.loja_id, categoria=categoria).count() >= 40:
            raise serializers.ValidationError("Limite de 40 itens por categoria.")
        return data


class ServicoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Servico
        fields = ["id", "nome", "preco", "ativo"]

    def validate_nome(self, valor):
        nome = valor.strip()
        if not nome:
            raise serializers.ValidationError("Informe o nome do serviço.")
        request = self.context.get("request")
        if request and request.user.loja_id:
            iguais = Servico.objects.filter(loja_id=request.user.loja_id, nome__iexact=nome)
            if self.instance:
                iguais = iguais.exclude(pk=self.instance.pk)
            if iguais.exists():
                raise serializers.ValidationError("Já existe um serviço com esse nome nesta loja.")
        return nome


class VitrineSerializer(serializers.ModelSerializer):
    capa = RelativeImageField(read_only=True)  # a capa tem rota própria (valida e converte)

    class Meta:
        model = Vitrine
        fields = ["publicada", "whatsapp", "saudacao", "sobre", "cor_topo", "capa", "logo_fundo_branco"]


class ProdutoVitrineSerializer(serializers.ModelSerializer):
    foto = RelativeImageField(read_only=True)  # a foto tem rota própria (valida e converte)

    class Meta:
        model = ProdutoVitrine
        fields = ["id", "nome", "descricao", "preco", "categoria", "foto", "mensagem", "mostrar", "esgotado",
                  "destaque", "criado_em", "atualizado_em"]


class ServicoVitrineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Servico
        fields = ["id", "nome", "preco", "na_vitrine"]
        read_only_fields = fields


class ItemOSSerializer(OcultaCustos, serializers.ModelSerializer):
    campos_custo = ("custo_unitario",)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = ItemOS
        fields = ["id", "os", "tipo", "peca", "servico", "descricao", "quantidade", "valor_unitario", "custo_unitario", "subtotal"]
        extra_kwargs = {"descricao": {"required": False}, "valor_unitario": {"required": False},
                        "custo_unitario": {"required": False}, "quantidade": {"min_value": 1}}

    def validate(self, d):
        request = self.context["request"]
        loja = request.user.loja
        os_ = d.get("os") or getattr(self.instance, "os", None)
        if not os_ or not ordens_visiveis(request.user).filter(pk=os_.pk).exists():
            raise serializers.ValidationError("OS inválida.")
        tipo = d.get("tipo") or getattr(self.instance, "tipo", None)
        peca = d.get("peca") or getattr(self.instance, "peca", None)
        servico = d.get("servico") or getattr(self.instance, "servico", None)
        if tipo == ItemOS.Tipo.PECA and not peca:
            # Peça avulsa (sem vínculo com o estoque): vale em todos os planos, não dá baixa nem
            # devolve estoque. Precisa de descrição e de preço, que não vêm de uma peça cadastrada.
            valor = d.get("valor_unitario", getattr(self.instance, "valor_unitario", None))
            if valor is None or valor <= 0:
                raise serializers.ValidationError({"valor_unitario": "Informe o valor da peça avulsa."})
        if peca:
            if peca.loja_id != loja.id:
                raise serializers.ValidationError("Peça inválida.")
            planos.exigir_recurso(loja, "estoque")  # peça do estoque dá baixa: exige o recurso (403 code=plano)
            d.setdefault("descricao", peca.nome)
            if not self.instance:
                d.setdefault("valor_unitario", peca.preco)
                d.setdefault("custo_unitario", peca.custo)
        if servico:
            if tipo != ItemOS.Tipo.SERVICO:
                raise serializers.ValidationError({"servico": "Serviço só pode ser usado no tipo serviço."})
            if servico.loja_id != loja.id or not servico.ativo:
                raise serializers.ValidationError("Serviço inválido.")
            d.setdefault("descricao", servico.nome)
            if not self.instance:
                d.setdefault("valor_unitario", servico.preco)
        if not (d.get("descricao") or getattr(self.instance, "descricao", None)):
            raise serializers.ValidationError({"descricao": "Informe a descrição."})
        return d


class FotoSerializer(serializers.ModelSerializer):
    imagem = ImagemLimitada()
    tipo_label = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = FotoOS
        fields = ["id", "os", "imagem", "legenda", "visivel_cliente", "tipo", "tipo_label", "criado_em"]

    def validate_imagem(self, arquivo):
        validar_imagem(arquivo)
        return arquivo

    def create(self, validated_data):
        validated_data["imagem"] = reduzir_imagem(validated_data["imagem"], max_largura=1600)
        return super().create(validated_data)


class HistoricoSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = HistoricoStatus
        fields = ["status", "status_label", "criado_em"]


class OSSerializer(OcultaCustos, serializers.ModelSerializer):
    campos_custo = ("custo", "lucro")
    cliente_nome = serializers.CharField(source="cliente.nome", read_only=True)
    cliente_telefone = serializers.CharField(source="cliente.telefone", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    assinatura = RelativeImageField(read_only=True)
    itens = ItemOSSerializer(many=True, read_only=True)
    fotos = FotoSerializer(many=True, read_only=True)
    historico = HistoricoSerializer(many=True, read_only=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    custo = serializers.SerializerMethodField()
    lucro = serializers.SerializerMethodField()
    pago = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    checklist_itens = serializers.JSONField(required=False)
    observacao_entrada = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    class Meta:
        model = OrdemServico
        fields = ["id", "numero", "cliente", "cliente_nome", "cliente_telefone", "tecnico", "categoria", "tipo_aparelho",
                  "marca", "modelo", "numero_serie", "imei", "senha_aparelho", "acessorios", "defeito", "laudo",
                  "checklist", "checklist_itens", "observacao_entrada", "status",
                  "status_label", "token", "assinatura", "desconto", "garantia_dias", "previsao_entrega",
                  "criado_em", "atualizado_em", "entregue_em", "itens", "fotos", "historico", "subtotal", "total",
                  "custo", "lucro", "pago"]
        read_only_fields = ["numero", "token", "assinatura", "entregue_em"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            fields["tecnico"].queryset = Usuario.objects.filter(loja_id=request.user.loja_id)
        return fields

    def get_custo(self, o):
        return o.custo

    def get_lucro(self, o):
        return o.lucro

    def validate_cliente(self, c):
        if c.loja_id != self.context["request"].user.loja_id:
            raise serializers.ValidationError("Cliente inválido.")
        return c

    def validate_checklist_itens(self, valor):
        if self.instance:
            return self.instance.checklist_itens
        if not isinstance(valor, list):
            raise serializers.ValidationError("Checklist inválido: envie uma lista de itens.")
        if len(valor) > 60:
            raise serializers.ValidationError("O checklist pode ter no máximo 60 itens respondidos.")
        limpos = []
        for item in valor:
            if not isinstance(item, dict):
                raise serializers.ValidationError("Cada item do checklist deve ter nome e resposta.")
            if set(item) - {"nome", "resposta"}:
                raise serializers.ValidationError("Formato inválido no checklist: use apenas nome e resposta.")
            nome, resposta = item.get("nome"), item.get("resposta")
            if not isinstance(nome, str):
                raise serializers.ValidationError("Nome do item inválido.")
            nome = nome.strip()
            if not nome or len(nome) > 80:
                raise serializers.ValidationError("Nome do item deve ter de 1 a 80 caracteres.")
            if resposta not in ("sim", "nao"):
                raise serializers.ValidationError("Resposta inválida: use sim ou nao.")
            limpos.append({"nome": nome, "resposta": resposta})
        return limpos

    def validate_observacao_entrada(self, valor):
        if self.instance:
            return self.instance.observacao_entrada
        if not isinstance(valor, str):
            raise serializers.ValidationError("Observações inválidas.")
        if len(valor.strip()) > 2000:
            raise serializers.ValidationError("As observações podem ter no máximo 2000 caracteres.")
        return valor.strip()

    def validate(self, data):
        if self.instance:
            data.pop("checklist_itens", None)
            data.pop("observacao_entrada", None)
        categoria = data.get(
            "categoria", getattr(self.instance, "categoria", OrdemServico.Categoria.OUTRO)
        )
        if categoria == OrdemServico.Categoria.CELULAR:
            data["tipo_aparelho"] = "Celular"
            imei = (data.get("imei", getattr(self.instance, "imei", "")) or "").strip()
            if imei and not re.fullmatch(r"\d{14,17}", imei):
                raise serializers.ValidationError({"imei": "O IMEI deve ter de 14 a 17 dígitos."})
            data["imei"] = imei
        else:
            descricao = (
                data.get("tipo_aparelho", getattr(self.instance, "tipo_aparelho", "")) or ""
            ).strip()
            if not descricao:
                raise serializers.ValidationError(
                    {"tipo_aparelho": "Informe o que é o aparelho."}
                )
            data["tipo_aparelho"] = descricao
            data["imei"] = ""
        return data

    def validate_status(self, s):
        return s


class OSListaSerializer(serializers.ModelSerializer):
    """Versão enxuta para a listagem (sem fotos, histórico e itens aninhados)."""
    cliente_nome = serializers.CharField(source="cliente.nome", read_only=True)
    cliente_telefone = serializers.CharField(source="cliente.telefone", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    pago = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = OrdemServico
        fields = ["id", "numero", "cliente", "cliente_nome", "cliente_telefone", "categoria", "tipo_aparelho", "marca",
                  "modelo", "defeito", "status", "status_label", "previsao_entrega", "criado_em", "total", "pago"]


class LancamentoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lancamento
        fields = ["id", "tipo", "descricao", "valor", "forma", "os", "data"]

    def validate_os(self, os_):
        request = self.context.get("request")
        if os_ and request and os_.loja_id != request.user.loja_id:
            raise serializers.ValidationError("OS inválida.")
        return os_
