from django import forms

from financeiro.models import ContaBancaria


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
