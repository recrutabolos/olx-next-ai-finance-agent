"""ETL: lê os 175 arquivos, limpa, consolida e grava em SQLite. Uso: python -m tratamento.pipeline"""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import time
from collections import Counter, defaultdict
from pathlib import Path

from .cadastros import carrega
from .consolidacao import consolida
from .leitores import LEITORES
from .normalizacao import mascara_conta

RAIZ = Path(__file__).resolve().parents[1]
BASE = RAIZ / "dados" / "entrada" / "base_candidato"
BANCO = RAIZ / "dados" / "processado" / "comprovantes.db"
RESULTADOS = RAIZ / "resultados"

COL_REG = ["arquivo", "local", "layout", "protocolo", "data", "valor", "valor_lido", "fornecedor_id", "fornecedor",
           "cc", "forma", "conta_mascarada", "via", "defeitos"]
COL_PAG = COL_REG + ["data_origem", "cc_origem", "area_dona", "n_registros"]


def le_base(base: Path):
    crus, ocorr, controle = [], Counter(), []
    for p in sorted((base / "comprovantes").rglob("*")):
        if p.suffix.lower() not in LEITORES:
            continue
        regs, oc, declarado = LEITORES[p.suffix.lower()](p)
        for r in regs:
            r["arquivo"] = p.name
        crus += regs
        for nome, _ in oc:
            ocorr[(p.suffix[1:], nome)] += 1
        if declarado:
            controle.append((p.name, declarado[0], len(regs)))
    return crus, ocorr, controle


def grava(banco: Path, regs, pags, nomes):
    banco.parent.mkdir(parents=True, exist_ok=True)
    tmp = banco.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)

    def linha(r, cols):
        # a conta completa não é gravada: nada depois do ETL precisa dela (regra 4)
        r = {**r, "conta_mascarada": mascara_conta(r["conta"]), "data": r["data"].isoformat() if r["data"] else None,
             "defeitos": json.dumps(r["defeitos"])}
        return [r.get(c) for c in cols]

    for tabela, cols, dados in (("registros", COL_REG, regs), ("pagamentos", COL_PAG, pags)):
        con.execute(f"CREATE TABLE {tabela} ({', '.join(cols)})")
        con.executemany(f"INSERT INTO {tabela} VALUES ({','.join('?' * len(cols))})", (linha(r, cols) for r in dados))
    con.execute("CREATE TABLE fornecedores (id PRIMARY KEY, nome, cadastrado)")
    con.executemany("INSERT INTO fornecedores VALUES (?,?,?)", nomes)
    con.execute("CREATE INDEX ix_pag ON pagamentos (fornecedor_id, valor)")
    con.commit()
    con.close()
    tmp.replace(banco)


def executa(base: Path = BASE, banco: Path = BANCO) -> dict:
    if not (base / "comprovantes").exists():
        raise FileNotFoundError(f"Base não encontrada em {base}. Descompacte base_candidato.zip em dados/entrada/.")
    t = time.time()
    cad = carrega(base)
    crus, ocorr, controle = le_base(base)
    regs, pags, extras = consolida(crus, cad)

    nomes = [(c, n, 1) for c, (n, _) in cad.fornecedores.items()]
    for cnpj in extras.values():
        grafias = Counter(r["favorecido"] for r in regs if r["fornecedor_id"] == cnpj and not (r["favorecido"] or "").isupper())
        nomes.append((cnpj, grafias.most_common(1)[0][0], 0))
    oficial = {c: n for c, n, _ in nomes}
    for p in pags:
        p["fornecedor"] = oficial.get(p["fornecedor_id"], p["fornecedor"])
    grava(banco, regs, pags, nomes)

    origem = lambda r: {"x": "xml", "t": "txt", "e": "excel"}[r["layout"][0]]
    cont, por = Counter(), defaultdict(Counter)
    for r in regs:
        for d in set(r["defeitos"]):
            cont[d] += 1
            por[d][origem(r)] += 1
    RESULTADOS.mkdir(exist_ok=True)
    with open(RESULTADOS / "qualidade_por_defeito.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["nivel", "defeito", "total", "xml", "txt", "excel"])
        for d, n in cont.most_common():
            w.writerow(["registro", d, n, por[d]["xml"], por[d]["txt"], por[d]["excel"]])
        ext = {"xlsx": "excel"}
        tot = defaultdict(Counter)
        for (s, o), n in ocorr.items():
            tot[o][ext.get(s, s)] += n
        for o, c in tot.items():
            w.writerow(["arquivo", o, sum(c.values()), c["xml"], c["txt"], c["excel"]])
    resumo = {
        "registros_lidos": len(regs), "pagamentos_distintos": len(pags),
        "registros_com_algum_defeito": sum(bool(set(r["defeitos"]) - {"data_serial_excel"}) for r in regs),
        "protocolos_com_mais_de_um_registro": sum(p["n_registros"] > 1 for p in pags),
        "pagamentos_com_2a_via": sum(p["via"] == 2 for p in pags),
        "origem_da_data": dict(Counter(p["data_origem"] for p in pags)),
        "origem_do_centro_de_custo": dict(Counter(p["cc_origem"] for p in pags)),
        "pagamentos_sem_valor_confiavel": sum(p["valor"] is None for p in pags),
        "pagamentos_sem_protocolo": sum(p["protocolo"] is None for p in pags),
        "fornecedores_fora_do_cadastro": len(extras),
        "arquivos_com_linha_de_total": len(controle),
        "arquivos_com_total_divergente": [c for c in controle if c[1] != c[2]],
    }
    (RESULTADOS / "qualidade_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**resumo, "segundos": round(time.time() - t)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, default=BASE)
    ap.add_argument("--banco", type=Path, default=BANCO)
    a = ap.parse_args()
    try:
        print(json.dumps(executa(a.base, a.banco), ensure_ascii=False, indent=2))
    except FileNotFoundError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
