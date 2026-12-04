from django.contrib import admin

from .models import ItemVenda, Venda


class ItemInline(admin.TabularInline):
    model = ItemVenda
    extra = 0


@admin.register(Venda)
class VendaAdmin(admin.ModelAdmin):
    list_display = ("numero", "pessoa", "data", "status", "empresa")
    list_filter = ("status",)
    inlines = [ItemInline]
