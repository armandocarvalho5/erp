from django.db import models

from core.models import ModeloDaEmpresa


class ConexaoPlanilha(ModeloDaEmpresa):
    """Uma aba de uma planilha Google que alimenta os lançamentos do financeiro."""

    nome = models.CharField(max_length=100)
    spreadsheet_id = models.CharField("ID da planilha", max_length=120)
    aba = models.CharField("nome da aba", max_length=100, default="Contas_Pagar_Receber")
    intervalo = models.CharField(
        "intervalo da tabela", max_length=30, blank=True,
        help_text="Ex.: A11:G (cabeçalho na linha 11). Vazio = a aba inteira.",
    )
    ativa = models.BooleanField(default=True)
    ultima_sincronizacao = models.DateTimeField(null=True, blank=True)
    ultimo_resultado = models.CharField(max_length=300, blank=True)
    ultimo_erro = models.TextField(blank=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "conexão com planilha"
        verbose_name_plural = "conexões com planilhas"

    def __str__(self):
        return self.nome


class LinhaPlanilha(ModeloDaEmpresa):
    """Vínculo entre uma linha da planilha (pelo ID) e o lançamento criado a partir dela."""

    conexao = models.ForeignKey(ConexaoPlanilha, on_delete=models.CASCADE, related_name="linhas")
    id_externo = models.CharField(max_length=100)
    assinatura = models.CharField(max_length=64)
    lancamento = models.OneToOneField(
        "financeiro.Lancamento", on_delete=models.SET_NULL, null=True, blank=True, related_name="linha_planilha",
    )
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["conexao", "id_externo"], name="linha_unica_por_conexao"),
        ]

    def __str__(self):
        return f"{self.conexao} · {self.id_externo}"
