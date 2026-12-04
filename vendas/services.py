import calendar
from datetime import date
from decimal import Decimal

from django.db import transaction

from estoque.services import baixar_itens_da_venda
from financeiro.models import Categoria, Lancamento

from .models import CENTAVO, Venda


def somar_mes(data: date, meses: int) -> date:
    """Soma meses a uma data, limitando o dia ao último dia do mês de destino."""
    indice = data.month - 1 + meses
    ano, mes = data.year + indice // 12, indice % 12 + 1
    dia = min(data.day, calendar.monthrange(ano, mes)[1])
    return date(ano, mes, dia)


def dividir_em_parcelas(total: Decimal, parcelas: int):
    """Divide o total em centavos. As diferenças de centavo vão para as primeiras parcelas."""
    centavos = int((total / CENTAVO).to_integral_value())
    base, resto = divmod(centavos, parcelas)
    return [Decimal(base + (1 if i < resto else 0)) * CENTAVO for i in range(parcelas)]


def faturar(venda: Venda, parcelas: int, primeiro_vencimento: date, categoria, usuario):
    """Gera as cobranças (lançamentos de receita em aberto) e marca a venda como faturada."""
    if not venda.pode_faturar:
        raise ValueError("Só é possível faturar uma venda aprovada.")
    if not venda.pessoa.aceita_receita:
        raise ValueError(f"{venda.pessoa.nome} não está cadastrado como cliente.")
    if categoria is not None and categoria.tipo != Categoria.RECEITA:
        raise ValueError("A categoria precisa ser de receita.")
    total = venda.total
    if total <= 0:
        raise ValueError("O total da venda precisa ser maior que zero.")
    if not 1 <= parcelas <= 12:
        raise ValueError("Informe entre 1 e 12 parcelas.")

    valores = dividir_em_parcelas(total, parcelas)
    with transaction.atomic():
        # Se algum produto não tiver saldo, a exceção desfaz também as cobranças e a mudança de status.
        baixar_itens_da_venda(venda, usuario)
        for i, valor in enumerate(valores):
            sufixo = f" ({i + 1}/{parcelas})" if parcelas > 1 else ""
            Lancamento.objects.create(
                empresa=venda.empresa,
                descricao=f"Venda #{venda.numero}{sufixo} - {venda.pessoa.nome}"[:200],
                tipo=Categoria.RECEITA,
                valor=valor,
                data=venda.data,
                vencimento=somar_mes(primeiro_vencimento, i),
                categoria=categoria,
                pessoa=venda.pessoa,
                criado_por=usuario,
                venda=venda,
            )
        venda.status = Venda.FATURADO
        venda.save(update_fields=["status"])


def aprovar(venda: Venda):
    if not venda.pode_aprovar:
        raise ValueError("Só orçamentos podem ser aprovados.")
    venda.status = Venda.APROVADO
    venda.save(update_fields=["status"])


def cancelar(venda: Venda):
    if not venda.pode_cancelar:
        raise ValueError("Esta venda não pode ser cancelada.")
    venda.status = Venda.CANCELADO
    venda.save(update_fields=["status"])
