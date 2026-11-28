from django.contrib import admin

from .models import Categoria, ContaBancaria, Lancamento

admin.site.register(ContaBancaria)
admin.site.register(Categoria)
admin.site.register(Lancamento)
