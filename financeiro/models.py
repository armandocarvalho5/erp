from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from core.models import ModeloDaEmpresa


class ContaBancaria(ModeloDaEmpresa):
    nome = models.CharField("nome", max_length=100)
    saldo_inicial = models.DecimalField("saldo inicial", max_digits=12, decimal_places=2, default=Decimal("0"))
    ativa = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "conta bancária"
        verbose_name_plural = "contas bancárias"

    def __str__(self):
        return self.nome


class Categoria(ModeloDaEmpresa):
    RECEITA = "receita"
    DESPESA = "despesa"
    TIPOS = [(RECEITA, "Receita"), (DESPESA, "Despesa")]

    nome = models.CharField(max_length=100)
    tipo = models.CharField(max_length=10, choices=TIPOS)

    class Meta:
        ordering = ["tipo", "nome"]
        constraints = [
            models.UniqueConstraint(fields=["empresa", "nome", "tipo"], name="categoria_unica_por_empresa"),
        ]
        verbose_name_plural = "categorias"

    def __str__(self):
        return f"{self.nome} ({self.get_tipo_display()})"


class Lancamento(ModeloDaEmpresa):
    ABERTO = "aberto"
    PAGO = "pago"
    SITUACOES = [(ABERTO, "Em aberto"), (PAGO, "Pago / recebido")]

    descricao = models.CharField("descrição", max_length=200)
    tipo = models.CharField(max_length=10, choices=Categoria.TIPOS)
    valor = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    data = models.DateField("data de competência")
    vencimento = models.DateField()
    situacao = models.CharField(max_length=10, choices=SITUACOES, default=ABERTO)
    data_pagamento = models.DateField("data do pagamento / recebimento", null=True, blank=True)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, null=True, blank=True, related_name="lancamentos")
    conta = models.ForeignKey(ContaBancaria, on_delete=models.PROTECT, null=True, blank=True, related_name="lancamentos")
    pessoa = models.ForeignKey(
        "cadastros.Pessoa", on_delete=models.SET_NULL, null=True, blank=True, related_name="lancamentos",
        verbose_name="cliente / fornecedor",
    )
    favorecido = models.CharField("nome do cliente / fornecedor", max_length=150, blank=True)
    venda = models.ForeignKey(
        "vendas.Venda", on_delete=models.SET_NULL, null=True, blank=True, related_name="lancamentos",
    )
    criado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["vencimento", "id"]
        verbose_name = "lançamento"
        verbose_name_plural = "lançamentos"
        indexes = [models.Index(fields=["empresa", "data"]), models.Index(fields=["empresa", "vencimento"])]

    def __str__(self):
        return f"{self.descricao} ({self.valor})"

    @property
    def em_aberto(self):
        return self.situacao == self.ABERTO

    @property
    def atrasado(self):
        return self.em_aberto and self.vencimento < timezone.localdate()

    def save(self, *args, **kwargs):
        # Guarda o nome no próprio lançamento: o histórico continua legível se o cadastro mudar.
        if self.pessoa_id:
            self.favorecido = self.pessoa.nome[:150]
        super().save(*args, **kwargs)

    def baixar(self, data_pagamento, conta=None):
        self.situacao = self.PAGO
        self.data_pagamento = data_pagamento
        if conta is not None:
            self.conta = conta
        self.save(update_fields=["situacao", "data_pagamento", "conta"])
