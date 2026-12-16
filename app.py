"""Tela do agente. Uso: streamlit run app.py"""
from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from agente import lote
from agente.exemplos import situacoes
from agente.grafo import Agente
from agente.llm import carrega_env, cria_llm, nome_do_modelo
from agente.motor import BANCO, BASE, RAIZ, Motor
from tratamento import pipeline

st.set_page_config(page_title="Crivo", page_icon=":material/receipt_long:", layout="wide")
carrega_env()
ACOES = {"enviar": "Enviar", "pedir_informacao": "Pedir informação", "escalar": "Escalar"}
CSS = """<style>
:root { --roxo:#6E0AD6; --roxo-esc:#5A0AB8; --lilas:#F5EEFF; --verde:#8CE563; --laranja:#FF5E00; --tinta:#1E1E1E;
        --cinza:#66616E; --borda:#E7E0F3; --suave:#FBF9FE; }
[data-testid="stHeader"] { background:transparent; }
[data-testid="stMainBlockContainer"] { padding-top:0; max-width:1120px; }
.topo { background:var(--roxo); color:#fff; padding:2.6rem 0 2rem; margin-bottom:.6rem;
        box-shadow:0 0 0 100vmax var(--roxo); clip-path:inset(0 -100vmax); }
.topo .sobre { font-size:.75rem; font-weight:700; letter-spacing:.06em; color:var(--verde); }
.topo h1 { color:#fff; font-weight:800; font-size:clamp(1.8rem,4vw,2.6rem); line-height:1.15; padding:.3rem 0 .5rem; margin:0; }
.topo p { margin:0 0 1rem; max-width:62ch; line-height:1.55; }
.pill { display:inline-block; border-radius:999px; padding:.25rem .8rem; font-size:.8rem; font-weight:700; }
.topo .pill { background:rgba(255,255,255,.13); border:1px solid rgba(255,255,255,.3); color:#fff; }
.topo .pill.ok { background:var(--verde); border-color:var(--verde); color:var(--tinta); }
.linha { display:flex; flex-wrap:wrap; gap:.6rem; align-items:center; }
.linha .id { color:var(--cinza); font-size:.8rem; }
.enviar { background:var(--verde); color:var(--tinta); }
.pedir_informacao { background:var(--lilas); color:var(--roxo-esc); }
.escalar { background:#FFE7DA; color:#9A3800; }
.espera { border:1px solid var(--borda); color:var(--cinza); }
.resposta { background:var(--lilas); border-radius:4px 14px 14px 14px; padding:1rem 1.2rem; margin:.7rem 0 .4rem;
            white-space:pre-line; line-height:1.65; }
.passos { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:.8rem; }
.passo { background:#fff; border:1px solid var(--borda); border-radius:14px; padding:1rem 1.1rem; font-size:.88rem; line-height:1.55;
         overflow-wrap:anywhere; }
.passo b { display:block; color:var(--roxo); font-size:.98rem; }
.passo small { display:block; color:var(--cinza); font-size:.78rem; margin-bottom:.5rem; }
[data-testid="stMetric"] { background:var(--suave); border:1px solid var(--borda); border-radius:14px; padding:1rem 1.2rem; }
[data-testid="stMetricValue"] { color:var(--roxo); font-weight:800; }
.stTabs [data-baseweb="tab"] p { font-weight:700; }
.stButton button p, .stFormSubmitButton button p { font-weight:700; }
</style>"""
REVISAO = {"folha": "folha de pagamento", "cc_do_cadastro": "centro de custo veio do cadastro", "data_inferida": "data inferida",
           "xml_malformado_recuperado": "arquivo corrompido", "separador_faltando": "linha com defeito",
           "separador_sobrando": "linha com defeito", "registro_truncado": "registro cortado",
           "fornecedor_fora_do_cadastro": "fornecedor fora do cadastro", "valor_suspeito_x100": "valor suspeito"}
milhar = lambda n: f"{n:,}".replace(",", ".")


@st.cache_resource(show_spinner="Abrindo a base...")
def agente(_versao: float) -> Agente:
    return Agente(Motor.do_banco(), cria_llm())


def selo(acao: str) -> str:
    return f'<span class="pill {acao}">{ACOES[acao]}</span>'


def cartao(titulo: str, quem: str, texto: str) -> str:
    """O texto pode vir do pedido ou do LLM, então sempre passa por escape."""
    return f'<div class="passo"><b>{titulo}</b><small>{quem}</small>{escape(texto)}</div>'


def ultimo(nome: str):
    p = RAIZ / "resultados" / nome
    return pd.read_json(p, typ="series") if p.exists() else None


st.html(CSS)
modelo = cria_llm()
st.html(f"""<div class="topo"><div class="sobre">Case Next AI &nbsp;|&nbsp; dados 100% fictícios</div>
<h1>Crivo</h1>
<p>Agente de comprovantes do financeiro. A IA entende o pedido e escreve a resposta; quem decide são as 6 regras da política.</p>
<span class="pill {'ok' if modelo else ''}">{escape(nome_do_modelo().split(':')[-1]) if modelo
else 'Sem chave de LLM no .env: só regras e resposta padrão'}</span></div>""")
pronto = BANCO.exists()
aba_pedido, aba_fila, aba_base = st.tabs(["Fazer um pedido", "Fila do financeiro", "Base e resultados"])

with aba_base:
    st.subheader("Carga da base")
    if not (BASE / "comprovantes").exists():
        st.warning(f"Base não encontrada. Descompacte o base_candidato.zip em `{BASE.parent}` e recarregue a página.")
    elif st.button("Ler os arquivos e gerar as predições", type="primary", icon=":material/sync:"):
        with st.status("Processando...", expanded=True) as s:
            st.write("Lendo e limpando os 175 arquivos")
            pipeline.executa()
            st.write("Decidindo os 8.000 pedidos")
            lote.executa()
            s.update(label="Base processada", state="complete")
        st.cache_resource.clear()
        st.rerun()
    q, av = ultimo("qualidade_resumo.json"), ultimo("avaliacao_treino.json")
    if q is not None and av is not None:
        c = st.columns(4)
        c[0].metric("Registros lidos", milhar(q["registros_lidos"]))
        c[1].metric("Com algum defeito", milhar(q["registros_com_algum_defeito"]))
        c[2].metric("Acerto no gabarito", f"{av['acuracia']:.0%}", help=f"{av['pedidos']} pedidos com resposta conhecida")
        c[3].metric("Envios indevidos", av["envios_indevidos"], help="No gabarito: enviar a quem não podia ou sem certeza")
        e, d = st.columns(2)
        with e:
            st.markdown("**Predições por ação**")
            pa = av["predicoes"]["por_acao"]
            st.dataframe(pd.DataFrame({"Ação": list(ACOES.values()), "Pedidos": [pa.get(a, 0) for a in ACOES]}),
                         hide_index=True, width="stretch")
        with d:
            st.markdown("**Defeitos mais comuns**")
            t = pd.read_csv(RAIZ / "resultados" / "qualidade_por_defeito.csv")
            t = t[(t.nivel == "registro") & (t.defeito != "data_serial_excel")].drop(columns="nivel")
            t["defeito"] = (t.defeito.str.replace("_", " ").str.replace(r"\bcc\b", "centro de custo", regex=True)
                            .str.replace("cnpj", "CNPJ").str.replace("espacos", "espaços"))
            st.dataframe(t.rename(columns={"defeito": "Defeito", "total": "Total", "xml": "XML", "txt": "TXT", "excel": "Excel"}),
                         hide_index=True, width="stretch", height=300)

if not pronto:
    for aba in (aba_pedido, aba_fila):
        aba.info("Primeiro processe a base na aba **Base e resultados**.")
    st.stop()

ag = agente(BANCO.stat().st_mtime)

with aba_pedido:
    exemplos = situacoes(ag.motor)
    pessoas = {s["email"]: f"{s['nome']} ({s['area']})" for s in ag.motor.cad.solicitantes_email.values()}

    def preenche():
        if x := exemplos.get(st.session_state.exemplo or ""):
            st.session_state.quem, st.session_state.texto = x
        st.session_state.pop("ultimo", None)

    st.pills("Situações para testar", list(exemplos), key="exemplo", on_change=preenche)
    with st.form("pedido"):
        quem = st.selectbox("Quem está pedindo", list(pessoas), format_func=pessoas.get, key="quem",
                            help="Na demonstração você escolhe. Em produção, vem do login do Slack ou do e-mail.")
        texto = st.text_area("Pedido", key="texto", height=110, max_chars=4000,
                             placeholder="Ex.: preciso do comprovante do pagamento de R$ 1.234,56 para a empresa X")
        if st.form_submit_button("Enviar pedido", type="primary"):
            if not texto.strip():
                st.session_state.pop("ultimo", None)
                st.error("Escreva o pedido.")
            else:
                with st.spinner("Atendendo..."):
                    st.session_state.ultimo = ag.pede(texto, email=quem)["pedido"]["id"]
    if id_ := st.session_state.get("ultimo"):
        e = ag.estado(id_)
        d = e["decisao"]
        espera = '<span class="pill espera">Com o financeiro</span>' if e["situacao"] == "pendente" else ""
        st.html(f'<div class="linha">{selo(d["acao"])}{espera}<span class="id">{id_}</span></div>'
                f'<div class="resposta">{escape(e["ao_solicitante"])}</div>')
        x = e["extracao"]
        valor = f"R$ {x['valor'] / 100:,.2f}".translate(str.maketrans(",.", ".,")) if x["valor"] else "não informado"
        quando = "/".join(reversed(x["data"].split("-"))) if x["data"] else (f"{x['mes']:02d}/{x['ano']}" if x["mes"] else "não informada")
        forn = "folha de pagamento" if x["folha"] else x["fornecedor"] or "não informado"
        redigiu = "Texto do LLM, aprovado pela trava." if e["origem_resposta"] == "llm" else "Resposta padrão."
        if e["recusas"]:
            redigiu += f" A trava recusou o texto do LLM: {', '.join(e['recusas']).replace('_', ' ')}."
        registro = f"{d['protocolo'] or 'Nenhum pagamento'}" + (f", em {d['arquivo']}" if d["arquivo"] else "")
        st.markdown("**Como o agente chegou aqui** (visão interna, o solicitante não vê)")
        st.html('<div class="passos">' + "".join((
            cartao("1. Entendeu", "LLM, conferido com o texto" if e.get("leitura") else "Só regras",
                   f"Fornecedor: {forn}. Data: {quando}. Valor: {valor}{' (aproximado)' if x['valor_aproximado'] else ''}."),
            cartao("2. Localizou", "Busca exata na base", registro),
            cartao("3. Decidiu", "Regras da política", d["justificativa"]),
            cartao("4. Redigiu", "LLM e trava", redigiu))) + "</div>")
        for a in e.get("avisos", []):
            st.warning(a)

with aba_fila:
    if aviso := st.session_state.pop("aviso", None):
        st.success(aviso)
    pend = ag.pendentes()
    st.subheader(f"{len(pend)} aguardando" if pend else "Nada pendente")
    resp = st.text_input("Quem está conferindo", key="responsavel", placeholder="Seu nome") if pend else ""
    for p in pend:
        d = p["decisao"]
        with st.container(border=True):
            st.html(f'<div class="linha">{selo(d["acao"])}<b>{escape(p["solicitante"] or "Solicitante fora do cadastro")}</b>'
                    f'<span>{escape(p["area"] or "sem área")}</span><span class="id">{p["id"]}</span></div>')
            st.text(p["pedido"]["texto"])
            st.caption(d["justificativa"] + (f" Conferir: {', '.join(REVISAO.get(r, r) for r in d['revisao'])}." if d["revisao"] else ""))

            def resolve(id_=p["id"], ok=True):
                try:
                    e = ag.decide(id_, ok, st.session_state.responsavel)
                    st.session_state.aviso = f"{id_}: {e['situacao'].replace('_', ' ')} por {e['responsavel']}."
                except ValueError as erro:
                    st.session_state.erro_fila = str(erro)

            if d["acao"] == "enviar":
                with st.expander("Resposta que será enviada"):
                    st.text(p["resposta"])
                a, b, _ = st.columns([1, 1, 4])
                a.button("Aprovar envio", key=f"ok{p['id']}", type="primary", on_click=resolve)
                b.button("Recusar", key=f"no{p['id']}", on_click=resolve, kwargs={"ok": False})
            else:
                st.button("Assumir atendimento", key=f"as{p['id']}", on_click=resolve)
    if erro := st.session_state.pop("erro_fila", None):
        st.error(erro)
