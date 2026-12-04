import csv
from datetime import date

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from core.dashboard import MESES, PERIODOS, intervalo
from core.decorators import requer_empresa, requer_permissao
from core.permissoes import LEITURA

from . import calculos


def _inteiro(valor, minimo, maximo, padrao):
    try:
        n = int(valor)
    except (TypeError, ValueError):
        return padrao
    return min(max(n, minimo), maximo)


def _periodo(request):
    hoje = timezone.localdate()
    periodo = request.GET.get("periodo", "mes")
    if periodo not in PERIODOS:
        periodo = "mes"
    ano = _inteiro(request.GET.get("ano"), 2000, 2100, hoje.year)
    mes = _inteiro(request.GET.get("mes"), 1, 12, hoje.month)
    inicio, fim = intervalo(periodo, hoje, ano, mes)
    return {"hoje": hoje, "periodo": periodo, "ano": ano, "mes": mes, "inicio": inicio, "fim": fim}


@login_required
@requer_empresa
@requer_permissao("relatorios", LEITURA)
def painel(request):
    p = _periodo(request)
    empresa = request.empresa
    dre = calculos.dre(empresa, p["inicio"], p["fim"])
    fluxo = calculos.fluxo(empresa, p["inicio"], p["fim"])
    kpis = calculos.indicadores(empresa, p["hoje"], p["inicio"], p["fim"])
    rotulos = [f"{MESES[m - 1]}/{str(a)[2:]}" for a, m in fluxo["meses"]]
    grafico = {
        "rotulos": rotulos,
        "entradas": [float(v + w) for v, w in zip(fluxo["series"]["entradas_real"], fluxo["series"]["entradas_prev"])],
        "saidas": [float(v + w) for v, w in zip(fluxo["series"]["saidas_real"], fluxo["series"]["saidas_prev"])],
        "saldos": [float(v) for v in fluxo["saldos"]],
    }
    serie = fluxo["series"]
    linhas_fluxo = [
        {
            "rotulo": rotulo,
            "entradas": serie["entradas_real"][i] + serie["entradas_prev"][i],
            "saidas": serie["saidas_real"][i] + serie["saidas_prev"][i],
            "saldo": fluxo["saldos"][i],
        }
        for i, rotulo in enumerate(rotulos)
    ]
    return render(request, "relatorios/painel.html", {
        **p,
        "linhas_fluxo": linhas_fluxo,
        "periodos": PERIODOS,
        "anos": range(p["hoje"].year - 4, p["hoje"].year + 2),
        "meses": list(enumerate(MESES, start=1)),
        "dre": dre,
        "fluxo": fluxo,
        "rotulos": rotulos,
        "kpis": kpis,
        "grafico": grafico,
    })


def _csv_resposta(nome):
    resposta = HttpResponse(content_type="text/csv; charset=utf-8")
    resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
    resposta.write("﻿")  # BOM para o Excel abrir com acentos corretos
    return resposta


def _num(valor):
    return f"{valor:.2f}".replace(".", ",")


@login_required
@requer_empresa
@requer_permissao("relatorios", LEITURA)
def dre_csv(request):
    p = _periodo(request)
    dre = calculos.dre(request.empresa, p["inicio"], p["fim"])
    resposta = _csv_resposta(f"dre_{p['inicio']}_{p['fim']}.csv")
    escritor = csv.writer(resposta, delimiter=";")
    escritor.writerow(["Grupo", "Categoria", "Valor (R$)"])
    for linha in dre["receitas"]:
        escritor.writerow(["Receita", linha["nome"], _num(linha["total"])])
    escritor.writerow(["Receita", "Total de receitas", _num(dre["total_receitas"])])
    for linha in dre["despesas"]:
        escritor.writerow(["Despesa", linha["nome"], _num(linha["total"])])
    escritor.writerow(["Despesa", "Total de despesas", _num(dre["total_despesas"])])
    escritor.writerow(["Resultado", "Resultado do período", _num(dre["resultado"])])
    return resposta


@login_required
@requer_empresa
@requer_permissao("relatorios", LEITURA)
def fluxo_csv(request):
    p = _periodo(request)
    fluxo = calculos.fluxo(request.empresa, p["inicio"], p["fim"])
    resposta = _csv_resposta(f"fluxo_{p['inicio']}_{p['fim']}.csv")
    escritor = csv.writer(resposta, delimiter=";")
    escritor.writerow(["Mês", "Entradas realizadas", "Entradas previstas", "Saídas realizadas",
                       "Saídas previstas", "Saldo acumulado"])
    s = fluxo["series"]
    for i, (ano, mes) in enumerate(fluxo["meses"]):
        escritor.writerow([f"{mes:02d}/{ano}", _num(s["entradas_real"][i]), _num(s["entradas_prev"][i]),
                           _num(s["saidas_real"][i]), _num(s["saidas_prev"][i]), _num(fluxo["saldos"][i])])
    return resposta
