from decimal import Decimal

from django import forms


def normalizar_decimal_br(valor):
    """Converte texto em formato brasileiro (1.500,00) ou com ponto (1500.00) para string decimal."""
    if isinstance(valor, str):
        valor = valor.strip().replace("R$", "").replace(" ", "")
        if "," in valor:
            valor = valor.replace(".", "").replace(",", ".")
    return valor


class DecimalBR(forms.DecimalField):
    """Aceita valores no formato brasileiro (1.500,00 ou 1500,00) e no formato com ponto (1500.00)."""

    def to_python(self, value):
        return super().to_python(normalizar_decimal_br(value))


def valor_monetario(**kwargs):
    kwargs.setdefault("max_digits", 12)
    kwargs.setdefault("decimal_places", 2)
    kwargs.setdefault("min_value", Decimal("0.01"))
    return DecimalBR(**kwargs)
