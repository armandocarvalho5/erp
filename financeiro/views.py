from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.dashboard import PERIODOS, intervalo
from core.decorators import requer_empresa, requer_permissao
from core.permissoes import ESCRITA, LEITURA, pode

from .forms import BaixaForm, CategoriaForm, ContaBancariaForm, LancamentoForm
from .models import Categoria, ContaBancaria, Lancamento


def _inteiro(valor, minimo, maximo, padrao):
    try:
        n = int(valor)
    except (TypeError, ValueError):
        return padrao
    return min(max(n, minimo), maximo)


@login_required
@requer_empresa
@requer_permissao("financeiro", LEITURA)
def lancamentos(request):
    hoje = date.today()
    empresa = request.empresa
    periodo = request.GET.get("periodo", "mes")
    if periodo not in PERIODOS:
        periodo = "mes"
    ano = _inteiro(request.GET.get("ano"), 2000, 2100, hoje.year)
    mes = _inteiro(request.GET.get("mes"), 1, 12, hoje.month)
    tipo = request.GET.get("tipo", "")
    situacao = request.GET.get("situacao", "")
    ini, fim = intervalo(periodo, hoje, ano, mes)

    qs = Lancamento.objects.da_empresa(empresa).filter(vencimento__gte=ini, vencimento__lte=fim)
    if tipo in dict(Categoria.TIPOS):
        qs = qs.filter(tipo=tipo)
    if situacao in dict(Lancamento.SITUACOES):
        qs = qs.filter(situacao=situacao)
    qs = qs.select_related("categoria", "conta")

    totais = {
        "receitas": qs.filter(tipo=Categoria.RECEITA).aggregate(t=Sum("valor"))["t"] or 0,
        "despesas": qs.filter(tipo=Categoria.DESPESA).aggregate(t=Sum("valor"))["t"] or 0,
    }
    totais["saldo"] = totais["receitas"] - totais["despesas"]

    return render(request, "financeiro/lancamentos.html", {
        "lancamentos": qs,
        "totais": totais,
        "periodos": PERIODOS,
        "periodo": periodo,
        "ano": ano,
        "mes": mes,
        "tipo": tipo,
        "situacao": situacao,
        "anos": range(hoje.year - 4, hoje.year + 2),
        "meses": list(enumerate(["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"], 1)),
        "inicio": ini,
        "fim": fim,
        "tipos": Categoria.TIPOS,
        "situacoes": Lancamento.SITUACOES,
        "hoje": hoje,
    })


@login_required
@requer_empresa
@requer_permissao("financeiro", ESCRITA)
def lancamento_novo(request):
    form = LancamentoForm(request.POST or None, empresa=request.empresa)
    if request.method == "POST" and form.is_valid():
        lancamento = form.save(commit=False)
        lancamento.empresa = request.empresa
        lancamento.criado_por = request.user
        lancamento.save()
        messages.success(request, "Lançamento registrado.")
        return redirect("financeiro:lancamentos")
    return render(request, "financeiro/formulario.html", {"form": form, "titulo": "Novo lançamento"})


@login_required
@requer_empresa
@requer_permissao("financeiro", ESCRITA)
@require_POST
def lancamento_baixar(request, pk):
    lancamento = get_object_or_404(Lancamento, pk=pk, empresa=request.empresa)
    form = BaixaForm(request.POST, empresa=request.empresa)
    if form.is_valid():
        lancamento.baixar(form.cleaned_data["data_pagamento"], form.cleaned_data["conta"])
        acao = "recebido" if lancamento.tipo == Categoria.RECEITA else "pago"
        messages.success(request, f"Lançamento marcado como {acao}.")
    else:
        messages.error(request, "Informe a data do pagamento.")
    return redirect("financeiro:lancamentos")


@login_required
@requer_empresa
@requer_permissao("financeiro", ESCRITA)
@require_POST
def lancamento_excluir(request, pk):
    lancamento = get_object_or_404(Lancamento, pk=pk, empresa=request.empresa)
    lancamento.delete()
    messages.success(request, "Lançamento excluído.")
    return redirect("financeiro:lancamentos")


@login_required
@requer_empresa
@requer_permissao("financeiro", LEITURA)
def categorias(request):
    form = CategoriaForm(request.POST or None)
    if request.method == "POST":
        if not _pode_escrever(request):
            return redirect("financeiro:categorias")
        if form.is_valid():
            nome, tipo = form.cleaned_data["nome"], form.cleaned_data["tipo"]
            if Categoria.objects.da_empresa(request.empresa).filter(nome__iexact=nome, tipo=tipo).exists():
                form.add_error("nome", "Já existe uma categoria com esse nome e tipo.")
            else:
                categoria = form.save(commit=False)
                categoria.empresa = request.empresa
                categoria.save()
                messages.success(request, "Categoria criada.")
                return redirect("financeiro:categorias")
    lista = Categoria.objects.da_empresa(request.empresa)
    return render(request, "financeiro/lista_simples.html", {
        "titulo": "Categorias",
        "itens": lista,
        "form": form,
        "colunas": ["Nome", "Tipo"],
        "linhas": [[c.nome, c.get_tipo_display()] for c in lista],
        "pode_escrever": _pode_escrever(request),
    })


@login_required
@requer_empresa
@requer_permissao("financeiro", LEITURA)
def contas(request):
    form = ContaBancariaForm(request.POST or None)
    if request.method == "POST":
        if not _pode_escrever(request):
            return redirect("financeiro:contas")
        if form.is_valid():
            conta = form.save(commit=False)
            conta.empresa = request.empresa
            conta.save()
            messages.success(request, "Conta cadastrada.")
            return redirect("financeiro:contas")
    lista = ContaBancaria.objects.da_empresa(request.empresa)
    return render(request, "financeiro/lista_simples.html", {
        "titulo": "Contas bancárias",
        "itens": lista,
        "form": form,
        "colunas": ["Conta", "Saldo inicial"],
        "linhas": [[c.nome, f"R$ {c.saldo_inicial:,.2f}"] for c in lista],
        "pode_escrever": _pode_escrever(request),
    })


def _pode_escrever(request):
    return pode(request.membro, "financeiro", ESCRITA)
