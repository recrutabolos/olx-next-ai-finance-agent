"""Base em miniatura, toda inventada para os testes. Nenhum dado do case entra no repositório."""
from datetime import date

import openpyxl
import pytest

from agente.motor import Motor
from tratamento.cadastros import carrega

FORN = [("Padaria Lua Cheia Ltda", "99.900.001/0001-00", "CC-MKT-01"),
        ("Padaria Lua Cheia EPP", "99.900.002/0001-00", "CC-TEC-01"),
        ("Oficina Trovão S.A.", "99.900.003/0001-00", "CC-TEC-01"),
        ("Folha de pagamento - Colaboradores", "99.122.222/0001-00", "CC-RH-02")]


@pytest.fixture
def base(tmp_path):
    wb = openpyxl.Workbook()
    abas = {
        "centros_de_custo": [("codigo", "descricao", "area_dona", "restrito"), ("CC-MKT-01", "x", "Marketing", "não"),
                             ("CC-TEC-01", "x", "Tech", "não"), ("CC-RH-02", "Folha", "RH", "sim")],
        "fornecedores": [("razao_social", "cnpj", "centro_custo_padrao"), *FORN],
        "solicitantes": [("nome", "email", "area", "id_slack"), ("Ana Mar", "ana@x.example", "Marketing", "U1"),
                         ("Téo Cruz", "teo@x.example", "Tech", "U2"), ("Rita Lins", "rita@x.example", "RH", "U3"),
                         ("Fred Luz", "fred@x.example", "Finanças", "U4")],
    }
    wb.remove(wb.active)
    for nome, linhas in abas.items():
        ws = wb.create_sheet(nome)
        for l in linhas:
            ws.append(l)
    wb.save(tmp_path / "centros_de_custo.xlsx")
    return tmp_path


def pag(n, cnpj, d, valor, cc="CC-MKT-01", area="Marketing", **k):
    nome = next(f for f, c, _ in FORN if c == cnpj)
    p = dict(protocolo=f"PAG-2026-{n:06d}", fornecedor_id=cnpj, fornecedor=nome, data=d, valor=valor, valor_lido=valor,
             cc=cc, area_dona=area, cc_origem="registro", data_origem="lida", via=1, defeitos=[], arquivo="a.xml", forma="PIX")
    return {**p, **k}


@pytest.fixture
def motor(base):
    L, E, O, F = (c for _, c, _ in FORN)
    pags = [
        pag(1, L, date(2026, 5, 4), 100_000), pag(2, L, date(2026, 5, 20), 250_050), pag(3, L, date(2026, 7, 1), 99_900),
        pag(4, E, date(2026, 5, 4), 100_000, "CC-TEC-01", "Tech"),
        pag(5, O, date(2026, 8, 3), 12_345_600, "CC-TEC-01", "Tech", defeitos=["valor_suspeito_x100"]),
        pag(6, O, date(2026, 8, 9), None, "CC-TEC-01", "Tech", valor_lido=None),
        pag(7, F, date(2026, 8, 5), 90_000_000, "CC-RH-02", "RH"),
    ]
    return Motor(carrega(base), pags, {c: n for n, c, _ in FORN})
