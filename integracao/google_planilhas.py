"""Leitura de abas do Google Sheets com uma conta de serviço (somente leitura).

A conta de serviço precisa estar em GOOGLE_SERVICE_ACCOUNT_JSON (o JSON completo) e
ter acesso de leitor à planilha, pelo e-mail que aparece no próprio JSON (client_email).
"""
import json
import os
import re
from urllib.parse import quote

import requests
from google.auth.transport.requests import Request
from google.oauth2 import service_account

ESCOPO = "https://www.googleapis.com/auth/spreadsheets.readonly"


class ErroPlanilha(Exception):
    pass


def extrair_id(texto: str) -> str:
    """Aceita o ID puro ou o link completo da planilha."""
    texto = (texto or "").strip()
    m = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", texto)
    if m:
        return m.group(1)
    return texto


def montar_intervalo(aba: str, intervalo: str = "") -> str:
    """Ex.: ('Contas_Pagar_Receber', 'A11:G') -> "Contas_Pagar_Receber!A11:G"."""
    return f"{aba}!{intervalo.strip().upper()}" if intervalo.strip() else aba


def ler_aba(spreadsheet_id: str, aba: str, intervalo: str = ""):
    """Retorna as linhas do intervalo (ou da aba inteira) como listas de texto. A primeira linha é o cabeçalho."""
    bruto = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    if not bruto:
        raise ErroPlanilha("A conta de serviço do Google não está configurada no servidor.")
    try:
        # strict=False aceita quebras de linha reais dentro da chave privada, caso o painel tenha convertido os "\\n".
        info = json.loads(bruto.strip(), strict=False)
        credenciais = service_account.Credentials.from_service_account_info(info, scopes=[ESCOPO])
        credenciais.refresh(Request())
    except Exception as exc:  # noqa: BLE001 - qualquer falha de credencial vira mensagem clara
        raise ErroPlanilha(f"Não foi possível autenticar no Google: {exc}") from exc

    faixa = montar_intervalo(aba, intervalo)
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values/{quote(faixa, safe='')}"
    resposta = requests.get(
        url,
        headers={"Authorization": f"Bearer {credenciais.token}"},
        params={"valueRenderOption": "FORMATTED_VALUE"},
        timeout=60,
    )
    if resposta.status_code == 403:
        raise ErroPlanilha("Sem permissão. Compartilhe a planilha com o e-mail da conta de serviço, como leitor.")
    if resposta.status_code == 404:
        raise ErroPlanilha("Planilha ou aba não encontrada. Confira o ID e o nome da aba.")
    if resposta.status_code != 200:
        raise ErroPlanilha(f"Erro do Google Sheets ({resposta.status_code}).")
    return resposta.json().get("values", [])
