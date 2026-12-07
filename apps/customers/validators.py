import re


def only_digits(value):
    return re.sub(r"\D", "", value or "")


def is_valid_cpf(cpf):
    """Valida CPF (11 dígitos, dígitos verificadores, rejeita sequências repetidas)."""
    cpf = only_digits(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    for size in (9, 10):
        total = sum(int(cpf[i]) * (size + 1 - i) for i in range(size))
        if (total * 10 % 11) % 10 != int(cpf[size]):
            return False
    return True
