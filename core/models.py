from django.conf import settings
from django.db import models

from .permissoes import PERFIS


class Empresa(models.Model):
    """Tenant: cada CNPJ é uma empresa separada dentro do mesmo sistema."""

    nome = models.CharField("nome fantasia", max_length=150)
    razao_social = models.CharField(max_length=200, blank=True)
    cnpj = models.CharField("CNPJ", max_length=18, unique=True, blank=True, null=True)
    ativa = models.BooleanField(default=True)
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "empresa"
        verbose_name_plural = "empresas"

    def __str__(self):
        return self.nome


class Membro(models.Model):
    """Vínculo entre um usuário e uma empresa, com o perfil de acesso nela."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membros"
    )
    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="membros")
    perfil = models.CharField(max_length=20, choices=list(PERFIS.items()))
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("usuario", "empresa")]
        ordering = ["empresa__nome"]
        verbose_name = "membro"
        verbose_name_plural = "membros"

    def __str__(self):
        return f"{self.usuario} em {self.empresa} ({self.get_perfil_display()})"


class EmpresaQuerySet(models.QuerySet):
    def da_empresa(self, empresa):
        """Filtra pelo tenant. Toda consulta de negócio deve passar por aqui."""
        return self.filter(empresa=empresa)


class ModeloDaEmpresa(models.Model):
    """Base abstrata para todos os dados de negócio (clientes, lançamentos, etc.).

    Os módulos futuros herdam daqui, garantindo o campo empresa em todas as tabelas.
    """

    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="+")

    objects = EmpresaQuerySet.as_manager()

    class Meta:
        abstract = True
