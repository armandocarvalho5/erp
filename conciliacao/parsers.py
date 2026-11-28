"""Leitura de extratos bancários em OFX (SGML ou XML) e CSV."""
import csv
import io
import re
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation


class ErroDeImportacao(ValueError):
    pass


def _decodificar(conteudo: bytes) -> str:
    for codificacao in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return conteudo.decode(codificacao)
        except UnicodeDecodeError:
            continue
    raise ErroDeImportacao("Não foi possível ler o arquivo. Verifique a codificação.")


def _valor_decimal(texto: str) -> Decimal:
    limpo = texto.replace("R$", "").replace(" ", "").strip()
    if "," in limpo and "." in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")
    try:
        return Decimal(limpo)
    except InvalidOperation as exc:
        raise ErroDeImportacao(f"Valor inválido: {texto!r}") from exc


def _data_ofx(texto: str):
    try:
        return datetime.strptime(texto[:8], "%Y%m%d").date()
    except ValueError as exc:
        raise ErroDeImportacao(f"Data inválida no OFX: {texto!r}") from exc


def _tag(bloco: str, nome: str) -> str:
    m = re.search(rf"<{nome}>([^<\r\n]*)", bloco, re.IGNORECASE)
    return m.group(1).strip() if m else ""


def parse_ofx(conteudo: bytes):
    texto = _decodificar(conteudo)
    if "<STMTTRN>" not in texto.upper():
        raise ErroDeImportacao("Nenhuma transação encontrada no arquivo OFX.")
    partes = re.split(r"<STMTTRN>", texto, flags=re.IGNORECASE)[1:]
    movimentos = []
    for parte in partes:
        bloco = re.split(r"</STMTTRN>|<STMTEND>|</BANKTRANLIST>", parte, maxsplit=1, flags=re.IGNORECASE)[0]
        data = _tag(bloco, "DTPOSTED")
        valor = _tag(bloco, "TRNAMT")
        if not data or not valor:
            continue
        descricao = _tag(bloco, "MEMO") or _tag(bloco, "NAME") or _tag(bloco, "TRNTYPE") or "Movimentação"
        movimentos.append({
            "data": _data_ofx(data),
            "valor": _valor_decimal(valor),
            "descricao": descricao[:200],
            "fitid": _tag(bloco, "FITID")[:100],
        })
    if not movimentos:
        raise ErroDeImportacao("Nenhuma transação válida encontrada no OFX.")
    return movimentos


def _normalizar_cabecalho(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", sem_acento.lower())


_COLUNAS_DATA = {"data", "date", "dt", "dtlancamento", "datamovimento"}
_COLUNAS_DESCRICAO = {"descricao", "historico", "memo", "lancamento", "description", "descr", "detalhe"}
_COLUNAS_VALOR = {"valor", "amount", "value", "quantia"}
_FORMATOS_DATA = ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%Y")


def _data_csv(texto: str):
    for formato in _FORMATOS_DATA:
        try:
            return datetime.strptime(texto.strip(), formato).date()
        except ValueError:
            continue
    raise ErroDeImportacao(f"Data inválida no CSV: {texto!r}")


def parse_csv(conteudo: bytes):
    texto = _decodificar(conteudo)
    amostra = texto[:2048]
    try:
        dialeto = csv.Sniffer().sniff(amostra, delimiters=";,\t")
    except csv.Error:
        dialeto = csv.excel
    leitor = csv.reader(io.StringIO(texto), dialeto)
    linhas = [linha for linha in leitor if any(c.strip() for c in linha)]
    if len(linhas) < 2:
        raise ErroDeImportacao("O CSV precisa ter um cabeçalho e pelo menos uma linha.")

    cabecalho = [_normalizar_cabecalho(c) for c in linhas[0]]

    def achar(conjunto):
        for i, nome in enumerate(cabecalho):
            if nome in conjunto:
                return i
        return None

    i_data, i_desc, i_valor = achar(_COLUNAS_DATA), achar(_COLUNAS_DESCRICAO), achar(_COLUNAS_VALOR)
    if i_data is None or i_valor is None:
        raise ErroDeImportacao("O CSV precisa das colunas de data e valor no cabeçalho.")

    movimentos = []
    for linha in linhas[1:]:
        if len(linha) <= max(i_data, i_valor):
            continue
        descricao = linha[i_desc].strip() if i_desc is not None and i_desc < len(linha) else ""
        movimentos.append({
            "data": _data_csv(linha[i_data]),
            "valor": _valor_decimal(linha[i_valor]),
            "descricao": (descricao or "Movimentação")[:200],
            "fitid": "",
        })
    if not movimentos:
        raise ErroDeImportacao("Nenhuma linha válida encontrada no CSV.")
    return movimentos


def ler_extrato(nome_arquivo: str, conteudo: bytes):
    nome = (nome_arquivo or "").lower()
    if nome.endswith(".ofx") or nome.endswith(".qfx"):
        return parse_ofx(conteudo)
    if nome.endswith(".csv"):
        return parse_csv(conteudo)
    # Sem extensão reconhecida: tenta OFX pelo conteúdo, depois CSV.
    if b"<STMTTRN>" in conteudo.upper():
        return parse_ofx(conteudo)
    return parse_csv(conteudo)
