"""Extrai do texto livre o que o solicitante informou. Determinístico; o LLM só entra quando isto falha.

A saída é a mesma estrutura que agente/llm.py devolve, então os dois caminhos são intercambiáveis.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta

from tratamento.normalizacao import normaliza_valor, sem_acento

MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
_MES = "|".join(MESES).replace("marco", "mar[cç]o")


@dataclass
class Extracao:
    fornecedor: str | None = None
    folha: bool = False
    data: date | None = None
    mes: int | None = None
    ano: int | None = None
    valor: int | None = None          # centavos
    valor_aproximado: bool = False
    tolerancia: int = 0               # centavos para mais ou para menos
    forma: str | None = None
    origem: str = "regras"

    def json(self) -> dict:
        d = asdict(self)
        d["data"] = self.data.isoformat() if self.data else None
        return d


def _data(texto: str, ref: datetime) -> dict:
    t = sem_acento(texto).lower()

    def monta(ano, mes, dia):
        try:
            d = date(ano, mes, dia)
            return {"data": d, "mes": d.month, "ano": d.year}
        except ValueError:
            return {}

    if m := re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t):
        return monta(int(m[1]), int(m[2]), int(m[3]))
    if m := re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\b", t):
        a = int(m[3])
        return monta(a if a > 99 else 2000 + a, int(m[2]), int(m[1]))
    if m := re.search(r"\b(\d{2})/(\d{4})\b", t):
        return {"mes": int(m[1]), "ano": int(m[2])} if 1 <= int(m[1]) <= 12 else {}
    sem_ano = None
    if m := re.search(r"\b(\d{1,2})/(\d{1,2})\b", t):
        sem_ano = (int(m[2]), int(m[1]))
    elif m := re.search(rf"\b(\d{{1,2}})[ºo]? de ({'|'.join(MESES)})\b", t):
        sem_ano = (MESES.index(m[2]) + 1, int(m[1]))
    if sem_ano:
        d = monta(ref.year, *sem_ano)
        return d if not d or d["data"] <= ref.date() else monta(ref.year - 1, *sem_ano)
    for palavra, dias in (("anteontem", 2), ("ontem", 1), ("hoje", 0)):
        if re.search(rf"\b{palavra}\b", t):
            d = ref.date() - timedelta(days=dias)
            return {"data": d, "mes": d.month, "ano": d.year}
    if m := re.search(rf"\b({'|'.join(MESES)})\b", t):
        mes = MESES.index(m[1]) + 1
        return {"mes": mes, "ano": ref.year if mes <= ref.month else ref.year - 1}
    return {}


def _valor(texto: str) -> dict:
    # "2 mil e 500" fica sem leitura aqui de propósito: melhor não ler do que ler 2.000
    if m := re.search(r"(\d+(?:[.,]\d+)?)\s*mil\b(?!\s+e\b)", texto, re.I):
        n = m[1].replace(",", ".")
        casas = len(n.split(".")[1]) if "." in n else 0
        # "15,4 mil" cobre 15.350 a 15.450: meia unidade da última casa informada
        return {"valor": round(float(n) * 100_000), "valor_aproximado": True, "tolerancia": round(50_000 / 10 ** casas)}
    if m := re.search(r"(?<![\d/-])(\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2})(?!\d)", texto):
        aprox = bool(re.search(r"(?i)\b(cerca de|uns|umas|aproximad\w*|por volta de|mais ou menos)\s*(R\$)?\s*$",
                               texto[:m.start()]))
        v = normaliza_valor(m[1])[0]
        return {"valor": v, "valor_aproximado": aprox, "tolerancia": round(v * 0.05) if aprox else 0}
    return {}


_FIM = (rf"(?=\s*(?:\(|\?|$|,\s*(?:feito|de \d|de (?:{_MES})|no valor|é urgente|uns)|\.(?:\s|$)"
        rf"|\s+(?:do|de|em) (?:\d|(?:{_MES})\b)|\s+(?:referente|paga|pago|que saiu|feito|no valor)\b))")
_PADROES = [
    rf"(?i:do fornecedor)\s+(.+?){_FIM}",
    rf"(?i:(?:\bpara (?:a |o )?|\bpra (?:a |o )?))(?=[A-ZÀ-Ú])(.+?){_FIM}",
    rf"(?i:(?:comprovante|pagamento) d[ao])\s+(?=[A-ZÀ-Ú])(.+?){_FIM}",
]


def _fornecedor(texto: str) -> str | None:
    for p in _PADROES:
        if m := re.search(p, texto):
            return m[1].strip(" ,;")
    return None


def extrai(texto: str, ref: datetime) -> Extracao:
    e = Extracao(**_data(texto, ref), **_valor(texto))
    e.folha = bool(re.search(r"(?i)\bfolha( de pagamento)?\b|\bsal[aá]rios\b", texto))
    e.fornecedor = None if e.folha else _fornecedor(texto)
    if m := re.search(r"(?i)\b(pix|ted|boleto)\b", texto):
        e.forma = m[1].upper()
    return e
