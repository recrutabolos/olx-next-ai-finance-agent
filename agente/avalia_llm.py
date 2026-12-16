"""Mede o que cada LLM acrescenta às regras em texto fora do padrão.

python -m agente.avalia_llm                                    # modelo do .env
python -m agente.avalia_llm google_genai:gemini-3.5-flash-lite anthropic:claude-haiku-5-5
Cada modelo faz 20 chamadas curtas. Sem chave, mede só as regras.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime

from tratamento.normalizacao import chave_nome

from .extracao import Extracao, extrai
from .llm import RAIZ, carrega_env, cria_llm, entende, nome_do_modelo
from .motor import confere_extracao

REF = datetime(2026, 11, 10, 9, 0)
PAUSA = 5  # segundos entre chamadas, folga para o limite por minuto da camada gratuita


def confere(e: Extracao, c: dict) -> dict:
    data = e.data.isoformat() if e.data else None
    return {
        "fornecedor": chave_nome(e.fornecedor) == chave_nome(c.get("fornecedor")),
        "folha": e.folha == c.get("folha", False),
        "data": data == c.get("data") and (c.get("data") is not None or e.mes == c.get("mes")),
        "valor": e.valor == (round(c["valor"] * 100) if "valor" in c else None),
    }


def resumo(linhas: list[dict]) -> dict:
    return {"pedidos_100%_corretos": f"{sum(all(l.values()) for l in linhas)}/{len(linhas)}",
            **{k: f"{sum(l[k] for l in linhas)}/{len(linhas)}" for k in linhas[0]}}


def mede(llm, casos: list[dict], pausa: float = PAUSA) -> dict:
    notas, falhas, entrada, saida, t = [], 0, 0, 0, 0.0
    for c in casos:
        regras = extrai(c["texto"], REF)
        ini = time.time()
        try:
            leitura, uso = entende(llm, c["texto"], REF.date())
            final = confere_extracao(c["texto"], leitura.extracao(), regras)
            entrada, saida = entrada + uso.get("input_tokens", 0), saida + uso.get("output_tokens", 0)
        except Exception as erro:
            falhas += 1
            final = regras
            print("  chamada falhou:", type(erro).__name__, str(erro)[:120])
        t += time.time() - ini
        n = confere(final, c)
        notas.append(n)
        if not all(n.values()):
            print("  errou", [k for k, v in n.items() if not v], "|", c["texto"][:80])
        time.sleep(pausa)
    return {**resumo(notas), "chamadas_com_falha": falhas, "tokens_entrada": entrada, "tokens_saida": saida,
            "segundos_por_pedido": round(t / len(casos), 2)}


def main():
    carrega_env()
    casos = json.loads((RAIZ / "testes" / "casos_texto_livre.json").read_text(encoding="utf-8"))
    out = {"casos": len(casos), "so_regras": resumo([confere(extrai(c["texto"], REF), c) for c in casos]), "modelos": {}}
    for modelo in sys.argv[1:] or [nome_do_modelo()]:
        llm = cria_llm(modelo)
        print(modelo, "" if llm else "-> sem chave no .env, não medido")
        out["modelos"][modelo] = mede(llm, casos) if llm else "não medido: sem chave"
    (RAIZ / "resultados" / "avaliacao_texto_livre.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
