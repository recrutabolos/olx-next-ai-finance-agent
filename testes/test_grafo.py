from datetime import datetime

import pytest

from agente import llm as ia
from agente.grafo import ASSUMIDO, EM_CONFERENCIA, Agente
from agente.llm import Leitura

REF = datetime(2026, 11, 10, 9)
PEDIDO = "Comprovante da Padaria Lua Cheia Ltda (R$ 2.500,50) para a prestação."
FOLHA = "comprovante da folha de agosto, 900.000,00"


@pytest.fixture
def falso(monkeypatch):
    """LLM de mentira: devolve o que o teste mandar, sem rede."""
    c = {"leitura": Leitura(), "texto": None, "vistos": []}

    def entende(llm, texto, dia):
        c["vistos"].append(texto)
        if isinstance(c["leitura"], Exception):
            raise c["leitura"]
        return c["leitura"], {"input_tokens": 10, "output_tokens": 2}

    def redige(llm, texto, acao, modelo):
        c["vistos"].append(modelo)
        if isinstance(c["texto"], Exception):
            raise c["texto"]
        return c["texto"] or modelo.replace("Olá", "Oi"), {"input_tokens": 10, "output_tokens": 5}

    monkeypatch.setattr(ia, "entende", entende)
    monkeypatch.setattr(ia, "redige", redige)
    return c


@pytest.fixture
def agente(motor, tmp_path):
    return Agente(motor, llm=object(), banco=tmp_path / "a.db")


def test_envio_simples_usa_texto_do_llm(agente, falso):
    e = agente.pede(PEDIDO, "ana@x.example", data_hora=REF)
    assert (e["decisao"]["acao"], e["situacao"], e["origem_resposta"]) == ("enviar", "concluido", "llm")
    assert e["ao_solicitante"].startswith("Oi, Ana!") and e["tokens"] == {"input_tokens": 20, "output_tokens": 7}


def test_llm_entende_frase_fora_do_padrao(agente, falso):
    t = "A Padaria Lua Cheia Ltda jura que não recebeu os R$ 2.500,50"
    assert agente.pede(t, "ana@x.example", data_hora=REF)["decisao"]["acao"] != "enviar"
    falso["leitura"] = Leitura(fornecedor="Padaria Lua Cheia Ltda", valor=2500.50)
    assert agente.pede(t, "ana@x.example", data_hora=REF)["decisao"]["protocolo"] == "PAG-2026-000002"


def test_llm_nao_recebe_quem_pede_nem_dado_interno_em_escalonamento(agente, falso):
    agente.pede(PEDIDO, "teo@x.example", data_hora=REF)
    visto = " ".join(falso["vistos"])
    assert "teo@" not in visto and "Tech" not in visto and "Marketing" not in visto and "PAG-" not in visto


def test_trava_troca_texto_que_vaza_conta(agente, falso):
    falso["texto"] = "Segue! Conta 001/1234/56789-0"
    e = agente.pede(PEDIDO, "ana@x.example", data_hora=REF)
    assert e["origem_resposta"] == "padrao" and "dado_bancario" in e["recusas"] and "56789" not in e["ao_solicitante"]


def test_llm_nao_transforma_escalado_em_envio(agente, falso):
    falso["texto"] = "Segue o comprovante PAG-2026-000002!"
    e = agente.pede(PEDIDO, "teo@x.example", data_hora=REF)
    assert e["decisao"]["acao"] == "escalar" and "PAG-" not in e["ao_solicitante"]


def test_sem_cota_ou_sem_chave_decide_igual(agente, falso, motor, tmp_path):
    falso["leitura"] = falso["texto"] = RuntimeError("429")
    e = agente.pede(PEDIDO, "ana@x.example", data_hora=REF)
    assert e["decisao"]["acao"] == "enviar" and e["origem_resposta"] == "padrao" and len(e["avisos"]) == 2
    s = Agente(motor, None, tmp_path / "b.db").pede(PEDIDO, "ana@x.example", data_hora=REF)
    assert s["decisao"] == e["decisao"] and s["resposta"] == e["resposta"]


def test_folha_pausa_e_retoma_mesmo_apos_reiniciar(agente, falso, motor, tmp_path):
    e = agente.pede(FOLHA, "rita@x.example", data_hora=REF)
    id_ = e["pedido"]["id"]
    assert e["situacao"] == "pendente" and e["ao_solicitante"] == EM_CONFERENCIA
    outro = Agente(motor, llm=object(), banco=tmp_path / "a.db")  # simula fechar e abrir o programa
    assert [p["id"] for p in outro.pendentes()] == [id_]
    f = outro.decide(id_, True, "Fred")
    assert (f["situacao"], f["responsavel"]) == ("aprovado", "Fred") and "900.000,00" in f["ao_solicitante"]
    assert outro.pendentes() == []
    with pytest.raises(ValueError):
        outro.decide(id_, True, "Fred")


def test_recusa_nao_envia(agente, falso):
    id_ = agente.pede(FOLHA, "rita@x.example", data_hora=REF)["pedido"]["id"]
    assert agente.decide(id_, False, "Fred")["ao_solicitante"] == ASSUMIDO


def test_aprovar_escalado_nao_vira_envio(agente, falso):
    id_ = agente.pede(FOLHA, "ana@x.example", data_hora=REF)["pedido"]["id"]
    f = agente.decide(id_, True, "Fred")
    assert f["situacao"] == "assumido_pelo_financeiro" and f["ao_solicitante"] == ASSUMIDO


def test_entradas_invalidas(agente, falso):
    with pytest.raises(ValueError):
        agente.pede("   ", "ana@x.example")
    agente.pede(PEDIDO, "ana@x.example", data_hora=REF, id_="X")
    with pytest.raises(ValueError):
        agente.pede(PEDIDO, "ana@x.example", data_hora=REF, id_="X")
    id_ = agente.pede(FOLHA, "rita@x.example", data_hora=REF)["pedido"]["id"]
    with pytest.raises(ValueError):
        agente.decide(id_, True, " ")


def test_leitura_do_llm_com_lixo_nao_quebra():
    e = Leitura(data="2026-13-45", mes=99, ano=0, valor=-3).extracao()
    assert (e.data, e.mes, e.ano, e.valor) == (None, None, None, None)
