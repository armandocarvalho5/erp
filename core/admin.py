from django.contrib import admin

from .models import Empresa, Membro


@admin.register(Empresa)
class EmpresaAdmin(admin.ModelAdmin):
    list_display = ("nome", "cnpj", "ativa", "criada_em")
    search_fields = ("nome", "razao_social", "cnpj")


@admin.register(Membro)
class MembroAdmin(admin.ModelAdmin):
    list_display = ("usuario", "empresa", "perfil", "ativo")
    list_filter = ("perfil", "ativo")
    search_fields = ("usuario__username", "empresa__nome")
