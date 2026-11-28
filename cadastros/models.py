from django.db import models
from django.db.models import Q

from core.models import ModeloDaEmpresa


class Pessoa(ModeloDaEmpresa):
    CLIENTE = "cliente"
    FORNECEDOR = "fornecedor"
    AMBOS = "ambos"
    TIPOS = [(CLIENTE, "Cliente"), (FORNECEDOR, "Fornecedor"), (AMBOS, "Cliente e fornecedor")]

    nome = models.CharField("nome / razão social", max_length=150)
    tipo = models.CharField(max_length=10, choices=TIPOS, default=CLIENTE)
    documento = models.CharField("CPF / CNPJ", max_length=14, blank=True)
    email = models.EmailField(blank=True)
    telefone = models.CharField(max_length=20, blank=True)
    observacoes = models.TextField("observações", blank=True)
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "cliente / fornecedor"
        verbose_name_plural = "clientes e fornecedores"
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "documento"],
                condition=~Q(documento=""),
                name="pessoa_documento_unico_por_empresa",
            ),
        ]

    def __str__(self):
        return self.nome

    @property
    def aceita_receita(self):
        return self.tipo in (self.CLIENTE, self.AMBOS)

    @property
    def aceita_despesa(self):
        return self.tipo in (self.FORNECEDOR, self.AMBOS)

    @property
    def documento_formatado(self):
        d = self.documento
        if len(d) == 11:
            return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
        if len(d) == 14:
            return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
        return d
