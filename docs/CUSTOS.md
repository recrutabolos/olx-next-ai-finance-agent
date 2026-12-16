# Estimativa de custo

## No exercício

| Item | Gasto |
|---|---|
| API de LLM para gerar as predições | R$ 0,00 (nenhuma chamada) |
| API do Gemini na demonstração | R$ 0,00 (camada gratuita) |
| LangChain, LangGraph, Streamlit e demais bibliotecas | R$ 0,00 (código aberto) |
| Assistente de IA usado no desenvolvimento | Assinatura pessoal: ✍️ _Pablo, informe o plano e o valor_ |

## Por pedido, em produção

O agente faz duas chamadas por pedido: entender e redigir. **Estimativa** de consumo, ainda não medida: 900 tokens de entrada e 200 de saída.

| Modelo | Entrada, por 1 milhão | Saída, por 1 milhão | Por pedido | 8.000 pedidos por mês |
|---|---:|---:|---:|---:|
| Gemini 3.5 Flash-Lite | US$ 0,30 | US$ 2,50 | US$ 0,0008 | US$ 6,20 |
| Claude Haiku 5.5 | US$ 0,10 | US$ 0,50 | US$ 0,0002 | US$ 1,50 |

O volume de 8.000 por mês vem da própria base, com pedidos entre 2 e 27 de novembro. O cálculo supõe o mesmo número de tokens nos dois modelos, o que pode não se confirmar. `python -m agente.avalia_llm` mede os tokens reais da etapa de entender.

Preços consultados em 15/12/2026: [Gemini, via Vercel](https://vercel.com/ai-gateway/models/gemini-3.5-flash-lite), e [Claude, via Developers Digest](https://www.developersdigest.tech/models/claude-haiku-5-5). Confirme nas páginas oficiais do [Google](https://ai.google.dev/gemini-api/docs/pricing) e da [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) antes de orçar.

**Leitura:** o Gemini foi escolhido pela camada gratuita, não por ser o mais barato em produção. Nos dois casos, o modelo custa poucos dólares por mês. O que pesa é hospedagem e manutenção, que não estimei porque dependem da infraestrutura da empresa.

## Como reduzir

1. **Regras primeiro, LLM só na dúvida.** Todos os pedidos da base seriam entendidos sem modelo.
2. **Resposta padrão para perguntas e escalonamentos.** Corta a segunda chamada em metade dos pedidos.
3. **Processar em lote o que não é urgente**, com preço menor nos dois provedores.

## Cuidado com a camada gratuita

Na camada gratuita, o Google pode usar os dados para melhorar seus produtos. Serve para dados fictícios. Com dados reais da empresa, é obrigatório usar a camada paga.
