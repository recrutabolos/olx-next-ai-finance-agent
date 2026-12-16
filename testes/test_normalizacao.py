from datetime import date, datetime

import pytest

from tratamento import normalizacao as nz


@pytest.mark.parametrize("bruto, esperado", [
    ("2026-03-09", date(2026, 3, 9)), ("09/03/2026", date(2026, 3, 9)), ("09/03/26", date(2026, 3, 9)),
    ("09-mar-2026", date(2026, 3, 9)), ("20260309", date(2026, 3, 9)), (46090, date(2026, 3, 9)),
    (datetime(2026, 3, 9), date(2026, 3, 9)), ("31/02/2026", None), ("26/13/2026", None), ("22/00/2026", None), ("", None),
])
def test_datas(bruto, esperado):
    assert nz.normaliza_data(bruto)[0] == esperado


@pytest.mark.parametrize("bruto, centavos", [
    ("R$ 2.015,52", 201552), ("5073,90", 507390), ("1494.94", 149494), ("1.494,94", 149494), (1494.94, 149494),
    ("1.234.567,89", 123456789), ("1.500", 150000), ("R$ -1.270,73", -127073), (0, 0), (None, None), ("abc", None),
])
def test_valores(bruto, centavos):
    assert nz.normaliza_valor(bruto)[0] == centavos


@pytest.mark.parametrize("bruto, limpo, defeito", [
    ("99.9O0.001/0001-00", "99.900.001/0001-00", "cnpj_letra_no_lugar_de_digito"),
    ("99.900.001/ 0001-00", "99.900.001/0001-00", "cnpj_com_espaco"),
    ("99900001000100", "99.900.001/0001-00", None), ("99.900.001/0001-0", None, "cnpj_incompleto"), (None, None, "cnpj_ausente"),
])
def test_cnpj(bruto, limpo, defeito):
    v, d = nz.normaliza_cnpj(bruto)
    assert v == limpo and (defeito in d if defeito else not d)


@pytest.mark.parametrize("bruto, limpo", [("CC-MKT-01", "CC-MKT-01"), ("CCMKT01", "CC-MKT-01"), ("MKT-01", "CC-MKT-01"),
                                          ("CC-MKT-97", None), ("", None)])
def test_centro_de_custo_so_corrige_para_codigo_existente(bruto, limpo):
    assert nz.normaliza_cc(bruto, {"CC-MKT-01"})[0] == limpo


def test_mojibake_e_nome():
    assert nz.corrige_mojibake("TransferÃªncia PIX") == ("Transferência PIX", True)
    assert nz.chave_nome("Oficina  Trovão S.A.") == nz.chave_nome("OFICINA TROVAO S.A.,") == "OFICINA TROVAO SA"


def test_conta_mascarada():
    assert nz.mascara_conta("001/1234/56789-0") == "****7890"
    assert "123" not in nz.mascara_conta("BOL:12345678901234567890")
