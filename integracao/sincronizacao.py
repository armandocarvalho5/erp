"""Transforma linhas de planilha em lançamentos do financeiro, sem duplicar.

Regras:
- Cada linha tem um ID único. A primeira vez cria o lançamento; depois só atualiza
  se algum campo da linha mudou (comparação por assinatura).
- Linhas removidas da planilha NÃO apagam lançamentos: são apenas contadas como ausentes.
- Uma linha com erro é ignorada e registrada; as demais continuam.
- Se faltar uma coluna obrigatória no cabeçalho, nada é alterado.
"""
import hashlib
import re
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction

from cadastros.models import Pessoa
from core.campos import normalizar_decimal_br
from financeiro.models import Categoria, Lancamento

from .google_planilhas import ErroPlanilha, ler_aba
from .models import LinhaPlanilha

# Campo interno -> nomes aceitos no cabeçalho (já normalizados: minúsculas, sem acento, sem símbolos)
SINONIMOS = {
    "id": ["id", "codigo", "identificador", "idlancamento"],
    "descricao": ["descricao", "historico", "lancamento", "descr"],
    "tipo": ["tipo", "natureza"],
    "valor": ["valor", "valorr", "valorrs"],
    "data": ["data", "datacompetencia", "competencia", "dataemissao"],
    "vencimento": ["vencimento", "datavencimento", "vence"],
    "situacao": ["situacao", "status"],
    "data_pagamento": ["datapagamento", "datapagto", "datarecebimento", "pagoem", "datarecebto"],
    "categoria": ["categoria", "categoriaobs"],
    "pessoa": ["clientefornecedor", "cliente", "fornecedor", "favorecido", "pessoa"],
}
OBRIGATORIOS = ["id", "descricao", "tipo", "valor", "vencimento"]
VALORES_RECEITA = {"receita", "entrada", "recebimento", "areceber", "receber", "credito"}
VALORES_DESPESA = {"despesa", "saida", "pagamento", "apagar", "pagar", "debito", "custo"}
VALORES_PAGO = {"pago", "recebido", "baixado", "quitado", "paga", "sim"}
FORMATOS_DATA = ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%Y")


class ErroSincronizacao(Exception):
    pass


def normalizar_cabecalho(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())


def mapear_colunas(cabecalho):
    """Retorna {campo_interno: indice}. Erra se faltar coluna obrigatória."""
    normalizados = [normalizar_cabecalho(c) for c in cabecalho]
    mapa = {}
    for campo, nomes in SINONIMOS.items():
        for nome in nomes:
            if nome in normalizados:
                mapa[campo] = normalizados.index(nome)
                break
    faltando = [c for c in OBRIGATORIOS if c not in mapa]
    if faltando:
        raise ErroSincronizacao(
            "Colunas obrigatórias não encontradas no cabeçalho: " + ", ".join(faltando)
            + ". Verifique os nomes na primeira linha da aba."
        )
    return mapa


def _data(texto):
    texto = (texto or "").strip()
    if not texto:
        return None
    for formato in FORMATOS_DATA:
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ValueError(f"data inválida: {texto!r}")


def _valor(texto):
    try:
        valor = Decimal(normalizar_decimal_br(texto or "").replace("%", ""))
    except (InvalidOperation, TypeError) as exc:
        raise ValueError(f"valor inválido: {texto!r}") from exc
    if valor <= 0:
        raise ValueError(f"valor precisa ser maior que zero: {texto!r}")
    return valor.quantize(Decimal("0.01"))


def _tipo(texto):
    chave = normalizar_cabecalho(texto)
    if chave in VALORES_RECEITA:
        return Categoria.RECEITA
    if chave in VALORES_DESPESA:
        return Categoria.DESPESA
    raise ValueError(f"tipo inválido: {texto!r} (use Receita ou Despesa)")


def _lido(linha, mapa, campo):
    i = mapa.get(campo)
    if i is None or i >= len(linha):
        return ""
    return str(linha[i]).strip()


def _assinatura(campos):
    base = "|".join(str(campos[k]) for k in sorted(campos))
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def _chave_nome(texto):
    """Compara nomes sem diferença de maiúsculas, acentos ou espaços extras."""
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def _categoria(empresa, nome, tipo):
    if not nome:
        return None
    chave = _chave_nome(nome)
    for existente in Categoria.objects.da_empresa(empresa).filter(tipo=tipo):
        if _chave_nome(existente.nome) == chave:
            return existente
    return Categoria.objects.create(empresa=empresa, nome=nome[:100], tipo=tipo)


def _pessoa(empresa, nome, tipo):
    if not nome:
        return None
    chave = _chave_nome(nome)
    for existente in Pessoa.objects.da_empresa(empresa):
        if _chave_nome(existente.nome) == chave:
            return existente
    papel = Pessoa.CLIENTE if tipo == Categoria.RECEITA else Pessoa.FORNECEDOR
    return Pessoa.objects.create(empresa=empresa, nome=nome[:150], tipo=papel)


def sincronizar(conexao, cabecalho, linhas):
    """Aplica as linhas da planilha. Retorna um resumo com contagens e erros por linha."""
    mapa = mapear_colunas(cabecalho)
    resumo = {"criados": 0, "atualizados": 0, "sem_mudanca": 0, "ignoradas": 0, "erros": [], "ausentes": 0}
    vistos = set()
    empresa = conexao.empresa

    for numero, linha in enumerate(linhas, start=2):  # linha 1 é o cabeçalho
        if not any(str(c).strip() for c in linha):
            continue
        id_externo = _lido(linha, mapa, "id")
        if not id_externo:
            resumo["ignoradas"] += 1
            continue
        vistos.add(id_externo)  # a linha continua existindo na planilha, mesmo com erro
        try:
            dados = _ler_linha(linha, mapa)
        except ValueError as exc:
            resumo["erros"].append(f"Linha {numero} (ID {id_externo}): {exc}")
            continue
        assinatura = _assinatura(dados)
        with transaction.atomic():
            _aplicar(conexao, empresa, id_externo, dados, assinatura, resumo)

    resumo["ausentes"] = conexao.linhas.exclude(id_externo__in=vistos).count()
    return resumo


def _ler_linha(linha, mapa):
    tipo = _tipo(_lido(linha, mapa, "tipo"))
    valor = _valor(_lido(linha, mapa, "valor"))
    vencimento = _data(_lido(linha, mapa, "vencimento"))
    if vencimento is None:
        raise ValueError("vencimento é obrigatório")
    competencia = _data(_lido(linha, mapa, "data")) or vencimento
    descricao = _lido(linha, mapa, "descricao")
    if not descricao:
        raise ValueError("descrição é obrigatória")
    situacao_texto = normalizar_cabecalho(_lido(linha, mapa, "situacao"))
    pago = situacao_texto in VALORES_PAGO
    data_pagamento = _data(_lido(linha, mapa, "data_pagamento")) if pago else None
    if pago and data_pagamento is None:
        data_pagamento = vencimento
    return {
        "descricao": descricao[:200],
        "tipo": tipo,
        "valor": str(valor),
        "vencimento": vencimento.isoformat(),
        "data": competencia.isoformat(),
        "situacao": Lancamento.PAGO if pago else Lancamento.ABERTO,
        "data_pagamento": data_pagamento.isoformat() if data_pagamento else "",
        "categoria": _lido(linha, mapa, "categoria")[:100],
        "pessoa": _lido(linha, mapa, "pessoa")[:150],
    }


def _aplicar(conexao, empresa, id_externo, dados, assinatura, resumo):
    vinculo = LinhaPlanilha.objects.filter(conexao=conexao, id_externo=id_externo).select_related("lancamento").first()
    if vinculo and vinculo.assinatura == assinatura and vinculo.lancamento_id:
        resumo["sem_mudanca"] += 1
        return

    categoria = _categoria(empresa, dados["categoria"], dados["tipo"])
    pessoa = _pessoa(empresa, dados["pessoa"], dados["tipo"])
    campos = {
        "descricao": dados["descricao"],
        "tipo": dados["tipo"],
        "valor": Decimal(dados["valor"]),
        "data": datetime.fromisoformat(dados["data"]).date(),
        "vencimento": datetime.fromisoformat(dados["vencimento"]).date(),
        "situacao": dados["situacao"],
        "data_pagamento": datetime.fromisoformat(dados["data_pagamento"]).date() if dados["data_pagamento"] else None,
        "categoria": categoria,
        "pessoa": pessoa,
    }

    if vinculo and vinculo.lancamento_id:
        lancamento = vinculo.lancamento
        for campo, valor in campos.items():
            setattr(lancamento, campo, valor)
        lancamento.save()
        resumo["atualizados"] += 1
    else:
        lancamento = Lancamento.objects.create(empresa=empresa, **campos)
        resumo["criados"] += 1

    if vinculo:
        vinculo.lancamento = lancamento
        vinculo.assinatura = assinatura
        vinculo.save()
    else:
        LinhaPlanilha.objects.create(
            empresa=empresa, conexao=conexao, id_externo=id_externo,
            assinatura=assinatura, lancamento=lancamento,
        )


def executar(conexao):
    """Lê a aba no Google e aplica no financeiro. Guarda o resultado na própria conexão."""
    from django.utils import timezone

    try:
        valores = ler_aba(conexao.spreadsheet_id, conexao.aba, conexao.intervalo)
        if not valores:
            raise ErroSincronizacao("A aba está vazia. A primeira linha precisa ter os nomes das colunas.")
        resumo = sincronizar(conexao, valores[0], valores[1:])
    except (ErroPlanilha, ErroSincronizacao) as exc:
        conexao.ultimo_erro = str(exc)
        conexao.ultimo_resultado = ""
        conexao.ultima_sincronizacao = timezone.now()
        conexao.save(update_fields=["ultimo_erro", "ultimo_resultado", "ultima_sincronizacao"])
        return {"ok": False, "erro": str(exc)}

    partes = [
        f"{resumo['criados']} novos",
        f"{resumo['atualizados']} atualizados",
        f"{resumo['sem_mudanca']} sem mudança",
    ]
    if resumo["ausentes"]:
        partes.append(f"{resumo['ausentes']} não estão mais na planilha (não apagados)")
    if resumo["erros"]:
        partes.append(f"{len(resumo['erros'])} com erro")
    conexao.ultimo_resultado = ", ".join(partes)
    conexao.ultimo_erro = "\n".join(resumo["erros"][:50])
    conexao.ultima_sincronizacao = timezone.now()
    conexao.save(update_fields=["ultimo_resultado", "ultimo_erro", "ultima_sincronizacao"])
    return {"ok": True, "resumo": resumo}
