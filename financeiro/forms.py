from django import forms

from .models import Categoria, ContaBancaria, Lancamento


class LancamentoForm(forms.ModelForm):
    class Meta:
        model = Lancamento
        fields = ["descricao", "tipo", "valor", "data", "vencimento", "categoria", "conta", "favorecido"]
        widgets = {
            "data": forms.DateInput(attrs={"type": "date"}),
            "vencimento": forms.DateInput(attrs={"type": "date"}),
        }
        labels = {"data": "Data de competência", "favorecido": "Cliente / fornecedor"}

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].queryset = Categoria.objects.da_empresa(empresa)
        self.fields["conta"].queryset = ContaBancaria.objects.da_empresa(empresa).filter(ativa=True)
        self.fields["categoria"].required = False
        self.fields["conta"].required = False

    def clean(self):
        dados = super().clean()
        categoria = dados.get("categoria")
        tipo = dados.get("tipo")
        if categoria and tipo and categoria.tipo != tipo:
            self.add_error("categoria", "A categoria não corresponde ao tipo do lançamento.")
        return dados


class BaixaForm(forms.Form):
    data_pagamento = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), label="Data do pagamento")
    conta = forms.ModelChoiceField(queryset=ContaBancaria.objects.none(), required=False, label="Conta")

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["conta"].queryset = ContaBancaria.objects.da_empresa(empresa).filter(ativa=True)


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ["nome", "tipo"]
        labels = {"nome": "Nome"}


class ContaBancariaForm(forms.ModelForm):
    class Meta:
        model = ContaBancaria
        fields = ["nome", "saldo_inicial"]
        labels = {"nome": "Nome da conta", "saldo_inicial": "Saldo inicial (R$)"}
