import hmac
import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from core.decorators import requer_empresa, requer_permissao
from core.permissoes import ESCRITA, LEITURA

from . import sincronizacao
from .forms import ConexaoForm
from .models import ConexaoPlanilha


@login_required
@requer_empresa
@requer_permissao("financeiro", LEITURA)
def lista(request):
    conexoes = ConexaoPlanilha.objects.da_empresa(request.empresa)
    pode_editar = request.membro.perfil in ("administrador", "financeiro")
    return render(request, "integracao/lista.html", {"conexoes": conexoes, "pode_editar": pode_editar})


@login_required
@requer_empresa
@requer_permissao("financeiro", ESCRITA)
def nova(request):
    form = ConexaoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        conexao = form.save(commit=False)
        conexao.empresa = request.empresa
        conexao.save()
        messages.success(request, "Planilha conectada. Clique em Sincronizar agora para trazer os lançamentos.")
        return redirect("integracao:lista")
    return render(request, "integracao/form.html", {"form": form})


@login_required
@requer_empresa
@requer_permissao("financeiro", ESCRITA)
@require_POST
def sincronizar(request, pk):
    conexao = get_object_or_404(ConexaoPlanilha.objects.da_empresa(request.empresa), pk=pk)
    resultado = sincronizacao.executar(conexao)
    if resultado["ok"]:
        messages.success(request, f"Sincronizado: {conexao.ultimo_resultado}.")
    else:
        messages.error(request, resultado["erro"])
    return redirect("integracao:lista")


@require_GET
def cron(request):
    """Sincroniza todas as planilhas ativas. Chamado por um agendador externo (ex.: a cada hora)."""
    esperado = os.environ.get("INTEGRACAO_TOKEN", "")
    recebido = request.GET.get("token", "")
    if not esperado or not hmac.compare_digest(recebido, esperado):
        return HttpResponseForbidden("Token inválido.")
    linhas = []
    for conexao in ConexaoPlanilha.objects.filter(ativa=True).select_related("empresa"):
        resultado = sincronizacao.executar(conexao)
        status = conexao.ultimo_resultado if resultado["ok"] else resultado["erro"]
        linhas.append(f"{conexao.empresa.nome} / {conexao.nome}: {status}")
    return HttpResponse("\n".join(linhas) or "Nenhuma planilha ativa.", content_type="text/plain; charset=utf-8")
