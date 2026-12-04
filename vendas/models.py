from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models
from django.db.models import Max

from cadastros.models import Pessoa
from core.models import ModeloDaEmpresa

CENTAVO = Decimal("0.01")


def _arredondar(valor):
    return Decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


class Venda(ModeloDaEmpresa):
    ORCAMENTO = "orcamento"
    APROVADO = "aprovado"
    FATURADO = "faturado"
    CANCELADO = "cancelado"
    SITUACOES = [
        (ORCAMENTO, "Orçamento"),
        (APROVADO, "Aprovado"),
        (FATURADO, "Faturado"),
        (CANCELADO, "Cancelado"),
    ]

    numero = models.PositiveIntegerField(editable=False)
    pessoa = models.ForeignKey(Pessoa, on_delete=models.PROTECT, related_name="vendas", verbose_name="cliente")
    data = models.DateField("data")
    validade = models.DateField("válido até", null=True, blank=True)
    desconto = models.DecimalField("desconto (R$)", max_digits=12, decimal_places=2, default=Decimal("0"))
    observacoes = models.TextField("observações", blank=True)
    status = models.CharField(max_length=12, choices=SITUACOES, default=ORCAMENTO)
    criado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-numero"]
        verbose_name = "venda"
        verbose_name_plural = "vendas"
        constraints = [
            models.UniqueConstraint(fields=["empresa", "numero"], name="venda_numero_unico_por_empresa"),
        ]

    def __str__(self):
        return f"#{self.numero} {self.pessoa.nome}"

    def save(self, *args, **kwargs):
        if not self.numero:
            maior = Venda.objects.filter(empresa=self.empresa).aggregate(m=Max("numero"))["m"] or 0
            self.numero = maior + 1
        super().save(*args, **kwargs)

    @property
    def editavel(self):
        return self.status == self.ORCAMENTO

    @property
    def subtotal(self):
        return sum((item.total for item in self.itens.all()), Decimal("0"))

    @property
    def total(self):
        return _arredondar(self.subtotal - (self.desconto or Decimal("0")))

    @property
    def pode_aprovar(self):
        return self.status == self.ORCAMENTO

    @property
    def pode_faturar(self):
        return self.status == self.APROVADO

    @property
    def pode_cancelar(self):
        return self.status in (self.ORCAMENTO, self.APROVADO)


class ItemVenda(ModeloDaEmpresa):
    venda = models.ForeignKey(Venda, on_delete=models.CASCADE, related_name="itens")
    produto = models.ForeignKey(
        "estoque.Produto", on_delete=models.PROTECT, null=True, blank=True, related_name="itens_venda",
    )
    descricao = models.CharField("descrição", max_length=200)
    quantidade = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1"))
    valor_unitario = models.DecimalField("valor unitário (R$)", max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["id"]
        verbose_name = "item de venda"
        verbose_name_plural = "itens de venda"

    def __str__(self):
        return self.descricao

    @property
    def total(self):
        return _arredondar((self.quantidade or 0) * (self.valor_unitario or 0))
