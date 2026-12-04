"""Cálculos dos relatórios. Funções puras sobre o banco, filtradas pela empresa.

Regras adotadas:
- DRE: regime de competência, pela data do lançamento (inclui abertos e pagos).
- Fluxo de caixa: realizado pela data de pagamento; previsto pelo vencimento dos lançamentos em aberto.
- Saldo inicial: saldos iniciais das contas mais tudo que foi pago antes do período.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Sum, Value
from django.db.models.functions import Coalesce, TruncMonth

from core.dashboard import meses_no_intervalo
from financeiro.models import Categoria, ContaBancaria, Lancamento
from vendas.models import Venda

ZERO = Decimal("0")
SEM_CATEGORIA = "Sem categoria"


def _soma(qs):
    return qs.aggregate(t=Sum("valor"))["t"] or ZERO


def _lancamentos(empresa):
    return Lancamento.objects.da_empresa(empresa).order_by()


def dre(empresa, inicio, fim):
    base = _lancamentos(empresa).filter(data__range=(inicio, fim))

    def grupos(tipo):
        linhas = (
            base.filter(tipo=tipo)
            .annotate(nome=Coalesce("categoria__nome", Value(SEM_CATEGORIA)))
            .values("nome")
            .annotate(total=Sum("valor"))
            .order_by("-total")
        )
        return [{"nome": l["nome"], "total": l["total"] or ZERO} for l in linhas]

    receitas = grupos(Categoria.RECEITA)
    despesas = grupos(Categoria.DESPESA)
    total_receitas = sum((l["total"] for l in receitas), ZERO)
    total_despesas = sum((l["total"] for l in despesas), ZERO)
    resultado = total_receitas - total_despesas
    margem = (resultado / total_receitas * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) \
        if total_receitas else ZERO
    return {
        "receitas": receitas,
        "despesas": despesas,
        "total_receitas": total_receitas,
        "total_despesas": total_despesas,
        "resultado": resultado,
        "margem": margem,
    }


def _saldo_inicial(empresa, inicio):
    contas = ContaBancaria.objects.da_empresa(empresa).filter(ativa=True).aggregate(t=Sum("saldo_inicial"))["t"] or ZERO
    pagos = _lancamentos(empresa).filter(situacao=Lancamento.PAGO, data_pagamento__lt=inicio)
    recebido = _soma(pagos.filter(tipo=Categoria.RECEITA))
    pago = _soma(pagos.filter(tipo=Categoria.DESPESA))
    return contas + recebido - pago


def fluxo(empresa, inicio, fim):
    meses = meses_no_intervalo(inicio, fim)
    posicao = {mes: i for i, mes in enumerate(meses)}
    serie = {k: [ZERO] * len(meses) for k in ("entradas_real", "saidas_real", "entradas_prev", "saidas_prev")}

    def preencher(qs, campo_data, prefixo):
        agrupado = qs.annotate(mes=TruncMonth(campo_data)).values("mes", "tipo").annotate(total=Sum("valor"))
        for linha in agrupado:
            i = posicao.get((linha["mes"].year, linha["mes"].month))
            if i is None:
                continue
            lado = "entradas" if linha["tipo"] == Categoria.RECEITA else "saidas"
            serie[f"{lado}_{prefixo}"][i] += linha["total"] or ZERO

    base = _lancamentos(empresa)
    preencher(base.filter(situacao=Lancamento.PAGO, data_pagamento__range=(inicio, fim)), "data_pagamento", "real")
    preencher(base.filter(situacao=Lancamento.ABERTO, vencimento__range=(inicio, fim)), "vencimento", "prev")

    saldo = _saldo_inicial(empresa, inicio)
    saldo_inicial = saldo
    saldos = []
    for i in range(len(meses)):
        saldo += (serie["entradas_real"][i] + serie["entradas_prev"][i]
                  - serie["saidas_real"][i] - serie["saidas_prev"][i])
        saldos.append(saldo)

    return {
        "meses": meses,
        "saldo_inicial": saldo_inicial,
        "series": serie,
        "saldos": saldos,
        "saldo_final": saldos[-1] if saldos else saldo_inicial,
    }


def indicadores(empresa, hoje, inicio, fim):
    aberto = _lancamentos(empresa).filter(situacao=Lancamento.ABERTO)
    a_receber = _soma(aberto.filter(tipo=Categoria.RECEITA))
    a_pagar = _soma(aberto.filter(tipo=Categoria.DESPESA))
    em_atraso = _soma(aberto.filter(tipo=Categoria.RECEITA, vencimento__lt=hoje))
    inadimplencia = (em_atraso / a_receber * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) \
        if a_receber else ZERO

    vendas = list(
        Venda.objects.da_empresa(empresa)
        .filter(status=Venda.FATURADO, data__range=(inicio, fim))
        .prefetch_related("itens")
    )
    totais = [v.total for v in vendas]
    faturamento = sum(totais, ZERO)
    ticket = (faturamento / len(totais)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if totais else None

    return {
        "a_receber": a_receber,
        "a_pagar": a_pagar,
        "em_atraso": em_atraso,
        "inadimplencia": inadimplencia,
        "faturamento": faturamento,
        "qtd_vendas": len(vendas),
        "ticket_medio": ticket,
    }
