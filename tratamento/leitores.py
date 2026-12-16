"""Leitura tolerante dos três formatos. Cada leitor devolve registros crus (dict) e ocorrências do arquivo.

Nada é descartado aqui: linha quebrada vira registro parcial com a marca do que houve.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import openpyxl
from lxml import etree

CAMPOS = ("protocolo", "data", "valor", "favorecido", "cnpj", "cc", "forma", "conta", "via")


def decodifica(b: bytes) -> tuple[str, str]:
    try:
        return b.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return b.decode("cp1252", errors="replace"), "cp1252"


def _reg(local, layout, defeitos=(), **campos):
    r = {c: campos.get(c) for c in CAMPOS}
    r.update(local=str(local), layout=layout, defeitos=list(defeitos), emitido=campos.get("emitido"))
    return r


# ------------------------------------------------------------------ XML
def _conta_xml(el):
    if el is None:
        return None
    v = [el.get(a) or el.get(b) for a, b in (("banco", "b"), ("agencia", "a"), ("conta", "c"))]
    return "/".join(x or "" for x in v)


def _xml_v1(el):
    t = lambda p: (el.findtext(p) or "").strip() or None
    sv = el.find("segundaVia")
    barras = t("codigoBarras")
    return _reg(el.sourceline, "xml_v1", protocolo=t("protocolo"), data=t("dataPagamento"), valor=t("valor"),
                favorecido=t("favorecido/nome"), cnpj=t("favorecido/cnpj"), cc=t("centroCusto"), forma=t("tipo"),
                conta=f"BOL:{barras}" if barras else _conta_xml(el.find("contaDestino")),
                via=2 if sv is not None else 1, emitido=sv.get("emitidoEm") if sv is not None else None)


def _xml_v2(el):
    t = lambda p: (el.findtext(p) or "").strip() or None
    fav, barras = el.find("Fav"), t("CodBarras")
    return _reg(el.sourceline, "xml_v2", protocolo=el.get("protocolo"), data=el.get("data"), valor=el.get("vlr"),
                favorecido=t("Fav"), cnpj=fav.get("cnpj") if fav is not None else None, cc=t("CC"),
                forma=el.get("forma"), conta=f"BOL:{barras}" if barras else _conta_xml(el.find("Conta")),
                via=el.get("via") or 1, emitido=el.get("emitido"))


def _xml_regex(bloco: str, linha: int, truncado: bool):
    """Plano B para XML malformado: extrai os campos do trecho do registro, sem depender da árvore."""
    def tag(nome):
        m = re.search(rf"<{nome}(?:\s[^>]*)?>\s*([^<]*)", bloco)
        return html.unescape(m[1]).strip() or None if m else None

    def attr(nome, trecho=bloco):
        m = re.search(rf'\b{nome}="([^"<]*)"', trecho)
        return html.unescape(m[1]).strip() or None if m else None

    defeitos = ["xml_malformado_recuperado"] if not truncado else ["registro_truncado"]
    if bloco.startswith("<pagamento"):
        barras, c = tag("codigoBarras"), re.search(r"<contaDestino[^>]*>", bloco)
        conta = "/".join(attr(a, c[0]) or "" for a in ("banco", "agencia", "conta")) if c else None
        return _reg(linha, "xml_v1", defeitos, protocolo=tag("protocolo"), data=tag("dataPagamento"),
                    valor=tag("valor"), favorecido=tag("nome"), cnpj=tag("cnpj"), cc=tag("centroCusto"),
                    forma=tag("tipo"), conta=f"BOL:{barras}" if barras else conta,
                    via=2 if "<segundaVia" in bloco else 1, emitido=attr("emitidoEm"))
    cab = re.match(r"<Registro[^>]*", bloco)[0]
    fav = re.search(r"<Fav[^>]*>", bloco)
    barras, c = tag("CodBarras"), re.search(r"<Conta [^>]*>", bloco)
    conta = "/".join(attr(a, c[0]) or "" for a in "bac") if c else None
    return _reg(linha, "xml_v2", defeitos, protocolo=attr("protocolo", cab), data=attr("data", cab),
                valor=attr("vlr", cab), favorecido=tag("Fav"), cnpj=attr("cnpj", fav[0]) if fav else None,
                cc=tag("CC"), forma=attr("forma", cab), conta=f"BOL:{barras}" if barras else conta,
                via=attr("via", cab) or 1, emitido=attr("emitido", cab))


def le_xml(caminho: Path):
    b = caminho.read_bytes()
    ocorrencias, registros = [], []
    try:
        raiz = etree.fromstring(b, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False))
        for el in raiz:
            if el.tag == "pagamento":
                registros.append(_xml_v1(el))
            elif el.tag == "Registro":
                registros.append(_xml_v2(el))
    except etree.XMLSyntaxError as e:
        ocorrencias.append(("xml_malformado", e.msg))
        texto, _ = decodifica(b)
        ini = [m.start() for m in re.finditer(r"<pagamento>|<Registro\b", texto)] + [len(texto)]
        for a, z in zip(ini, ini[1:]):
            bloco = texto[a:z]
            fecha = "</pagamento>" if bloco.startswith("<pagamento") else "</Registro>"
            r = _xml_regex(bloco, texto.count("\n", 0, a) + 1, fecha not in bloco)
            # só o registro realmente quebrado leva a marca; os vizinhos estão íntegros
            if fecha in bloco:
                try:
                    etree.fromstring(bloco[:bloco.index(fecha) + len(fecha)])
                    r["defeitos"] = []
                except etree.XMLSyntaxError:
                    pass
            registros.append(r)
    if b"ISO-8859-1" in b[:100]:
        ocorrencias.append(("codificacao_nao_utf8", "ISO-8859-1"))
    return registros, ocorrencias, None


# ------------------------------------------------------------------ TXT
RE = {
    "protocolo": r"PAG-\d{4}-\d{6}", "cnpj": r"99[.\dOo]{6,8}/ ?\d{4}-\d{1,2}",
    # ano com 4 dígitos só se começar por 20: em "15/04/2610.873,81" a data é 15/04/26 e o valor 10.873,81
    "data": r"\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/(?:20\d{2}|\d{2})|\d{2}-[a-z]{3}-\d{4}",
    "valor": r"(?:R\$ ?)?-?\d[\d.]*(?:,\d{2})?", "cc": r"CC-?[A-Z]{2,3}-?\d{1,2}",
    "conta": r"\d{3}/\d{4}/\d+-\d|BOL:\d+", "via": r"[12]",
}
ORDEM_PV = ("protocolo", "data", "valor", "favorecido", "cnpj", "cc", "forma", "conta", "via")
ORDEM_PIPE = ("data", "favorecido", "cnpj", "valor", "forma", "cc", "protocolo", "via", "conta")
_FORMA = r"(?i:pix|ted|transf\. ted|transfer\S*ncia pix|bol\.|boleto banc\S*rio|boleto)"
_RE_PV = re.compile(
    rf"^({RE['protocolo']})?;?({RE['data']})?;?({RE['valor']})?;?([^;]*?)?;?({RE['cnpj']})?;?({RE['cc']})?;?"
    rf"({_FORMA})?;?({RE['conta']})?;?([12])?$")


def _encaixe(partes, ordem):
    """Quantos campos batem com o padrão esperado naquela posição."""
    return sum(1 for c, p in zip(ordem, partes) if c in RE and p.strip() and re.fullmatch(RE[c], p.strip()))


def _delimitado(linha, sep, ordem):
    partes = linha.split(sep)
    if len(partes) == 9:
        return dict(zip(ordem, partes)), []
    if len(partes) == 10:  # separador sobrando: remove o campo vazio que faz o resto encaixar
        cands = [partes[:i] + partes[i + 1:] for i, p in enumerate(partes) if not p.strip()]
        if cands:
            return dict(zip(ordem, max(cands, key=lambda c: _encaixe(c, ordem)))), ["separador_sobrando"]
    if len(partes) == 8 and sep == ";" and (m := _RE_PV.match(linha)):
        return dict(zip(ordem, m.groups())), ["separador_faltando"]
    return None, ["linha_ilegivel"]


def _fixa(linha):
    c = dict(data=linha[:8], valor=linha[8:21], cnpj=linha[21:35], favorecido=linha[35:75], cc=linha[75:85],
             protocolo=linha[85:99], forma=linha[99:102], via=linha[102:103])
    defeitos = []
    if len(linha) < 103:
        defeitos.append("registro_truncado")
        # campo cortado no meio não é confiável: descarta o pedaço em vez de usar valor parcial
        for nome, fim in (("cc", 85), ("protocolo", 99), ("favorecido", 75)):
            if len(linha) < fim and not (nome == "cc" and re.fullmatch(r"CC-[A-Z]{2,3}-\d{2}", c["cc"].strip())):
                if nome != "favorecido":
                    c[nome] = None
    c = {k: (v.strip() or None) if v else None for k, v in c.items()}
    if c["valor"]:
        c["valor"] = int(c["valor"]) / 100 if re.fullmatch(r"-?\d+", c["valor"]) else c["valor"]
    return c, defeitos


def le_txt(caminho: Path):
    texto, enc = decodifica(caminho.read_bytes())
    ocorrencias = [("codificacao_nao_utf8", enc)] if enc != "utf-8" else []
    registros, declarado = [], None
    for n, linha in enumerate(texto.splitlines(), 1):
        if not linha.strip():
            ocorrencias.append(("linha_em_branco", n))
            continue
        if m := re.match(r"(?:99999999)?TOTAL[;| ](\d+)(?:[;|]([\d.]+))?", linha):
            declarado = (int(m[1]), float(m[2]) if m[2] else None)
            ocorrencias.append(("linha_de_total", n))
            continue
        if linha.startswith("protocolo;"):
            continue
        if ";" in linha:
            (c, d), layout = _delimitado(linha, ";", ORDEM_PV), "txt_ponto_virgula"
        elif "|" in linha:
            (c, d), layout = _delimitado(linha, "|", ORDEM_PIPE), "txt_pipe"
        else:
            (c, d), layout = _fixa(linha), "txt_largura_fixa"
        if c is None:
            ocorrencias.append(("linha_ilegivel", n))
            c = {}
        registros.append(_reg(n, layout, d, **c))
    return registros, ocorrencias, declarado


# ------------------------------------------------------------------ Excel
SINONIMOS = {
    "protocolo": "protocolo", "id": "protocolo", "data": "data", "dt. pagamento": "data", "data_pgto": "data",
    "valor": "valor", "valor (r$)": "valor", "vlr": "valor", "favorecido": "favorecido", "fornecedor": "favorecido",
    "razao_social": "favorecido", "cnpj": "cnpj", "cnpj/cpf": "cnpj", "centro de custo": "cc", "c. custo": "cc",
    "cc": "cc", "forma": "forma", "meio de pagamento": "forma", "tipo": "forma", "conta destino": "conta",
    "dados bancários": "conta", "destino": "conta", "via": "via", "emissão": "via",
}


def le_excel(caminho: Path):
    wb = openpyxl.load_workbook(caminho, data_only=True)
    registros, ocorrencias = [], []
    for ws in wb.worksheets:
        mapa = None
        for n, linha in enumerate(ws.iter_rows(values_only=True), 1):
            if mapa is None:
                nomes = [SINONIMOS.get(str(x).strip().lower()) if x is not None else None for x in linha]
                if len({x for x in nomes if x}) >= 7:
                    mapa = nomes
                continue
            if all(x is None for x in linha):
                ocorrencias.append(("linha_em_branco", f"{ws.title}!{n}"))
                continue
            if any(isinstance(x, str) and x.strip().upper() == "TOTAL" for x in linha):
                ocorrencias.append(("linha_de_total", f"{ws.title}!{n}"))
                continue
            registros.append(_reg(f"{ws.title}!{n}", "excel", **{k: v for k, v in zip(mapa, linha) if k}))
        if mapa is None:
            ocorrencias.append(("aba_sem_comprovantes", ws.title))
    return registros, ocorrencias, None


LEITORES = {".xml": le_xml, ".txt": le_txt, ".xlsx": le_excel}
