"""Matriz de perfis x módulos. Níveis: NENHUM < LEITURA < ESCRITA.

Para perfis personalizados no futuro, basta trocar esta matriz por um modelo
no banco com a mesma estrutura (perfil -> {modulo: nível}).
"""

NENHUM = 0
LEITURA = 1
ESCRITA = 2

NIVEIS = {"nenhum": NENHUM, "leitura": LEITURA, "escrita": ESCRITA}

MODULOS = [
    "cadastros",
    "vendas",
    "financeiro",
    "conciliacao",
    "estoque",
    "relatorios",
    "configuracoes",
]

PERFIS = {
    "administrador": "Administrador",
    "financeiro": "Financeiro",
    "vendas": "Vendas",
    "contador": "Contador",
    "gestao": "Gestão",
}

_MATRIZ = {
    "administrador": {m: ESCRITA for m in MODULOS},
    "financeiro": {
        "cadastros": LEITURA,
        "vendas": LEITURA,
        "financeiro": ESCRITA,
        "conciliacao": ESCRITA,
        "estoque": NENHUM,
        "relatorios": LEITURA,
        "configuracoes": NENHUM,
    },
    "vendas": {
        "cadastros": ESCRITA,
        "vendas": ESCRITA,
        "financeiro": NENHUM,
        "conciliacao": NENHUM,
        "estoque": LEITURA,
        "relatorios": NENHUM,
        "configuracoes": NENHUM,
    },
    "contador": {
        "cadastros": LEITURA,
        "vendas": LEITURA,
        "financeiro": LEITURA,
        "conciliacao": LEITURA,
        "estoque": LEITURA,
        "relatorios": LEITURA,
        "configuracoes": NENHUM,
    },
    "gestao": {
        "cadastros": LEITURA,
        "vendas": LEITURA,
        "financeiro": LEITURA,
        "conciliacao": NENHUM,
        "estoque": LEITURA,
        "relatorios": LEITURA,
        "configuracoes": NENHUM,
    },
}


def nivel_do_perfil(perfil, modulo):
    return _MATRIZ.get(perfil, {}).get(modulo, NENHUM)


def pode(membro, modulo, nivel=LEITURA):
    if membro is None:
        return False
    return nivel_do_perfil(membro.perfil, modulo) >= nivel
