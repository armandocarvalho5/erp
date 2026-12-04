from datetime import date

from django import forms

from core.campos import DecimalBR, valor_monetario

from .models import ENTRADA, SAIDA, TIPOS_MOVIMENTO, Produto


class ProdutoForm(forms.ModelForm):
    preco_venda = valor_monetario(label="Preço de venda (R$)", min_value=None, required=False)

    class Meta:
        model = Produto
        fields = ["nome", "codigo", "unidade", "preco_venda", "controla_estoque", "ativo"]
        labels = {"codigo": "Código (opcional)"}


class MovimentoForm(forms.Form):
    tipo = forms.ChoiceField(choices=[(ENTRADA, "Entrada"), (SAIDA, "Saída")], label="Tipo")
    quantidade = DecimalBR(max_digits=10, decimal_places=2, min_value=0.01, label="Quantidade")
    data = forms.DateField(label="Data", initial=date.today, widget=forms.DateInput(attrs={"type": "date"}))
    motivo = forms.CharField(max_length=200, required=False, label="Motivo")
