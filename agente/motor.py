"""Orquestra: pedido -> extração -> busca -> política -> rascunho."""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from tratamento.cadastros import Cadastros, carrega
from tratamento.normalizacao import chave_nome

from .busca import Indice
from .extracao import Extracao, extrai
from .pedidos import Pedido
from .politica import Decisao, decide
from .resposta import rascunho

RAIZ = Path(__file__).resolve().parents[1]
BASE = RAIZ / "dados" / "entrada" / "base_candidato"
BANCO = RAIZ / "dados" / "processado" / "comprovantes.db"


@dataclass
class Atendimento:
    pedido: Pedido
    extracao: Extracao
    decisao: Decisao
    resposta: str
    solicitante: dict | None


def confere_extracao(texto: str, llm: Extracao, regras: Extracao) -> Extracao:
    """Junta as duas leituras. Do LLM só entra o que está literalmente escrito no texto.

    Valor e data: a regra vence onde leu algo. Fornecedor: vence o LLM, que entende frase fora do padrão,
    a menos que ele tenha só encurtado o nome (perder "EPP" ou "Ltda" troca a empresa)."""
    k = f" {chave_nome(texto)} "
    forn = llm.fornecedor if llm.fornecedor and f" {chave_nome(llm.fornecedor)} " in k else None
    if forn and regras.fornecedor and chave_nome(forn) in chave_nome(regras.fornecedor):
        forn = regras.fornecedor
    valor_ok = False
    if llm.valor:
        digitos = {re.sub(r"\D", "", x) for x in re.findall(r"\d[\d.,]*", texto)}
        v = f"{llm.valor / 100:.2f}"
        formas = {v.replace(".", ""), v.split(".")[0], f"{llm.valor / 100_000:g}".replace(".", "")}
        valor_ok = bool(digitos & formas)
    out = replace(regras, folha=regras.folha or (llm.folha and "folha" in k.lower()),
                  fornecedor=forn or regras.fornecedor, origem="regras+llm")
    if regras.valor is None and valor_ok:
        out.valor, out.valor_aproximado = llm.valor, llm.valor_aproximado
        out.tolerancia = round(llm.valor * 0.05) if llm.valor_aproximado else 0
    if not regras.mes and (llm.data or llm.mes):
        out.data, out.mes, out.ano = llm.data, llm.mes or llm.data.month, llm.ano or (llm.data.year if llm.data else None)
    return out


class Motor:
    def __init__(self, cad: Cadastros, pagamentos: list[dict], fornecedores: dict[str, str]):
        self.cad, self.nomes, self.indice = cad, fornecedores, Indice(pagamentos, fornecedores)

    @classmethod
    def do_banco(cls, base: Path = BASE, banco: Path = BANCO) -> "Motor":
        if not banco.exists():
            raise SystemExit("Banco não encontrado. Rode antes: python -m tratamento.pipeline")
        con = sqlite3.connect(banco)
        con.row_factory = sqlite3.Row
        pags = []
        for l in con.execute("SELECT * FROM pagamentos"):
            p = dict(l)
            p["data"] = date.fromisoformat(p["data"]) if p["data"] else None
            p["defeitos"] = json.loads(p["defeitos"])
            pags.append(p)
        nomes = dict(con.execute("SELECT id, nome FROM fornecedores").fetchall())
        con.close()
        return cls(carrega(base), pags, nomes)

    def solicitante(self, p: Pedido) -> dict | None:
        """Identidade vem do canal e a área vem do cadastro. O que está escrito no texto não conta."""
        if p.email:
            return self.cad.solicitantes_email.get(p.email.strip().lower())
        return self.cad.solicitantes_slack.get(p.id_slack or "")

    def atende(self, p: Pedido, llm: Extracao | None = None) -> Atendimento:
        e = extrai(p.texto, p.data_hora)
        if llm:
            e = confere_extracao(p.texto, llm, e)
        r = self.indice.busca(e)
        s = self.solicitante(p)
        d = decide(e, r, s["area"] if s else None)
        forn = self.nomes.get(r.fornecedores[0]) if len(r.fornecedores) == 1 else None
        return Atendimento(p, e, d, rascunho(d, e, s["nome"] if s else None, forn), s)
