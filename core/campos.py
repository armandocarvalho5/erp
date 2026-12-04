from decimal import Decimal

from django import forms


class DecimalBR(forms.DecimalField):
    """Aceita valores no formato brasileiro (1.500,00 ou 1500,00) e no formato com ponto (1500.00)."""

    def to_python(self, value):
        if isinstance(value, str):
            value = value.strip().replace("R$", "").replace(" ", "")
            if "," in value:
                value = value.replace(".", "").replace(",", ".")
        return super().to_python(value)


def valor_monetario(**kwargs):
    kwargs.setdefault("max_digits", 12)
    kwargs.setdefault("decimal_places", 2)
    kwargs.setdefault("min_value", Decimal("0.01"))
    return DecimalBR(**kwargs)
