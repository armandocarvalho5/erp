from datetime import timedelta

from django.db import transaction
from django.db.models import Q

from financeiro.models import Categoria, Lancamento

from .models import MovimentoBancario

JANELA_DIAS = 5


def importar_movimentos(conta, empresa, movimentos):
    """Grava os movimentos ignorando duplicados. Retorna (novos, ignorados)."""
    novos = []
    chaves_vistas = set()
    for m in movimentos:
        chave = MovimentoBancario.gerar_chave(conta.id, m["data"], m["valor"], m["descricao"], m["fitid"])
        if chave in chaves_vistas:
            continue
        chaves_vistas.add(chave)
        novos.append(MovimentoBancario(
            empresa=empresa, conta=conta, data=m["data"], valor=m["valor"],
            descricao=m["descricao"], fitid=m["fitid"], chave=chave,
        ))
    existentes = set(
        MovimentoBancario.objects.filter(conta=conta, chave__in=chaves_vistas)
        .values_list("chave", flat=True)
    )
    a_gravar = [mov for mov in novos if mov.chave not in existentes]
    with transaction.atomic():
        MovimentoBancario.objects.bulk_create(a_gravar, ignore_conflicts=True)
    return len(a_gravar), len(movimentos) - len(a_gravar)


def candidatos(movimento):
    """Lançamentos da empresa que podem corresponder ao movimento e ainda não estão conciliados."""
    janela = timedelta(days=JANELA_DIAS)
    inicio, fim = movimento.data - janela, movimento.data + janela
    return (
        Lancamento.objects.da_empresa(movimento.empresa)
        .filter(
            tipo=movimento.tipo_esperado,
            valor=movimento.valor_absoluto,
            movimento__isnull=True,
        )
        .filter(Q(vencimento__range=(inicio, fim)) | Q(data_pagamento__range=(inicio, fim)))
        .select_related("categoria")
        .order_by("vencimento", "id")
    )


def conciliar(movimento, lancamento):
    if lancamento.empresa_id != movimento.empresa_id:
        raise ValueError("Lançamento de outra empresa.")
    if lancamento.tipo != movimento.tipo_esperado or lancamento.valor != movimento.valor_absoluto:
        raise ValueError("Lançamento não corresponde ao movimento.")
    if hasattr(lancamento, "movimento") and lancamento.movimento.pk != movimento.pk:
        raise ValueError("Lançamento já conciliado com outro movimento.")
    with transaction.atomic():
        if lancamento.situacao != Lancamento.PAGO:
            lancamento.baixar(movimento.data, movimento.conta)
        elif lancamento.conta_id is None:
            lancamento.conta = movimento.conta
            lancamento.save(update_fields=["conta"])
        movimento.lancamento = lancamento
        movimento.save(update_fields=["lancamento"])


def desconciliar(movimento):
    """Desfaz só o vínculo. O lançamento mantém a situação em que estava."""
    movimento.lancamento = None
    movimento.save(update_fields=["lancamento"])


def conciliar_automatico(conta):
    """Concilia movimentos com exatamente um candidato, sem outro movimento disputando o mesmo lançamento."""
    janela = timedelta(days=JANELA_DIAS)
    conciliados = 0
    pendentes = MovimentoBancario.objects.filter(conta=conta, lancamento__isnull=True).order_by("data", "id")
    for mov in pendentes:
        lista = list(candidatos(mov))
        if len(lista) != 1:
            continue
        disputa = (
            MovimentoBancario.objects.filter(
                conta=conta, lancamento__isnull=True, valor=mov.valor,
                data__range=(mov.data - janela, mov.data + janela),
            )
            .exclude(pk=mov.pk)
            .exists()
        )
        if disputa:
            continue
        conciliar(mov, lista[0])
        conciliados += 1
    return conciliados


def criar_lancamento_do_movimento(movimento, descricao, categoria, favorecido, usuario):
    """Cria um lançamento já liquidado a partir do movimento e os concilia."""
    if movimento.conciliado:
        raise ValueError("Este movimento já está conciliado.")
    with transaction.atomic():
        lancamento = Lancamento.objects.create(
            empresa=movimento.empresa,
            descricao=descricao,
            tipo=movimento.tipo_esperado,
            valor=movimento.valor_absoluto,
            data=movimento.data,
            vencimento=movimento.data,
            situacao=Lancamento.PAGO,
            data_pagamento=movimento.data,
            conta=movimento.conta,
            categoria=categoria,
            favorecido=favorecido,
            criado_por=usuario,
        )
        movimento.lancamento = lancamento
        movimento.save(update_fields=["lancamento"])
    return lancamento
