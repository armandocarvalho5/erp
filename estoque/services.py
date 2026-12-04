from django.db import transaction
from django.utils import timezone

from .models import ENTRADA, SAIDA, MovimentoEstoque, Produto


def registrar(produto, tipo, quantidade, data, motivo="", usuario=None, venda=None):
    """Registra entrada ou saída. Saída só é aceita se houver saldo suficiente."""
    if tipo not in (ENTRADA, SAIDA):
        raise ValueError("Tipo de movimento inválido.")
    if quantidade is None or quantidade <= 0:
        raise ValueError("A quantidade precisa ser maior que zero.")
    with transaction.atomic():
        # Trava a linha do produto para que duas saídas simultâneas não ultrapassem o saldo.
        produto = Produto.objects.select_for_update().get(pk=produto.pk)
        if not produto.controla_estoque:
            raise ValueError(f"{produto.nome} não controla estoque.")
        if tipo == SAIDA and produto.saldo < quantidade:
            raise ValueError(
                f"Estoque insuficiente de {produto.nome}: saldo {produto.saldo}, necessário {quantidade}."
            )
        return MovimentoEstoque.objects.create(
            empresa=produto.empresa,
            produto=produto,
            tipo=tipo,
            quantidade=quantidade,
            data=data or timezone.localdate(),
            motivo=(motivo or "")[:200],
            venda=venda,
            criado_por=usuario,
        )


def baixar_itens_da_venda(venda, usuario):
    """Dá saída nos produtos da venda que controlam estoque. Deve ser chamado dentro de uma transação."""
    for item in venda.itens.select_related("produto"):
        if item.produto_id and item.produto.controla_estoque:
            registrar(
                item.produto,
                SAIDA,
                item.quantidade,
                timezone.localdate(),
                motivo=f"Venda #{venda.numero}",
                usuario=usuario,
                venda=venda,
            )
