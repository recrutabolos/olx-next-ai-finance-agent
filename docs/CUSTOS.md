# Estimativa de custo

## No exercício

| Item | Gasto |
|---|---|
| API de LLM para gerar as predições | R$ 0,00 (nenhuma chamada) |
| API do Gemini nos testes e na demonstração | R$ 0,00 (camada gratuita) |
| LangChain, LangGraph, Streamlit e demais bibliotecas | R$ 0,00 (código aberto) |
| Claude Pro, usado no desenvolvimento | R$ 100,00 por mês, assinatura pessoal que cobre o uso no aplicativo. Sem gasto com API |

## Por que Gemini no case e Haiku em produção

Escolhi o Gemini pela **camada gratuita**: deu para construir, testar e demonstrar sem gastar nada. A API do Claude [não tem camada gratuita](https://platform.claude.com/docs/en/about-claude/pricing).

Em produção essa vantagem acaba, e o **Claude Haiku 5.5 seria a minha escolha**, por ser o mais barato:

| Modelo | Entrada, por 1 milhão | Saída, por 1 milhão | Por pedido | 8.000 pedidos por mês |
|---|---:|---:|---:|---:|
| Gemini 3.5 Flash-Lite | US$ 0,30 | US$ 2,50 | US$ 0,00041 | US$ 3,26 |
| **Claude Haiku 5.5** | **US$ 0,10** | **US$ 0,50** | **US$ 0,00010** | **US$ 0,79** |

- **Consumo medido:** média de 418 tokens de entrada e 113 de saída por pedido, somando as duas chamadas (entender e redigir), em 15 atendimentos reais com o Gemini.
- **Suposição:** o Haiku usaria o mesmo número de tokens. Cada modelo conta de um jeito, então o valor real pode variar.
- **Volume:** a base tem 8.000 pedidos entre 2 e 27 de novembro.
- **Preços** consultados em 16/12/2026: [Claude, na Anthropic](https://platform.claude.com/docs/en/about-claude/pricing), e [Gemini, na Vercel](https://vercel.com/ai-gateway/models/gemini-3.5-flash-lite).

Nos dois casos, o modelo custa poucos dólares por mês. O que pesa é hospedagem e manutenção, que não estimei porque dependem da infraestrutura da empresa. Antes da troca, eu compararia o acerto dos dois modelos com `python -m agente.avalia_llm`.

## Como reduzir

1. **Regras primeiro, LLM só na dúvida.** Todos os pedidos da base seriam entendidos sem modelo.
2. **Resposta padrão para perguntas e escalonamentos.** Corta a segunda chamada em metade dos pedidos.
3. **Processar em lote o que não é urgente**, com preço menor nos dois provedores.

## Cuidado com a camada gratuita

Na camada gratuita, o Google pode usar os dados para melhorar seus produtos. Serve para dados fictícios. Com dados reais da empresa, é obrigatório usar a camada paga.
