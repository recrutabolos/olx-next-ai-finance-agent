"""Normalização campo a campo. Cada função devolve (valor_limpo, lista_de_defeitos).

Regra geral: nada é "adivinhado". O que não dá para ler vira None e fica sinalizado.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

MESES = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
         "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}


def corrige_mojibake(texto: str) -> tuple[str, bool]:
    """'TransferÃªncia' -> 'Transferência' (UTF-8 que foi lido como Latin-1)."""
    if "Ã" not in texto and "Â" not in texto:
        return texto, False
    for enc in ("cp1252", "latin-1"):
        try:
            novo = texto.encode(enc).decode("utf-8")
            return novo, novo != texto
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return texto, False


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def chave_nome(texto: str | None) -> str:
    """Forma canônica para comparar nomes: maiúscula, sem acento, sem pontuação."""
    t = sem_acento(corrige_mojibake(texto or "")[0]).upper()
    t = re.sub(r"\bS\s*\.?\s*A\s*\.?(?![A-Za-z0-9])", "SA", t)
    t = t.replace("&", " & ")
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9& ]", " ", t)).strip()


def normaliza_protocolo(v) -> tuple[str | None, list[str]]:
    if v is None or not str(v).strip():
        return None, ["protocolo_ausente"]
    s = str(v).strip().upper()
    m = re.fullmatch(r"PAG-?(\d{4})-?(\d{6})", s)
    if not m:
        return None, ["protocolo_invalido"]
    limpo = f"PAG-{m[1]}-{m[2]}"
    return limpo, []


def normaliza_data(v) -> tuple[date | None, list[str]]:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None, ["data_ausente"]
    if isinstance(v, datetime):
        return v.date(), []
    if isinstance(v, date):
        return v, []
    if isinstance(v, (int, float)):  # número serial do Excel
        return date(1899, 12, 30) + timedelta(days=int(v)), ["data_serial_excel"]
    s = str(v).strip().lower()
    try:
        if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s):
            return date(int(m[1]), int(m[2]), int(m[3])), []
        if m := re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s):
            return date(int(m[1]), int(m[2]), int(m[3])), []
        if m := re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s):
            return date(int(m[3]), int(m[2]), int(m[1])), []
        if m := re.fullmatch(r"(\d{2})/(\d{2})/(\d{2})", s):
            return date(2000 + int(m[3]), int(m[2]), int(m[1])), []
        if m := re.fullmatch(r"(\d{2})-([a-z]{3})-(\d{4})", s):
            return date(int(m[3]), MESES[m[2]], int(m[1])), []
    except (ValueError, KeyError):
        pass
    return None, ["data_invalida"]


def normaliza_valor(v) -> tuple[int | None, list[str]]:
    """Devolve centavos (int), para comparar valores sem erro de ponto flutuante."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None, ["valor_ausente"]
    if isinstance(v, (int, float)):
        cent = round(v * 100)
    else:
        s = re.sub(r"[R$\s ]", "", str(v))
        if not re.fullmatch(r"-?[\d.,]+", s):
            return None, ["valor_invalido"]
        if "," in s:                       # 1.234,56 ou 1234,56
            s = s.replace(".", "").replace(",", ".")
        elif s.count(".") > 1 or re.fullmatch(r"-?\d{1,3}\.\d{3}", s):
            s = s.replace(".", "")         # 1.234.567 ou 1.234 (milhar)
        cent = round(float(s) * 100)
    if cent < 0:
        return cent, ["valor_negativo"]
    return (cent, ["valor_zero"]) if cent == 0 else (cent, [])


def normaliza_cnpj(v) -> tuple[str | None, list[str]]:
    if v is None or not str(v).strip():
        return None, ["cnpj_ausente"]
    s = str(v).strip()
    defeitos = []
    if re.search(r"[Oo]", s):
        s = re.sub(r"[Oo]", "0", s)
        defeitos.append("cnpj_letra_no_lugar_de_digito")
    if re.search(r"\s", s):
        defeitos.append("cnpj_com_espaco")
    d = re.sub(r"\D", "", s)
    if len(d) != 14:
        return None, defeitos + ["cnpj_incompleto"]
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}", defeitos


def normaliza_cc(v, validos: set[str]) -> tuple[str | None, list[str]]:
    if v is None or not str(v).strip():
        return None, ["cc_ausente"]
    s = str(v).strip().upper()
    if s in validos:
        return s, []
    m = re.fullmatch(r"(?:CC)?[-\s]?([A-Z]{2,3})[-\s]?(\d{1,2})", s)
    if m:
        cand = f"CC-{m[1]}-{int(m[2]):02d}"
        if cand in validos:
            return cand, ["cc_formato_corrigido"]
    return None, ["cc_inexistente"]


def normaliza_forma(v) -> tuple[str | None, list[str]]:
    if v is None or not str(v).strip():
        return None, ["forma_ausente"]
    s, moji = corrige_mojibake(str(v))
    k = sem_acento(s).lower()
    forma = "PIX" if "pix" in k else "TED" if "ted" in k else "BOLETO" if k.strip().startswith("bol") else None
    return forma, (["texto_mojibake"] if moji else []) + ([] if forma else ["forma_invalida"])


def normaliza_via(v) -> int:
    m = re.search(r"\d", str(v)) if v is not None else None
    return int(m[0]) if m else 1


def mascara_conta(conta: str | None) -> str | None:
    """Regra 4: só os 4 últimos dígitos; código de barras nunca aparece."""
    if not conta:
        return None
    if conta.startswith("BOL:"):
        return "boleto (código omitido)"
    d = re.sub(r"\D", "", conta)
    return f"****{d[-4:]}" if len(d) >= 4 else "****"
