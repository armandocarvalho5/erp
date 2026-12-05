import re

from django import forms

from .google_planilhas import extrair_id
from .models import ConexaoPlanilha


class ConexaoForm(forms.ModelForm):
    link = forms.CharField(
        label="Link ou ID da planilha",
        help_text="Cole o link completo da planilha do Google Sheets.",
    )

    class Meta:
        model = ConexaoPlanilha
        fields = ["nome", "aba", "intervalo", "ativa"]

    def clean_intervalo(self):
        intervalo = (self.cleaned_data.get("intervalo") or "").strip().upper()
        if intervalo and not re.fullmatch(r"[A-Z]{1,3}\d+:[A-Z]{1,3}(\d+)?", intervalo):
            raise forms.ValidationError("Use o formato A11:G (coluna e linha do cabeçalho, até a última coluna).")
        return intervalo

    def clean_link(self):
        spreadsheet_id = extrair_id(self.cleaned_data["link"])
        if not spreadsheet_id:
            raise forms.ValidationError("Informe o link da planilha.")
        return spreadsheet_id

    def save(self, commit=True):
        conexao = super().save(commit=False)
        conexao.spreadsheet_id = self.cleaned_data["link"]
        if commit:
            conexao.save()
        return conexao
