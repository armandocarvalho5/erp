"""Validação de CPF e CNPJ pelos dígitos verificadores."""
import re


def somente_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor or "")


def _digito(base, pesos):
    soma = sum(int(d) * p for d, p in zip(base, pesos))
    resto = soma % 11
    return 0 if resto < 2 else 11 - resto


def validar_cpf(digitos: str) -> bool:
    if len(digitos) != 11 or digitos == digitos[0] * 11:
        return False
    d1 = _digito(digitos[:9], range(10, 1, -1))
    d2 = _digito(digitos[:9] + str(d1), range(11, 1, -1))
    return digitos[-2:] == f"{d1}{d2}"


def validar_cnpj(digitos: str) -> bool:
    if len(digitos) != 14 or digitos == digitos[0] * 14:
        return False
    d1 = _digito(digitos[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    d2 = _digito(digitos[:12] + str(d1), [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return digitos[-2:] == f"{d1}{d2}"


def validar_documento(valor: str) -> str:
    """Retorna só os dígitos se o documento for um CPF ou CNPJ válido. Vazio é permitido."""
    digitos = somente_digitos(valor)
    if not digitos:
        return ""
    if len(digitos) == 11 and validar_cpf(digitos):
        return digitos
    if len(digitos) == 14 and validar_cnpj(digitos):
        return digitos
    raise ValueError("CPF ou CNPJ inválido.")
