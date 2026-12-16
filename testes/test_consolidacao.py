from datetime import date

from tratamento.cadastros import carrega
from tratamento.consolidacao import consolida


def cru(n, data="04/05/2026", valor="10,00", nome="Padaria Lua Cheia Ltda", cnpj="99.900.001/0001-00", cc="CC-MKT-01", via=1, arq="a.txt"):
    return dict(protocolo=f"PAG-2026-{n:06d}" if n else None, data=data, valor=valor, favorecido=nome, cnpj=cnpj, cc=cc,
                forma="PIX", conta="001/1234/56789-0", via=via, emitido=None, defeitos=[], local="1", layout="txt_pipe", arquivo=arq)


def roda(base, *crus):
    regs, pags, extras = consolida(list(crus), carrega(base))
    return regs, {p["protocolo"]: p for p in pags}, extras


def test_segunda_via_vence_e_campo_vazio_vem_da_outra_copia(base):
    _, p, _ = roda(base, cru(1, arq="orig.txt"), cru(1, via="2ª via", valor=None, arq="via2.xlsx"))
    assert len(p) == 1
    x = p["PAG-2026-000001"]
    assert (x["arquivo"], x["valor"], x["via"], x["n_registros"]) == ("via2.xlsx", 1000, 2, 2)


def test_cc_invalido_usa_padrao_do_fornecedor(base):
    _, p, _ = roda(base, cru(1, cc="CC-FIN-97"))
    assert (p["PAG-2026-000001"]["cc"], p["PAG-2026-000001"]["cc_origem"]) == ("CC-MKT-01", "padrao_do_fornecedor")


def test_data_so_e_inferida_quando_vizinhos_concordam(base):
    _, p, _ = roda(base, cru(1), cru(2, data="31/02/2026"), cru(3), cru(4, data=None), cru(5, data="09/05/2026"))
    assert (p["PAG-2026-000002"]["data"], p["PAG-2026-000002"]["data_origem"]) == (date(2026, 5, 4), "sequencia_de_protocolos")
    assert p["PAG-2026-000004"]["data"] is None and p["PAG-2026-000004"]["data_origem"] == "desconhecida"


def test_ano_errado_e_corrigido_se_couber_na_sequencia(base):
    _, p, _ = roda(base, cru(1), cru(2, data="05/05/2062"), cru(3, data="06/05/2026"))
    assert (p["PAG-2026-000002"]["data"], p["PAG-2026-000002"]["data_origem"]) == (date(2026, 5, 5), "ano_corrigido")


def test_valor_negativo_ou_zero_nao_vale_como_confirmado(base):
    _, p, _ = roda(base, cru(1, valor="-10,00"), cru(2, valor="0,00"))
    assert p["PAG-2026-000001"]["valor"] is None and p["PAG-2026-000002"]["valor"] is None


def test_sem_protocolo_nao_ganha_protocolo_inventado(base):
    regs, p, _ = roda(base, cru(1), cru(None), cru(3))
    assert len(regs) == 3 and p[None]["protocolo"] is None


def test_fornecedor_com_grafia_errada_e_cnpj_incompleto(base):
    _, p, _ = roda(base, cru(1, nome="Padara Lua Cheia Ltda", cnpj="99.900.001/0001-0"))
    assert p["PAG-2026-000001"]["fornecedor_id"] == "99.900.001/0001-00"
