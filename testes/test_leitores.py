import openpyxl

from tratamento.leitores import le_excel, le_txt, le_xml

V1 = ('<pagamento>{sv}<protocolo>PAG-2026-000001</protocolo><dataPagamento>04/05/26</dataPagamento><valor moeda="BRL">R$ 10,00</valor>'
      '<tipo>PIX</tipo><favorecido><nome>{nome}</nome><cnpj>99.900.001/0001-00</cnpj></favorecido>'
      '<contaDestino banco="001" agencia="1234" conta="56789-0"/><centroCusto>CC-MKT-01</centroCusto></pagamento>')
V2 = ('<Registro protocolo="PAG-2026-000002" data="2026-05-04" vlr="20.00" forma="Bol." via="2" emitido="06/05/2026">'
      '<Fav cnpj="99.900.003/0001-00">Oficina Trovão S.A.</Fav><CC>CC-TEC-01</CC><CodBarras>123</CodBarras></Registro>')


def grava(p, txt, enc="utf-8"):
    p.write_bytes(txt.encode(enc))
    return p


def test_xml_dois_layouts_no_mesmo_arquivo(tmp_path):
    f = grava(tmp_path / "a.xml", "<l>" + V1.format(sv='<segundaVia emitidoEm="01/06/2026"/>', nome="Padaria Lua Cheia Ltda") + V2 + "</l>")
    (a, b), oc, _ = le_xml(f)
    assert (a["protocolo"], a["via"], a["conta"]) == ("PAG-2026-000001", 2, "001/1234/56789-0")
    assert (b["protocolo"], b["via"], b["conta"], b["favorecido"]) == ("PAG-2026-000002", "2", "BOL:123", "Oficina Trovão S.A.")
    assert not oc


def test_xml_latin1(tmp_path):
    f = grava(tmp_path / "a.xml", '<?xml version="1.0" encoding="ISO-8859-1"?><l>' + V2 + "</l>", "latin-1")
    assert le_xml(f)[0][0]["favorecido"] == "Oficina Trovão S.A."


def test_xml_com_e_comercial_solto_nao_perde_registro(tmp_path):
    f = grava(tmp_path / "a.xml", "<l>" + V1.format(sv="", nome="Sol & Lua ME") + V2 + "</l>")
    regs, oc, _ = le_xml(f)
    assert len(regs) == 2 and regs[0]["favorecido"] == "Sol & Lua ME"
    assert regs[0]["defeitos"] == ["xml_malformado_recuperado"] and regs[1]["defeitos"] == []
    assert oc[0][0] == "xml_malformado"


def test_xml_truncado_vira_registro_parcial(tmp_path):
    f = grava(tmp_path / "a.xml", "<l>" + V2 + '<Registro protocolo="PAG-2026-000009" data="04/0')
    regs, _, _ = le_xml(f)
    assert len(regs) == 2 and regs[1]["defeitos"] == ["registro_truncado"] and regs[1]["valor"] is None


CAB = "protocolo;data;valor;favorecido;cnpj;centro_custo;forma;conta_destino;via\n"


def test_txt_ponto_e_virgula_cp1252_com_total(tmp_path):
    f = grava(tmp_path / "a.txt", CAB + "PAG-2026-000001;04/05/2026;10,00;Oficina Trovão S.A.;99.900.003/0001-00;CC-TEC-01;PIX;001/1234/56789-0;1\n\nTOTAL;1;10.00\n", "cp1252")
    regs, oc, total = le_txt(f)
    assert len(regs) == 1 and regs[0]["favorecido"] == "Oficina Trovão S.A." and total == (1, 10.0)
    assert {o[0] for o in oc} == {"codificacao_nao_utf8", "linha_em_branco", "linha_de_total"}


def test_txt_separador_faltando_com_ano_de_2_digitos(tmp_path):
    """Caso real achado na conferência: '15/04/2610.873,81' era lido como ano 2610."""
    f = grava(tmp_path / "a.txt", CAB + "PAG-2026-000001;15/04/2610.873,81;Oficina Trovão S.A.;99.900.003/0001-00;CC-TEC-01;PIX;001/1234/56789-0;1\n")
    r = le_txt(f)[0][0]
    assert (r["data"], r["valor"], r["defeitos"]) == ("15/04/26", "10.873,81", ["separador_faltando"])


def test_txt_pipe_com_separador_sobrando(tmp_path):
    f = grava(tmp_path / "a.txt", "2026-05-04||Oficina Trovão S.A.||10,00|PIX|CC-TEC-01|PAG-2026-000001|1|001/1234/56789-0\n")
    r = le_txt(f)[0][0]
    assert (r["favorecido"], r["cnpj"], r["valor"], r["protocolo"]) == ("Oficina Trovão S.A.", "", "10,00", "PAG-2026-000001")


def test_txt_largura_fixa_inteira_e_cortada(tmp_path):
    l = "20260504" + "0000000001000" + "99900003000100" + "OFICINA TROVAO S.A.".ljust(40) + "CC-TEC-01 " + "PAG2026000001 " + "PIX" + "1"
    assert len(l) == 103
    regs, _, _ = le_txt(grava(tmp_path / "a.txt", l + "\n" + l[:90] + "\n"))
    assert (regs[0]["valor"], regs[0]["protocolo"], regs[0]["via"]) == (10.0, "PAG2026000001", "1")
    assert regs[1]["protocolo"] is None and regs[1]["cc"] == "CC-TEC-01" and regs[1]["defeitos"] == ["registro_truncado"]


def test_excel_cabecalho_deslocado_colunas_trocadas_e_varias_abas(tmp_path):
    wb = openpyxl.Workbook()
    a = wb.active
    for l in (["Relatório"], [], ["Valor (R$)", "Fornecedor", "ID", "Dt. Pagamento", "CNPJ/CPF", "C. Custo", "Meio de pagamento", "Dados bancários", "Emissão"],
              [10.5, "Oficina Trovão S.A.", "PAG-2026-000001", 46146, "99.900.003/0001-00", "CC-TEC-01", "ted", "001/1/2-3", "2ª via"],
              [None] * 9, ["TOTAL", None, 10.5]):
        a.append(l)
    b = wb.create_sheet("b")
    b.append(["protocolo", "data_pgto", "vlr", "razao_social", "cnpj", "cc", "tipo", "destino", "via"])
    b.append(["PAG-2026-000002", "04/05/2026", "R$ 1,00", "X", None, None, "pix", None, "1ª via"])
    wb.create_sheet("aux").append(["forma", "codigo"])
    wb.save(tmp_path / "a.xlsx")
    regs, oc, _ = le_excel(tmp_path / "a.xlsx")
    assert [r["protocolo"] for r in regs] == ["PAG-2026-000001", "PAG-2026-000002"]
    assert regs[0]["valor"] == 10.5 and regs[0]["data"] == 46146 and regs[0]["via"] == "2ª via"
    assert ("aba_sem_comprovantes", "aux") in oc
