from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Cliente, FotoOS, HistoricoStatus, ItemChecklist, ItemOS, Lancamento, Loja, OrdemServico, Peca, Servico, TemaLoja, Usuario


@admin.register(Loja)
class LojaAdmin(admin.ModelAdmin):
    list_display = ["nome", "slug", "telefone", "documento", "criado_em"]
    search_fields = ["nome", "slug", "documento"]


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
