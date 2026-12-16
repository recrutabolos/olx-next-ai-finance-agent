"""Processa os 8.000 pedidos, mede no gabarito e grava resultados/. Uso: python -m agente.lote"""
from __future__ import annotations

import csv
import json
import time
from collections import Counter

from .motor import BASE, RAIZ, Motor
from .pedidos import le_todos
from .politica import ENVIAR, ESCALAR, PEDIR
from .resposta import problemas_na_resposta

COLUNAS = ["id_pedido", "acao", "protocolo", "arquivo", "justificativa", "resposta_rascunho"]
ACOES = [ENVIAR, PEDIR, ESCALAR]


def avalia(gabarito: dict, saida: dict) -> dict:
    matriz = {a: dict.fromkeys(ACOES, 0) for a in ACOES}
    prot_ok = arq_ok = com_prot = com_arq = indevidos = 0
    erros = []
    for i, g in gabarito.items():
        d = saida[i].decisao
        matriz[g["acao"]][d.acao] += 1
        if d.acao == ENVIAR and g["acao"] != ENVIAR:
            indevidos += 1
        if g["protocolo"]:
            com_prot += 1
            prot_ok += g["protocolo"] == d.protocolo
        if g["arquivo"]:
            com_arq += 1
            arq_ok += g["arquivo"] == d.arquivo
        if (g["acao"], g["protocolo"], g["arquivo"]) != (d.acao, d.protocolo, d.arquivo):
            erros.append({"id": i, "esperado": [g["acao"], g["protocolo"], g["arquivo"]],
                          "previsto": [d.acao, d.protocolo, d.arquivo], "texto": saida[i].pedido.texto})
    acertos = sum(matriz[a][a] for a in ACOES)
    return {"pedidos": len(gabarito), "acuracia": acertos / len(gabarito), "matriz_real_x_previsto": matriz,
            "envios_indevidos": indevidos, "protocolo_correto": f"{prot_ok}/{com_prot}",
            "arquivo_correto": f"{arq_ok}/{com_arq}", "divergencias": erros}


def executa(motor: Motor | None = None) -> dict:
    t = time.time()
    motor = motor or Motor.do_banco()
    pedidos = le_todos(BASE)
    saida = {p.id: motor.atende(p) for p in pedidos}
    with open(BASE / "treino" / "respostas_treino.csv", encoding="utf-8-sig", newline="") as f:
        gabarito = {r["id_pedido"]: r for r in csv.DictReader(f)}

    res = RAIZ / "resultados"
    with open(res / "predicoes.csv", "w", encoding="utf-8", newline="") as f, \
         open(res / "fila_revisao.csv", "w", encoding="utf-8", newline="") as g:
        w, v = csv.writer(f), csv.writer(g)
        w.writerow(COLUNAS)
        v.writerow(["id_pedido", "acao", "motivos_para_conferencia"])
        for i in sorted(saida):
            a, d = saida[i], saida[i].decisao
            if falhas := problemas_na_resposta(a.resposta, d):
                raise RuntimeError(f"{i}: rascunho fora da política: {falhas}")
            if i in gabarito:
                continue
            w.writerow([i, d.acao, d.protocolo, d.arquivo, d.justificativa, a.resposta.replace("\n", " ")])
            if d.revisao:
                v.writerow([i, d.acao, " | ".join(d.revisao)])

    m = avalia(gabarito, saida)
    novos = [a for i, a in saida.items() if i not in gabarito]
    m["predicoes"] = {"total": len(novos), "por_acao": dict(Counter(a.decisao.acao for a in novos)),
                      "por_motivo": dict(Counter(a.decisao.motivo for a in novos)),
                      "envios_com_conferencia_sugerida": sum(bool(a.decisao.revisao) for a in novos),
                      "chamadas_llm": 0}
    # o repositório é público: grava só os ids, sem texto nem resposta do gabarito
    publico = {**m, "divergencias": [x["id"] for x in m["divergencias"]]}
    (res / "avaliacao_treino.json").write_text(json.dumps(publico, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**m, "segundos": round(time.time() - t, 1)}


def main():
    print(json.dumps(executa(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
