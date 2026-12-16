# Registro do uso de IA

> **Pablo: revise antes de publicar.** As partes marcadas com ✍️ só você pode preencher. Apague este aviso no final.

## Ferramentas

| Ferramenta | Uso |
|---|---|
| Claude Opus 5.5 (Anthropic), no aplicativo do Claude | Análise da base, código, testes, tela e primeira versão dos documentos |
| Gemini Flash-Lite (Google) | Modelo do agente. Não gerou nenhuma linha do `predicoes.csv` |

## Divisão do trabalho

- **Minha definição:** ETL em Python, agente com Gemini e, depois da primeira versão, a troca do n8n por LangChain.
- **Feito pelo Claude a partir disso:** perfil dos 175 arquivos, código do ETL e do agente, testes, tela e rascunho dos documentos.
- ✍️ **Revisado por mim:** _o que você leu, rodou e conferiu à mão_

## Principais prompts

**1. Pedido inicial**, com o link do case e a pasta da base:

> "minha ideia é realizar o ETL das bases, na pasta case olx/base candidatos, através do python e estruturar o fluxo usando n8n, incluindo um agente de IA com o modelo do gemini por se tratar de um menor custo"

Com a lista dos 8 entregáveis do repositório.

**2. Mudança de rumo.** A IA recomendou manter o n8n. Questionei a escolha mais de uma vez, e a arquitetura mudou:

> "em vez do n8n usar langchain?"

> "mas o n8n n ta recebendo os arquivos!!!"

**3. Prompts do agente.** Estão em `agente/llm.py`: `ENTENDER`, para extrair os dados, e `REDIGIR`, para escrever a resposta. Pontos principais: não deduzir dado ausente, não mudar a decisão recebida e tratar o texto do pedido como dado, não como instrução.

✍️ _Acrescente os prompts que você fizer daqui em diante._

## O que foi descartado ou corrigido no desenvolvimento

Problemas encontrados ao testar o que a própria IA produziu:

| Primeira versão | Problema | Versão final |
|---|---|---|
| Nome de fornecedor por percentual de semelhança | Aproximava "Jangada Soluções", que não existe, de "Vanguarda Soluções". Eram 15 pedidos com ação errada, que o gabarito não mostrava | Limite de 2 letras, com o mesmo sufixo |
| Leitura de linha com separador faltando | `15/04/2610.873,81` virava ano 2610 e valor 873,81. Um pedido com dados certos ficava sem comprovante | Ano com 4 dígitos só se começar com 20; virou teste |
| Fluxo no n8n Cloud | Dependia de túnel até a base e de conta para quem fosse avaliar | Agente em LangGraph, tudo local |
| "Gemini é o modelo mais barato" | Na consulta de preços, o Claude Haiku 5.5 saiu mais barato | Gemini justificado pela camada gratuita |
| Regras lendo "2 mil e 500" como 2.000 | Leitura errada é pior que leitura nenhuma | A regra não lê e deixa para o LLM |

## O que eu aceitei e o que rejeitei

✍️ _Esta é a parte que a banca quer ver. Escreva com suas palavras, por exemplo:_

| Sugestão da IA | Aceitei? | Por quê |
|---|---|---|
| Manter o n8n | Não | ✍️ |
| A decisão fica no código, e o LLM só lê e redige | ✍️ | ✍️ |
| Não usar o LLM para gerar o `predicoes.csv` | ✍️ | ✍️ |
| Folha passa por aprovação humana mesmo quando a política permite | ✍️ | ✍️ |
| Não deduzir protocolo em branco pela sequência | ✍️ | ✍️ |
