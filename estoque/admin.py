from django.contrib import admin

from .models import MovimentoEstoque, Produto

admin.site.register(Produto)
admin.site.register(MovimentoEstoque)
