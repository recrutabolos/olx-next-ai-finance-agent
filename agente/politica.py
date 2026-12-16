"""As 6 regras da política, em código. Nenhuma decisão de envio passa pelo LLM."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from tratamento.cadastros import CC_FOLHA

from .busca import Resultado
from .extracao import Extracao

ENVIAR, PEDIR, ESCALAR = "enviar", "pedir_informacao", "escalar"
AREAS_FOLHA = {"RH", "Finanças"}
DEFEITOS_REVISAO = {
    "registro_truncado", "xml_malformado_recuperado", "separador_faltando", "separador_sobrando",
    "valor_suspeito_x100", "fornecedor_fora_do_cadastro", "fornecedor_nao_identificado",
}


@dataclass
class Decisao:
    acao: str
    motivo: str                       # código curto, usado na avaliação e na resposta
    justificativa: str
    protocolo: str = ""
    arquivo: str = ""
    pagamento: dict | None = None     # só preenchido quando a ação é enviar
    revisao: list[str] = field(default_factory=list)

    def publico(self) -> dict:
        d = asdict(self)
        d.pop("pagamento")
        return d


def _lista(pags: list[dict]) -> str:
    ps = sorted({p["protocolo"] for p in pags if p["protocolo"]})
    return " | ".join(ps[:6]) + (" | ..." if len(ps) > 6 else "")


def permissao(p: dict, area: str) -> tuple[bool, str, str]:
    """(pode, motivo, texto). Regras 1 e 2. Na dúvida, não pode."""
    if p["cc"] == CC_FOLHA:
        if area in AREAS_FOLHA:
            return True, "folha_autorizada", f"Folha ({CC_FOLHA}): {area} é área autorizada."
        return False, "folha_sem_permissao", f"Folha ({CC_FOLHA}): {area} não é RH nem Finanças; escalar."
    if not p["area_dona"]:
        return False, "cc_desconhecido", "Comprovante sem centro de custo válido e fornecedor sem padrão; escalar."
    origem = " (centro de custo padrão do fornecedor)" if p["cc_origem"] == "padrao_do_fornecedor" else ""
    if p["area_dona"] != area:
        return False, "outra_area", (f"Solicitante da área {area}; o centro de custo {p['cc']}{origem} "
                                     f"pertence a {p['area_dona']}; escalar.")
    return True, "area_dona", f"{p['cc']}{origem} pertence a {area}, área do solicitante."


def decide(e: Extracao, r: Resultado, area: str | None) -> Decisao:
    if not area:
        return Decisao(ESCALAR, "solicitante_desconhecido",
                       "Solicitante não está no cadastro; sem área confirmada não há envio. Escalar.")
    if not e.folha and not e.fornecedor:
        return Decisao(PEDIR, "sem_fornecedor", "Pedido não identifica o fornecedor; perguntar fornecedor e data ou valor.")
    if not r.fornecedores:
        return Decisao(ESCALAR, "sem_comprovante",
                       f"Nenhum comprovante de \"{e.fornecedor}\" nos arquivos; escalar para o financeiro.")
    # Regra 6: só o nome do fornecedor, que tem vários pagamentos
    criterio = e.valor is not None or e.data or e.mes
    if not criterio and r.historico > 1:
        return Decisao(PEDIR, "so_fornecedor",
                       f"Pedido só cita o fornecedor, que tem {r.historico} pagamentos; perguntar data ou valor.")
    # Regra 5: nada bate com o que foi informado (registro ilegível não conta como confirmação)
    if not r.candidatos:
        extra = (f" Há {len(r.incertos)} registro(s) com campo ilegível para o financeiro conferir."
                 if r.incertos else "")
        return Decisao(ESCALAR, "sem_comprovante",
                       "Nenhum comprovante corresponde aos dados do pedido; escalar para o financeiro." + extra)
    # Regra 3: pagamentos diferentes. Sem valor exato, registro ilegível do mesmo período também conta
    possiveis = r.candidatos + ([] if e.valor is not None else r.incertos)
    if len(possiveis) > 1:
        return Decisao(PEDIR, "varios_pagamentos",
                       f"{len(possiveis)} pagamentos diferentes do mesmo fornecedor atendem ao pedido; "
                       "perguntar data ou valor.", protocolo=_lista(possiveis))
    p = r.candidatos[0]
    pode, motivo, texto = permissao(p, area)
    base = dict(protocolo=p["protocolo"] or "", arquivo=p["arquivo"])
    if not pode:
        return Decisao(ESCALAR, motivo, texto, **base)
    if not p["protocolo"] or p["valor"] is None or not p["data"]:
        return Decisao(ESCALAR, "comprovante_incompleto",
                       "Comprovante localizado, mas sem protocolo, data ou valor legível; escalar.", **base)
    como = "Pagamento único identificado"
    if r.modo_nome == "grafia" or e.valor_aproximado:
        como += " apesar de " + " e ".join(
            t for t, c in (("erro de grafia no fornecedor", r.modo_nome == "grafia"),
                           ("valor aproximado", e.valor_aproximado)) if c)
    if p["via"] == 2:
        como += "; há 2ª via, que é a que vale"
    revisao = sorted(DEFEITOS_REVISAO & set(p["defeitos"]))
    if p["data_origem"] != "lida":
        revisao.append("data_inferida")
    if p["cc_origem"] != "registro":
        revisao.append("cc_do_cadastro")
    if motivo == "folha_autorizada":
        revisao.append("folha")
    return Decisao(ENVIAR, motivo, f"{como}. {texto}", pagamento=p, revisao=revisao, **base)
