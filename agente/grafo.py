"""O agente: um grafo do LangGraph com pausa para aprovação humana.

entender (LLM) -> decidir (código) -> redigir (LLM) -> travar (código) -> [aprovar (pessoa)] -> concluir

As decisões ficam em agente/politica.py. Se o LLM falhar ou não houver chave, o fluxo segue com as regras de
extração e a resposta padrão: muda o texto, nunca a decisão.
"""
from __future__ import annotations

import logging
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import llm as ia
from .motor import RAIZ, Motor
from .pedidos import BRT, Pedido
from .politica import ENVIAR, ESCALAR
from .resposta import problemas_na_resposta

log = logging.getLogger(__name__)
BANCO = RAIZ / "dados" / "processado" / "atendimentos.db"
EM_CONFERENCIA = ("Recebi seu pedido. O comprovante está em conferência pelo time financeiro, "
                  "que vai retornar para você.")
ASSUMIDO = "Seu pedido foi assumido pelo time financeiro, que fala com você diretamente."


class Estado(TypedDict, total=False):
    pedido: dict
    leitura: dict | None          # o que o LLM leu
    extracao: dict                # o que valeu, depois de conferido com o texto
    decisao: dict
    modelo_de_resposta: str
    rascunho: str | None          # o que o LLM escreveu
    recusas: list[str]            # por que a trava trocou o rascunho
    resposta: str                 # texto aprovado pela trava
    origem_resposta: str
    precisa_humano: bool
    ao_solicitante: str           # o que a pessoa vê agora
    situacao: str
    responsavel: str | None
    avisos: list[str]
    tokens: dict


def _pedido(d: dict) -> Pedido:
    return Pedido(**{**d, "data_hora": datetime.fromisoformat(d["data_hora"])})


def _soma(a: dict | None, b: dict) -> dict:
    a = a or {}
    return {k: a.get(k, 0) + b.get(k, 0) for k in ("input_tokens", "output_tokens")}


def monta_grafo(motor: Motor, llm, memoria):
    def atende(e: Estado):
        leitura = ia.Leitura(**e["leitura"]).extracao() if e.get("leitura") else None
        return motor.atende(_pedido(e["pedido"]), leitura)

    def entender(e: Estado):
        if llm is None:
            return {"leitura": None, "avisos": ["Sem chave de LLM: usando só as regras."]}
        p = _pedido(e["pedido"])
        try:
            leitura, uso = ia.entende(llm, p.texto, p.data_hora.date())
            return {"leitura": leitura.model_dump(), "tokens": _soma(None, uso)}
        except Exception as erro:  # cota, rede ou formato: o atendimento não pode parar
            log.warning("LLM falhou ao entender: %s", type(erro).__name__)
            return {"leitura": None, "avisos": [f"LLM indisponível ao ler ({type(erro).__name__})."]}

    def decidir(e: Estado):
        a = atende(e)
        return {"extracao": a.extracao.json(), "decisao": a.decisao.publico(), "modelo_de_resposta": a.resposta}

    def redigir(e: Estado):
        if llm is None:
            return {"rascunho": None}
        try:
            texto, uso = ia.redige(llm, e["pedido"]["texto"], e["decisao"]["acao"], e["modelo_de_resposta"])
            return {"rascunho": texto, "tokens": _soma(e.get("tokens"), uso)}
        except Exception as erro:
            log.warning("LLM falhou ao redigir: %s", type(erro).__name__)
            return {"rascunho": None, "avisos": e.get("avisos", []) + [f"LLM indisponível ao redigir ({type(erro).__name__})."]}

    def travar(e: Estado):
        """Refaz a decisão do zero e só deixa passar texto que respeite a política."""
        a = atende(e)
        d, texto, origem, recusas = a.decisao, a.resposta, "padrao", []
        if e.get("rascunho"):
            recusas = problemas_na_resposta(e["rascunho"], d)
            if not recusas:
                texto, origem = e["rascunho"], "llm"
        humano = d.acao == ESCALAR or bool(d.revisao)
        visivel = EM_CONFERENCIA if humano and d.acao == ENVIAR else texto
        return {"decisao": d.publico(), "resposta": texto, "origem_resposta": origem, "recusas": recusas,
                "precisa_humano": humano, "ao_solicitante": visivel, "situacao": "pendente" if humano else "concluido"}

    def aprovar(e: Estado):
        r = interrupt({"id": e["pedido"]["id"], "acao": e["decisao"]["acao"]})  # o grafo para aqui até a pessoa decidir
        # aprovar só libera o que a política já permitia; escalado não vira envio
        if e["decisao"]["acao"] == ESCALAR:
            situacao, visivel = "assumido_pelo_financeiro", ASSUMIDO
        elif r["aprovado"]:
            situacao, visivel = "aprovado", e["resposta"]
        else:
            situacao, visivel = "recusado", ASSUMIDO
        return {"situacao": situacao, "ao_solicitante": visivel, "responsavel": r["responsavel"]}

    g = StateGraph(Estado)
    for no in (entender, decidir, redigir, travar, aprovar):
        g.add_node(no.__name__, no)
    g.add_edge(START, "entender")
    g.add_edge("entender", "decidir")
    g.add_edge("decidir", "redigir")
    g.add_edge("redigir", "travar")
    g.add_conditional_edges("travar", lambda e: "aprovar" if e["precisa_humano"] else END, ["aprovar", END])
    g.add_edge("aprovar", END)
    return g.compile(checkpointer=memoria)


class Agente:
    """Porta de entrada: recebe pedido, guarda o histórico e retoma quando o financeiro decide."""

    def __init__(self, motor: Motor, llm=None, banco: Path = BANCO):
        banco.parent.mkdir(parents=True, exist_ok=True)
        self.banco = banco
        self.con = sqlite3.connect(banco, check_same_thread=False)
        self.motor, self.llm = motor, llm
        self.grafo = monta_grafo(motor, llm, SqliteSaver(self.con))
        with closing(self._abre()) as con, con:
            con.execute("CREATE TABLE IF NOT EXISTS historico (id TEXT PRIMARY KEY, quando TEXT, canal TEXT, "
                        "solicitante TEXT, area TEXT, acao TEXT, situacao TEXT, responsavel TEXT, decidido_em TEXT)")

    def _abre(self):
        return sqlite3.connect(self.banco, timeout=10)

    @staticmethod
    def _cfg(id_: str) -> dict:
        return {"configurable": {"thread_id": id_}}

    def pede(self, texto: str, email: str | None = None, id_slack: str | None = None, canal: str = "tela",
             data_hora: datetime | None = None, id_: str | None = None) -> Estado:
        """A identidade (email ou id_slack) tem de vir do canal autenticado, nunca do texto."""
        texto = texto.strip()[:4000]
        if not texto:
            raise ValueError("Escreva o pedido.")
        quando = data_hora or datetime.now(BRT).replace(tzinfo=None)
        id_ = id_ or f"AT-{quando:%y%m%d}-{uuid.uuid4().hex[:6]}"
        if self.grafo.get_state(self._cfg(id_)).values:
            raise ValueError(f"O pedido {id_} já foi atendido.")
        p = dict(id=id_, canal=canal, texto=texto, data_hora=quando.isoformat(), email=email, id_slack=id_slack)
        self.grafo.invoke({"pedido": p}, self._cfg(id_))
        e = self.estado(id_)
        s = self.motor.solicitante(_pedido(p)) or {}
        with closing(self._abre()) as con, con:
            con.execute("INSERT INTO historico VALUES (?,?,?,?,?,?,?,NULL,NULL)",
                        (id_, datetime.now().isoformat(timespec="seconds"), canal, s.get("nome"), s.get("area"),
                         e["decisao"]["acao"], e["situacao"]))
        return e

    def estado(self, id_: str) -> Estado:
        return self.grafo.get_state(self._cfg(id_)).values

    def pendentes(self) -> list[dict]:
        with closing(self._abre()) as con:
            con.row_factory = sqlite3.Row
            linhas = con.execute("SELECT * FROM historico WHERE situacao='pendente' ORDER BY quando").fetchall()
        return [{**dict(l), **{k: self.estado(l["id"]).get(k) for k in ("pedido", "decisao", "resposta")}} for l in linhas]

    def decide(self, id_: str, aprovado: bool, responsavel: str) -> Estado:
        if len(responsavel.strip()) < 2:
            raise ValueError("Informe quem está decidindo.")
        if "aprovar" not in self.grafo.get_state(self._cfg(id_)).next:
            raise ValueError("Este pedido não está pendente.")
        self.grafo.invoke(Command(resume={"aprovado": aprovado, "responsavel": responsavel.strip()}), self._cfg(id_))
        e = self.estado(id_)
        with closing(self._abre()) as con, con:
            con.execute("UPDATE historico SET situacao=?, responsavel=?, decidido_em=? WHERE id=?",
                        (e["situacao"], e["responsavel"], datetime.now().isoformat(timespec="seconds"), id_))
        return e
