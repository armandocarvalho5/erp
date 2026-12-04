from decimal import ROUND_HALF_UP, Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core.decorators import requer_empresa, requer_permissao
from core.permissoes import ESCRITA, LEITURA, pode

from estoque.services import baixar_itens_da_venda

from . import services
from .forms import FaturamentoForm, ItemVendaFormSet, VendaForm
from .models import Venda


def _pode_financeiro(request):
    return pode(request.membro, "financeiro", ESCRITA)


@login_required
@requer_empresa
@requer_permissao("vendas", LEITURA)
def lista(request):
    qs = Venda.objects.da_empresa(request.empresa).select_related("pessoa")
    q = request.GET.get("q", "").strip()
    situacao = request.GET.get("situacao", "")
    if q:
        filtro = Q(pessoa__nome__icontains=q)
        if q.lstrip("#").isdigit():
            filtro |= Q(numero=int(q.lstrip("#")))
        qs = qs.filter(filtro)
    if situacao in dict(Venda.SITUACOES):
        qs = qs.filter(status=situacao)
    return render(request, "vendas/lista.html", {
        "vendas": qs[:200],
        "q": q,
        "situacao": situacao,
        "situacoes": Venda.SITUACOES,
        "pode_editar": pode(request.membro, "vendas", ESCRITA),
    })


def _calcular_subtotal(itens):
    soma = Decimal("0")
    for item in itens:
        total = (item["quantidade"] * item["valor_unitario"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        soma += total
    return soma


def _formulario(request, venda=None):
    empresa = request.empresa
    instancia = venda or Venda(empresa=empresa)
    form = VendaForm(request.POST or None, instance=instancia, empresa=empresa)
    formset = ItemVendaFormSet(
        request.POST or None, instance=instancia, prefix="itens", form_kwargs={"empresa": empresa},
    )

    if request.method == "POST" and form.is_valid() and formset.is_valid():
        itens = [f.cleaned_data for f in formset.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]
        erro = None
        if not itens:
            erro = "Inclua pelo menos um item na venda."
        else:
            subtotal = _calcular_subtotal(itens)
            desconto = form.cleaned_data.get("desconto") or Decimal("0")
            if desconto > subtotal:
                form.add_error("desconto", "O desconto não pode ser maior que o subtotal.")
                erro = "Revise o desconto."
        if erro is None:
            with transaction.atomic():
                obj = form.save(commit=False)
                if obj._state.adding:
                    obj.empresa = empresa
                    obj.criado_por = request.user
                obj.save()
                formset.instance = obj
                for item in formset.save(commit=False):
                    item.empresa = empresa
                    item.venda = obj
                    item.save()
                for item in formset.deleted_objects:
                    item.delete()
            messages.success(request, f"Venda #{obj.numero} salva.")
            return redirect("vendas:detalhe", pk=obj.pk)
        form.add_error(None, erro)

    return render(request, "vendas/form.html", {
        "form": form,
        "formset": formset,
        "venda": venda,
        "titulo": f"Venda #{venda.numero}" if venda else "Nova venda",
    })


@login_required
@requer_empresa
@requer_permissao("vendas", ESCRITA)
def nova(request):
    return _formulario(request)


@login_required
@requer_empresa
@requer_permissao("vendas", ESCRITA)
def editar(request, pk):
    venda = get_object_or_404(Venda, pk=pk, empresa=request.empresa)
    if not venda.editavel:
        messages.error(request, "Só é possível editar orçamentos.")
        return redirect("vendas:detalhe", pk=venda.pk)
    return _formulario(request, venda)


def _render_detalhe(request, venda, faturamento_form=None):
    return render(request, "vendas/detalhe.html", {
        "venda": venda,
        "itens": venda.itens.all(),
        "cobrancas": venda.lancamentos.select_related("categoria").order_by("vencimento", "id"),
        "faturamento_form": faturamento_form or FaturamentoForm(empresa=request.empresa),
        "pode_editar": pode(request.membro, "vendas", ESCRITA),
        "pode_financeiro": _pode_financeiro(request),
    })


@login_required
@requer_empresa
@requer_permissao("vendas", LEITURA)
def detalhe(request, pk):
    venda = get_object_or_404(Venda.objects.select_related("pessoa"), pk=pk, empresa=request.empresa)
    return _render_detalhe(request, venda)


@login_required
@requer_empresa
@requer_permissao("vendas", ESCRITA)
@require_POST
def aprovar(request, pk):
    venda = get_object_or_404(Venda, pk=pk, empresa=request.empresa)
    try:
        services.aprovar(venda)
        messages.success(request, f"Venda #{venda.numero} aprovada.")
    except ValueError as erro:
        messages.error(request, str(erro))
    return redirect("vendas:detalhe", pk=venda.pk)


@login_required
@requer_empresa
@requer_permissao("vendas", ESCRITA)
@require_POST
def cancelar(request, pk):
    venda = get_object_or_404(Venda, pk=pk, empresa=request.empresa)
    try:
        services.cancelar(venda)
        messages.success(request, f"Venda #{venda.numero} cancelada.")
    except ValueError as erro:
        messages.error(request, str(erro))
    return redirect("vendas:detalhe", pk=venda.pk)


@login_required
@requer_empresa
@requer_permissao("vendas", ESCRITA)
@require_POST
def faturar(request, pk):
    if not _pode_financeiro(request):
        raise PermissionDenied
    venda = get_object_or_404(Venda.objects.select_related("pessoa"), pk=pk, empresa=request.empresa)
    form = FaturamentoForm(request.POST, empresa=request.empresa)
    if not form.is_valid():
        return _render_detalhe(request, venda, faturamento_form=form)
    try:
        services.faturar(
            venda,
            form.cleaned_data["parcelas"],
            form.cleaned_data["primeiro_vencimento"],
            form.cleaned_data["categoria"],
            request.user,
        )
    except ValueError as erro:
        messages.error(request, str(erro))
        return redirect("vendas:detalhe", pk=venda.pk)
    messages.success(request, f"Venda #{venda.numero} faturada em {form.cleaned_data['parcelas']} cobrança(s).")
    return redirect(reverse("vendas:detalhe", args=[venda.pk]))
