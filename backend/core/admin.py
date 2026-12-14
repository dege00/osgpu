from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Cliente, FotoOS, HistoricoStatus, ItemChecklist, ItemOS, Lancamento, Loja, OrdemServico, Peca, Servico, TemaLoja, Usuario

AJUDA_LIMITES = "Limites em branco = vale o do plano; 0 = sem limite"


@admin.register(Loja)
class LojaAdmin(admin.ModelAdmin):
    list_display = ["nome", "slug", "plano", "limite_os_mes", "limite_usuarios", "telefone", "documento", "criado_em"]
    list_filter = ["plano"]
    search_fields = ["nome", "slug", "documento"]

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        # Texto de ajuda só no admin (no modelo, mudaria a migration).
        campo = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name in ("plano", "limite_os_mes", "limite_usuarios") and campo is not None:
            campo.help_text = AJUDA_LIMITES
        return campo


@admin.register(Usuario)
class UsuarioAdmin(BaseUserAdmin):
    list_display = ["username", "first_name", "loja", "cargo", "is_active"]
    list_filter = ["loja", "cargo", "is_active"]
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Assistência", {"fields": ("loja", "cargo", "telefone", "funcoes")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Assistência", {"fields": ("loja", "cargo", "telefone", "funcoes")}),
    )


for m in (Cliente, Peca, Servico, ItemChecklist, OrdemServico, ItemOS, FotoOS, Lancamento, HistoricoStatus, TemaLoja):
    admin.site.register(m)
