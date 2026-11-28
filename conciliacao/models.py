import hashlib
from decimal import Decimal

from django.db import models

from core.models import ModeloDaEmpresa
from financeiro.models import Categoria, ContaBancaria, Lancamento


class MovimentoBancario(ModeloDaEmpresa):
    conta = models.ForeignKey(ContaBancaria, on_delete=models.CASCADE, related_name="movimentos")
    data = models.DateField()
    valor = models.DecimalField(max_digits=12, decimal_places=2)
    descricao = models.CharField(max_length=200)
    fitid = models.CharField("identificador do banco", max_length=100, blank=True)
    chave = models.CharField(max_length=64)
    lancamento = models.OneToOneField(
        Lancamento, on_delete=models.SET_NULL, null=True, blank=True, related_name="movimento"
    )
    importado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-data", "-id"]
        verbose_name = "movimento bancário"
        verbose_name_plural = "movimentos bancários"
        constraints = [
            models.UniqueConstraint(fields=["conta", "chave"], name="movimento_unico_por_conta"),
        ]

    def __str__(self):
        return f"{self.data:%d/%m/%Y} {self.descricao} {self.valor}"

    @property
    def conciliado(self):
        return self.lancamento_id is not None

    @property
    def tipo_esperado(self):
        return Categoria.RECEITA if self.valor > 0 else Categoria.DESPESA

    @staticmethod
    def gerar_chave(conta_id, data, valor, descricao, fitid):
        base = f"{conta_id}|{data.isoformat()}|{valor:.2f}|{descricao.strip().lower()}|{fitid}"
        return hashlib.sha256(base.encode("utf-8")).hexdigest()

    @property
    def valor_absoluto(self) -> Decimal:
        return abs(self.valor)
