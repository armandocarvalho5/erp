from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q, Sum, Value
from django.db.models.functions import Coalesce

from core.models import ModeloDaEmpresa

ENTRADA = "entrada"
SAIDA = "saida"
TIPOS_MOVIMENTO = [(ENTRADA, "Entrada"), (SAIDA, "Saída")]

UNIDADES = [
    ("un", "Unidade"), ("pc", "Peça"), ("cx", "Caixa"), ("kg", "Quilo"), ("g", "Grama"),
    ("l", "Litro"), ("ml", "Mililitro"), ("m", "Metro"), ("h", "Hora"),
]


class Produto(ModeloDaEmpresa):
    nome = models.CharField(max_length=150)
    codigo = models.CharField("código", max_length=50, blank=True)
    unidade = models.CharField(max_length=5, choices=UNIDADES, default="un")
    preco_venda = models.DecimalField("preço de venda (R$)", max_digits=12, decimal_places=2, null=True, blank=True)
    controla_estoque = models.BooleanField("controla estoque", default=True)
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "produto"
        verbose_name_plural = "produtos"
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "codigo"], condition=~Q(codigo=""), name="produto_codigo_unico_por_empresa",
            ),
        ]

    def __str__(self):
        return self.nome

    @property
    def saldo(self):
        agg = self.movimentos.aggregate(
            e=Coalesce(Sum("quantidade", filter=Q(tipo=ENTRADA)), Value(Decimal("0"))),
            s=Coalesce(Sum("quantidade", filter=Q(tipo=SAIDA)), Value(Decimal("0"))),
        )
        return agg["e"] - agg["s"]


class MovimentoEstoque(ModeloDaEmpresa):
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT, related_name="movimentos")
    tipo = models.CharField(max_length=10, choices=TIPOS_MOVIMENTO)
    quantidade = models.DecimalField(max_digits=10, decimal_places=2)
    data = models.DateField()
    motivo = models.CharField(max_length=200, blank=True)
    venda = models.ForeignKey(
        "vendas.Venda", on_delete=models.SET_NULL, null=True, blank=True, related_name="movimentos_estoque",
    )
    criado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-data", "-id"]
        verbose_name = "movimento de estoque"
        verbose_name_plural = "movimentos de estoque"

    def __str__(self):
        return f"{self.get_tipo_display()} {self.quantidade} {self.produto}"
