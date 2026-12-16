"""Carrega centros de custo, fornecedores e solicitantes."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import openpyxl

from .normalizacao import chave_nome

CC_FOLHA = "CC-RH-02"


@dataclass
class Cadastros:
    cc_area: dict[str, str]                       # CC -> área dona
    fornecedores: dict[str, tuple[str, str]]      # cnpj -> (razão social, cc padrão)
    solicitantes_email: dict[str, dict]
    solicitantes_slack: dict[str, dict]
    cnpj_por_nome: dict[str, str] = field(default_factory=dict)
    cnpj_por_raiz: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        self.cnpj_por_nome = {chave_nome(n): c for c, (n, _) in self.fornecedores.items()}
        self.cnpj_por_raiz = {"".join(filter(str.isdigit, c))[:8]: c for c in self.fornecedores}


def carrega(base: Path) -> Cadastros:
    wb = openpyxl.load_workbook(base / "centros_de_custo.xlsx", read_only=True, data_only=True)
    linhas = lambda aba: list(wb[aba].iter_rows(min_row=2, values_only=True))
    sol = [dict(nome=n, email=e.lower(), area=a, id_slack=s) for n, e, a, s in linhas("solicitantes")]
    return Cadastros(
        cc_area={r[0]: r[2] for r in linhas("centros_de_custo")},
        fornecedores={r[1]: (r[0], r[2]) for r in linhas("fornecedores")},
        solicitantes_email={s["email"]: s for s in sol},
        solicitantes_slack={s["id_slack"]: s for s in sol},
    )
