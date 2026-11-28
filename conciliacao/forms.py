from django import forms

from cadastros.models import Pessoa
from financeiro.models import Categoria, ContaBancaria


class ImportacaoForm(forms.Form):
    conta = forms.ModelChoiceField(queryset=ContaBancaria.objects.none(), label="Conta bancária")
    arquivo = forms.FileField(label="Extrato (OFX ou CSV)")

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["conta"].queryset = ContaBancaria.objects.da_empresa(empresa).filter(ativa=True)

    def clean_arquivo(self):
        arquivo = self.cleaned_data["arquivo"]
        if arquivo.size > 5 * 1024 * 1024:
            raise forms.ValidationError("O arquivo deve ter no máximo 5 MB.")
        if not arquivo.name.lower().endswith((".ofx", ".qfx", ".csv")):
            raise forms.ValidationError("Envie um arquivo .ofx, .qfx ou .csv.")
        return arquivo


class LancamentoDoMovimentoForm(forms.Form):
    descricao = forms.CharField(max_length=200, label="Descrição")
    categoria = forms.ModelChoiceField(queryset=Categoria.objects.none(), required=False, label="Categoria")
    pessoa = forms.ModelChoiceField(queryset=Pessoa.objects.none(), required=False, label="Cliente / fornecedor")

    def __init__(self, *args, empresa, tipo, **kwargs):
        super().__init__(*args, **kwargs)
        self.tipo = tipo
        self.fields["categoria"].queryset = Categoria.objects.da_empresa(empresa).filter(tipo=tipo)
        self.fields["pessoa"].queryset = Pessoa.objects.da_empresa(empresa).filter(ativo=True)

    def clean_pessoa(self):
        pessoa = self.cleaned_data.get("pessoa")
        if pessoa:
            if self.tipo == "receita" and not pessoa.aceita_receita:
                raise forms.ValidationError(f"{pessoa.nome} não está cadastrado como cliente.")
            if self.tipo == "despesa" and not pessoa.aceita_despesa:
                raise forms.ValidationError(f"{pessoa.nome} não está cadastrado como fornecedor.")
        return pessoa
