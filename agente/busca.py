"""Localiza fornecedor e pagamentos candidatos. Só cruza o que foi pedido com o que está nos comprovantes."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from rapidfuzz.distance import Levenshtein

from tratamento.normalizacao import chave_nome

from .extracao import Extracao

FORNECEDOR_FOLHA = "99.122.222/0001-00"
SUFIXOS = {"LTDA", "SA", "ME", "EPP"}
MAX_ERROS = 2


@dataclass
class Resultado:
    fornecedores: list[str] = field(default_factory=list)
    modo_nome: str = "nenhum"            # exato | abreviado | grafia | nenhum
    candidatos: list[dict] = field(default_factory=list)
    incertos: list[dict] = field(default_factory=list)   # comprovante com campo ilegível que pode ser o pedido
    historico: int = 0                   # nº de pagamentos do(s) fornecedor(es)


class Indice:
    def __init__(self, pagamentos: list[dict], fornecedores: dict[str, str]):
        self.por_forn: dict[str, list[dict]] = defaultdict(list)
        for p in pagamentos:
            self.por_forn[p["fornecedor_id"]].append(p)
        self.nome = {cnpj: chave_nome(n) for cnpj, n in fornecedores.items()}
        self.cnpj = {n: c for c, n in self.nome.items()}

    # ---------------------------------------------------------- fornecedor
    def fornecedores(self, texto: str) -> tuple[list[str], str]:
        k = chave_nome(texto)
        if not k:
            return [], "nenhum"
        if k in self.cnpj:
            return [self.cnpj[k]], "exato"
        toks = k.split()
        # nome abreviado: todas as palavras pedidas aparecem, em sequência, na razão social
        abrev = [c for n, c in self.cnpj.items() if f" {k} " in f" {n} "]
        if abrev:
            return abrev, "abreviado"
        # erro de digitação: no máximo 2 letras no nome todo e 1 na palavra que distingue a empresa, com o
        # mesmo sufixo societário ("Alvorada Sistemas EPP" e "Alvorada Sistemas Ltda" são empresas diferentes).
        # Similaridade percentual foi descartada: ela aproximava "Jangada" de "Vanguarda".
        suf = toks[-1] if toks[-1] in SUFIXOS else None
        pont = []
        for n, c in self.cnpj.items():
            nt = n.split()
            if suf and nt[-1] != suf:
                continue
            alvo = n if suf else " ".join(t for t in nt if t not in SUFIXOS)
            dist = Levenshtein.distance(k, alvo, score_cutoff=MAX_ERROS)
            if dist <= MAX_ERROS and Levenshtein.distance(toks[0], nt[0]) <= 1:
                pont.append((dist, c))
        menor = min((d for d, _ in pont), default=None)
        return ([c for d, c in pont if d == menor], "grafia") if pont else ([], "nenhum")

    # ---------------------------------------------------------- pagamentos
    def busca(self, e: Extracao) -> Resultado:
        r = Resultado()
        if e.folha:
            r.fornecedores, r.modo_nome = [FORNECEDOR_FOLHA], "exato"
        elif e.fornecedor:
            r.fornecedores, r.modo_nome = self.fornecedores(e.fornecedor)
        todos = [p for f in r.fornecedores for p in self.por_forn.get(f, [])]
        r.historico = len(todos)
        for p in todos:
            d, v = self._data(p, e), self._valor(p, e)
            if d is False or v is False:
                continue
            if d is None or v is None:
                # campo ilegível no comprovante: só serve de pista, nunca de confirmação
                r.incertos.append(p)
            else:
                r.candidatos.append(p)
        return r

    @staticmethod
    def _data(p, e):
        if not e.data and not e.mes:
            return True
        if not p["data"]:
            return None
        if e.data:
            return p["data"] == e.data
        return p["data"].month == e.mes and (e.ano is None or p["data"].year == e.ano)

    @staticmethod
    def _valor(p, e):
        if e.valor is None:
            return True
        tol = e.tolerancia if e.valor_aproximado else 0
        if p["valor"] is not None:
            if abs(p["valor"] - e.valor) <= tol:
                return True
            # vírgula perdida: 1234,56 gravado como 123456,00
            if p["valor"] % 100 == 0 and abs(p["valor"] // 100 - e.valor) <= tol:
                return None
            return False
        lido = p["valor_lido"]
        if lido is not None and lido < 0:
            return None if abs(-lido - e.valor) <= tol else False
        return None
