"""Rascunho ao solicitante e trava que valida qualquer texto vindo do LLM antes de sair."""
from __future__ import annotations

import re

from tratamento.normalizacao import chave_nome

from .extracao import Extracao
from .politica import ENVIAR, ESCALAR, Decisao


def reais(centavos: int) -> str:
    return "R$ " + f"{centavos / 100:,.2f}".translate(str.maketrans(",.", ".,"))


def rascunho(d: Decisao, e: Extracao, nome: str | None, fornecedor: str | None) -> str:
    oi = f"Olá, {nome.split()[0]}!" if nome else "Olá!"
    forn = fornecedor or e.fornecedor or "fornecedor"
    if d.acao == ENVIAR:
        p = d.pagamento
        via = " (2ª via)" if p["via"] == 2 else ""
        alvo = "da folha de pagamento" if d.motivo == "folha_autorizada" else f"do pagamento a {p['fornecedor']}"
        return (f"{oi} Segue o comprovante{via} {alvo}, feito em {p['data']:%d/%m/%Y}, "
                f"no valor de {reais(p['valor'])}.\nProtocolo: {d.protocolo}.\nQualquer dúvida, é só responder por aqui.")
    if d.acao == ESCALAR:
        meio = {
            "sem_comprovante": "Não localizei um comprovante que corresponda aos dados do seu pedido.",
            "comprovante_incompleto": "O registro desse pagamento precisa de conferência manual.",
            "solicitante_desconhecido": "Não consegui confirmar seu cadastro para liberar comprovantes.",
        }.get(d.motivo, "Esse comprovante precisa de liberação do time financeiro.")
        return f"{oi} {meio}\nEncaminhei seu pedido ao time financeiro, que vai retornar para você."
    if d.motivo == "sem_fornecedor":
        falta = "Para localizar o comprovante, preciso do nome do fornecedor e da data ou do valor do pagamento."
    elif d.motivo == "varios_pagamentos":
        falta = (f"Há mais de um pagamento para {forn} que atende ao que você descreveu.\n"
                 "Pode me informar a data exata ou o valor do pagamento?")
    else:
        falta = (f"{forn} tem mais de um pagamento registrado.\n"
                 "Pode me informar a data ou o valor do pagamento que você procura?")
    return f"{oi} {falta}\nCom isso eu localizo o comprovante certo."


def problemas_na_resposta(texto: str, d: Decisao, outros_dados: bool = True) -> list[str]:
    """Regra 4 e formato da política. Lista vazia = pode sair."""
    erros = []
    linhas = [x for x in texto.strip().splitlines() if x.strip()]
    if not linhas:
        return ["vazia"]
    if len(linhas) > 5 or len(texto) > 700:
        erros.append("mais_de_5_linhas")
    limpo = re.sub(r"PAG-\d{4}-\d{6}", "", texto)
    if (re.search(r"\b\d{3}/\d{4}/\d+", limpo) or re.search(r"\d{4,6}-\d\b", limpo)
            or re.search(r"(?i)bol:|c[oó]digo de barras\W+\d|(conta|ag[eê]ncia)\D{0,15}\d{5,}", limpo)
            or re.search(r"\d{9,}", re.sub(r"(?<=\d)[ .\-](?=\d)", "", re.sub(r"\d{1,2}/\d{1,2}/\d{2,4}|R\$ ?[\d.,]+", "", limpo)))):
        erros.append("dado_bancario")
    if d.acao == ENVIAR:
        p = d.pagamento
        if reais(p["valor"])[3:] not in texto:
            erros.append("sem_valor_correto")
        if f"{p['data']:%d/%m/%Y}" not in texto:
            erros.append("sem_data_correta")
        if d.motivo != "folha_autorizada" and chave_nome(p["fornecedor"]) not in chave_nome(texto.replace("\n", " ")):
            erros.append("sem_fornecedor")
        outros = set(re.findall(r"\d[\d.]*,\d{2}", texto)) - {reais(p["valor"])[3:]}
        if outros:
            erros.append("valor_estranho")
    else:
        if re.search(r"PAG-\d{4}-\d{6}|PAG\d{6,}", texto) or re.search(r"CC-[A-Z]{2,3}-\d{2}", texto):
            erros.append("vaza_dado_do_pagamento")
        if re.search(r"(?i)\bsegue (o|em anexo)|\bem anexo\b", texto):
            erros.append("promete_envio")
        if d.acao == ESCALAR and "financeiro" not in texto.lower():
            erros.append("nao_avisa_financeiro")
        if d.acao != ESCALAR and "?" not in texto:
            erros.append("nao_pergunta")
    return erros
