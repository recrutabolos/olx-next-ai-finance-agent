"""Limpa cada registro, identifica o fornecedor e junta os registros do mesmo pagamento (protocolo)."""
from __future__ import annotations

import bisect
import re
import statistics
from collections import Counter, defaultdict
from datetime import date

from rapidfuzz import fuzz, process

from . import normalizacao as nz
from .cadastros import Cadastros

ANO_BASE = 2026
RAZAO_X100 = 20  # valor redondo e >= 20x a mediana do fornecedor: vírgula perdida


def limpa(r: dict, cad: Cadastros) -> dict:
    d = list(r["defeitos"])
    out = dict(arquivo=r["arquivo"], local=r["local"], layout=r["layout"], emitido=r["emitido"])
    out["protocolo"], x = nz.normaliza_protocolo(r["protocolo"]); d += x
    dt, x = nz.normaliza_data(r["data"]); d += x
    out["data_lida"] = dt
    if dt and dt.year != ANO_BASE:
        d.append("data_ano_incorreto")
        dt = None
    out["data"] = dt
    v, x = nz.normaliza_valor(r["valor"]); d += x
    out["valor_lido"] = v
    out["valor"] = v if v and v > 0 else None   # zero e negativo não servem como valor confirmado
    out["cnpj"], x = nz.normaliza_cnpj(r["cnpj"]); d += x
    out["cc"], x = nz.normaliza_cc(r["cc"], set(cad.cc_area)); d += x
    out["forma"], x = nz.normaliza_forma(r["forma"]); d += x
    out["conta"], out["via"] = r["conta"], nz.normaliza_via(r["via"])
    nome = nz.corrige_mojibake(str(r["favorecido"] or ""))[0]
    if nome != nome.strip() or "  " in nome.strip():
        d.append("nome_com_espacos")
    out["favorecido"] = re.sub(r"\s+", " ", nome).strip() or None
    out["defeitos"] = d
    out["_cnpj_digitos"] = re.sub(r"\D", "", re.sub("[Oo]", "0", str(r["cnpj"] or "")))
    return out


def identifica_fornecedor(r: dict, cad: Cadastros, extras: dict[str, str], nomes: list[str]) -> None:
    """CNPJ do cadastro manda; depois nome exato; depois CNPJ incompleto ou nome com erro de grafia."""
    k = nz.chave_nome(r["favorecido"])
    cnpj = r["cnpj"]
    if cnpj not in cad.fornecedores:
        raiz = r["_cnpj_digitos"][:8]
        if cnpj and cnpj in extras.values():
            pass
        elif k in cad.cnpj_por_nome:
            cnpj = cad.cnpj_por_nome[k]
        elif raiz in cad.cnpj_por_raiz and fuzz.ratio(k, nz.chave_nome(cad.fornecedores[cad.cnpj_por_raiz[raiz]][0])) > 70:
            cnpj = cad.cnpj_por_raiz[raiz]
        elif k in extras:
            cnpj = extras[k]
        elif k and not cnpj:
            m = process.extract(k, nomes, scorer=fuzz.ratio, limit=2)
            if m and m[0][1] >= 92 and (len(m) < 2 or m[0][1] - m[1][1] >= 3):
                cnpj = cad.cnpj_por_nome.get(m[0][0]) or extras.get(m[0][0])
    r["fornecedor_id"] = cnpj
    if cnpj in cad.fornecedores:
        oficial = cad.fornecedores[cnpj][0]
        if k != nz.chave_nome(oficial):
            r["defeitos"].append("nome_divergente_do_cadastro")
        r["fornecedor"] = oficial
    else:
        r["fornecedor"] = r["favorecido"]
        r["defeitos"].append("fornecedor_fora_do_cadastro" if cnpj else "fornecedor_nao_identificado")


def _infere_datas(regs: list[dict]) -> None:
    """Os protocolos são sequenciais no tempo (0 inversões em ~145 mil). Se o pagamento anterior e o
    seguinte têm a mesma data, a data do que está no meio é conhecida. Fora isso, fica em branco."""
    pares = sorted({(int(r["protocolo"][-6:]), r["data"]) for r in regs if r["protocolo"] and r["data"]})
    nums = [n for n, _ in pares]
    for r in regs:
        if r["data"] or not r["protocolo"]:
            continue
        n = int(r["protocolo"][-6:])
        i, j = bisect.bisect_left(nums, n), bisect.bisect_right(nums, n)
        ant, seg = (pares[i - 1][1] if i else None), (pares[j][1] if j < len(pares) else None)
        lida = r["data_lida"]
        if lida and ant and seg:
            try:
                cand = date(ANO_BASE, lida.month, lida.day)
            except ValueError:
                cand = None
            if cand and ant <= cand <= seg:
                r["data"], r["data_origem"] = cand, "ano_corrigido"
                continue
        if ant and ant == seg:
            r["data"], r["data_origem"] = ant, "sequencia_de_protocolos"


def _marca_x100(regs: list[dict]) -> None:
    por = defaultdict(list)
    for r in regs:
        if r["valor"]:
            por[r["fornecedor_id"]].append(r["valor"])
    med = {k: statistics.median(v) for k, v in por.items()}
    for r in regs:
        v = r["valor"]
        if v and v % 100 == 0 and v / med[r["fornecedor_id"]] >= RAZAO_X100:
            r["defeitos"].append("valor_suspeito_x100")


def _funde(regs: list[dict], cad: Cadastros) -> dict:
    """Um pagamento por protocolo. Vale a 2ª via; campo ilegível nela é completado pela outra cópia."""
    ordem = sorted(regs, key=lambda r: (-r["via"], len(r["defeitos"]), r["arquivo"], r["local"]))
    p = dict(ordem[0])
    origem = []
    for campo in ("data", "valor", "cc", "fornecedor_id", "forma", "conta"):
        if p[campo] is None:
            for o in ordem[1:]:
                if o[campo] is not None:
                    p[campo] = o[campo]
                    if campo == "fornecedor_id":
                        p["fornecedor"] = o["fornecedor"]
                    if campo == "data":
                        p["data_origem"] = o.get("data_origem", "lida")
                    origem.append(campo)
                    break
    p["completado_por_outra_copia"] = origem
    p["n_registros"] = len(regs)
    p["cc_origem"] = "registro"
    if p["cc"] is None:
        padrao = cad.fornecedores.get(p["fornecedor_id"], (None, None))[1]
        p["cc"], p["cc_origem"] = padrao, "padrao_do_fornecedor" if padrao else "desconhecido"
    p["area_dona"] = cad.cc_area.get(p["cc"])
    p.setdefault("data_origem", "lida" if p["data"] else "desconhecida")
    return p


def consolida(crus: list[dict], cad: Cadastros):
    regs = [limpa(r, cad) for r in crus]
    # fornecedores que aparecem nos comprovantes mas não no cadastro (nome limpo + CNPJ íntegro, 3+ vezes)
    cont = Counter((nz.chave_nome(r["favorecido"]), r["cnpj"]) for r in regs
                   if r["cnpj"] and r["cnpj"] not in cad.fornecedores)
    extras: dict[str, str] = {}
    for (k, cnpj), n in cont.most_common():
        if n >= 3 and cnpj not in extras.values() and k not in cad.cnpj_por_nome:
            extras[k] = cnpj
    nomes = list(cad.cnpj_por_nome) + list(extras)
    for r in regs:
        identifica_fornecedor(r, cad, extras, nomes)
    _infere_datas(regs)
    _marca_x100(regs)
    grupos, pagamentos = defaultdict(list), []
    for r in regs:
        if r["protocolo"]:
            grupos[r["protocolo"]].append(r)
        else:
            pagamentos.append(_funde([r], cad))
    pagamentos += [_funde(g, cad) for g in grupos.values()]
    return regs, pagamentos, extras
