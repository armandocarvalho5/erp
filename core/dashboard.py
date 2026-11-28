"""Cálculo de períodos e indicadores do dashboard.

Os indicadores reais dependem do módulo financeiro (lançamentos). Enquanto ele
não existir, `indicadores_reais` retorna zeros. O modo demonstração gera dados
fictícios e determinísticos apenas para avaliar o visual.
"""
from calendar import monthrange
from datetime import date, timedelta

PERIODOS = {
    "mes": "Mês",
    "trimestre": "Trimestre",
    "ano": "Ano",
    "personalizado": "Personalizado",
}

MESES = [
    "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
    "Jul", "Ago", "Set", "Out", "Nov", "Dez",
]


def intervalo(periodo, hoje, ano=None, mes=None, inicio=None, fim=None):
    ano = ano or hoje.year
    mes = mes or hoje.month
    if periodo == "personalizado" and inicio and fim and inicio <= fim:
        return inicio, fim
    if periodo == "ano":
        return date(ano, 1, 1), date(ano, 12, 31)
    if periodo == "trimestre":
        primeiro = ((mes - 1) // 3) * 3 + 1
        ultimo = primeiro + 2
        return date(ano, primeiro, 1), date(ano, ultimo, monthrange(ano, ultimo)[1])
    return date(ano, mes, 1), date(ano, mes, monthrange(ano, mes)[1])


def periodo_anterior(inicio, fim):
    """Mesmo número de dias, imediatamente antes do período atual."""
    dias = (fim - inicio).days + 1
    fim_ant = inicio - timedelta(days=1)
    inicio_ant = fim_ant - timedelta(days=dias - 1)
    return inicio_ant, fim_ant


def meses_no_intervalo(inicio, fim):
    """Lista de (ano, mês) cobertos pelo intervalo."""
    meses = []
    ano, mes = inicio.year, inicio.month
    while (ano, mes) <= (fim.year, fim.month):
        meses.append((ano, mes))
        mes += 1
        if mes > 12:
            mes, ano = 1, ano + 1
    return meses


def indicadores_reais(empresa, inicio, fim):
    """Soma os lançamentos da empresa por mês de competência."""
    from django.db.models import Sum
    from django.db.models.functions import TruncMonth

    from financeiro.models import Lancamento

    meses = meses_no_intervalo(inicio, fim)
    posicao = {mes: i for i, mes in enumerate(meses)}
    receitas = [0.0] * len(meses)
    despesas = [0.0] * len(meses)

    qs = Lancamento.objects.da_empresa(empresa).filter(data__gte=inicio, data__lte=fim)
    agrupado = (
        qs.annotate(mes=TruncMonth("data"))
        .values("mes", "tipo")
        .annotate(total=Sum("valor"))
    )
    for linha in agrupado:
        chave = (linha["mes"].year, linha["mes"].month)
        i = posicao.get(chave)
        if i is None:
            continue
        if linha["tipo"] == "receita":
            receitas[i] = float(linha["total"])
        else:
            despesas[i] = float(linha["total"])

    return {
        "receitas": receitas,
        "despesas": despesas,
        "rotulos": [f"{MESES[m - 1]}/{str(a)[2:]}" for a, m in meses],
        "tem_dados": qs.exists(),
    }


def indicadores_demo(inicio, fim):
    meses = meses_no_intervalo(inicio, fim)
    receitas, despesas = [], []
    for i, (ano, mes) in enumerate(meses):
        base_mes = ano * 12 + mes
        receita = 82000 + (base_mes * 7919) % 31000
        despesa = receita * 0.68 + (base_mes * 1237) % 9000
        receitas.append(float(receita))
        despesas.append(round(float(despesa), 2))
    return {
        "receitas": receitas,
        "despesas": despesas,
        "rotulos": [f"{MESES[m - 1]}/{str(a)[2:]}" for a, m in meses],
        "tem_dados": True,
    }


def indicadores(empresa, inicio, fim, demo=False):
    return indicadores_demo(inicio, fim) if demo else indicadores_reais(empresa, inicio, fim)


def resumir(dados):
    receita = sum(dados["receitas"])
    despesa = sum(dados["despesas"])
    resultado = receita - despesa
    margem = (resultado / receita * 100) if receita else 0.0
    return {"receita": receita, "despesa": despesa, "resultado": resultado, "margem": margem}


def variacao(atual, anterior):
    """Variação percentual; None quando não há base de comparação."""
    if not anterior:
        return None
    return (atual - anterior) / abs(anterior) * 100
