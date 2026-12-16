# Decisões de arquitetura

## A decisão central

**O LLM entende e escreve. O código decide.** Enviar a quem não tem permissão é o erro mais grave do processo, então a permissão não pode depender de um modelo que às vezes erra ou que pode ser convencido pelo texto do pedido. As 6 regras são funções em `agente/politica.py`, com testes para cada uma.

## Componentes

| Componente | Por que | Alternativa descartada |
|---|---|---|
| **ETL em Python** | Os 150 mil registros têm XML quebrado, linhas cortadas e colunas trocadas. Isso pede código com testes | ETL dentro do n8n: difícil de testar e pesado para 175 arquivos |
| **SQLite** | Um arquivo, sem servidor, dá conta de 150 mil linhas | Postgres: só faz sentido com mais de um usuário gravando |
| **Busca exata por fornecedor, data e valor** | Comprovante é dado estruturado. Ou é aquele pagamento, ou não é | RAG com embeddings: traz o registro *parecido*, e a regra 5 proíbe aproximar |
| **LangGraph** | O atendimento tem ordem fixa e uma pausa para aprovação. O grafo garante a ordem, guarda o estado e retoma de onde parou | n8n e agente livre (ver abaixo) |
| **Gemini Flash-Lite, via LangChain** | Camada gratuita: protótipo a custo zero. O modelo é uma linha no `.env` | Claude Haiku 5.5: mais barato em produção, e seria a escolha lá, mas sem camada gratuita ([custos](CUSTOS.md)) |
| **Streamlit** | Mostra carga, pedido e fila em uma tela, sem servidor à parte | Front-end próprio: tempo gasto fora do problema |

### Por que não n8n

A ideia original era fazer o ETL em Python e usar o n8n com um agente de IA para responder. Essa versão chegou a rodar em teste local, mas optei por LangChain por três motivos:

1. A base fica na máquina, então o n8n Cloud precisaria de um túnel até ela. É mais um ponto de falha e de exposição.
2. Quem avalia o repositório precisaria de conta e credenciais para ver funcionar. Agora basta instalar.
3. O fluxo ficava fora dos testes automatizados. Agora cada caminho do grafo é testado.

O custo da troca: perdem-se o desenho visual e os conectores prontos de Slack e e-mail.

### Por que não um agente livre

Um agente que escolhe sozinho quais ferramentas chamar poderia pular a checagem de permissão. Aqui a sequência é sempre a mesma, e o LLM atua só em duas etapas.

## O que o LLM faz e o que não faz

| Faz | Não faz |
|---|---|
| Tira fornecedor, data e valor do texto livre | Escolher o pagamento |
| Redige a resposta no tom do pedido | Verificar permissão |
| | Ver o e-mail ou a área de quem pediu, a base ou dados bancários |

Para redigir, ele recebe o pedido, a ação e uma resposta modelo, com o primeiro nome da pessoa e os dados do pagamento que ela pode ver. Em caso escalado, essa resposta não traz nenhum dado do pagamento.

**Por que as predições não usaram o LLM.** Os 8.000 pedidos seguem 38 modelos de frase. As regras de extração leem todos, em 5 segundos, sem custo e com o mesmo resultado a cada execução. Chamar o modelo só acrescentaria custo e variação.

**Por que ele está no agente mesmo assim.** Gente de verdade não escreve em 38 modelos. Em `testes/casos_texto_livre.json` há 20 pedidos fora do padrão, e as regras sozinhas acertam 9. O número com o LLM sai de `python -m agente.avalia_llm` e fica em `resultados/avaliacao_texto_livre.json`.

## Proteções

1. **Identidade vem do canal.** O e-mail do remetente ou o ID do Slack é cruzado com o cadastro. "Sou do RH", no texto ou na assinatura, não muda nada.
2. **O LLM não inventa dado.** Um fornecedor ou valor que não está escrito no pedido é descartado antes da busca.
3. **A decisão é refeita depois do LLM.** A etapa *travar* recalcula tudo e ignora o que o modelo afirmar.
4. **O texto do LLM é conferido.** Com conta bancária, valor errado, promessa de envio em caso escalado ou mais de 5 linhas, ele é trocado pela resposta padrão.
5. **Na dúvida, não envia.** Solicitante fora do cadastro, centro de custo desconhecido ou registro ilegível vão para uma pessoa.
6. **A conta completa não passa do ETL.** O banco guarda só os 4 últimos dígitos, e a resposta nem isso mostra.

## Pontos de intervenção humana

| Quando | O que a pessoa faz |
|---|---|
| Todo pedido escalado | Atende diretamente |
| Comprovante de folha, mesmo para RH e Finanças | Aprova antes de sair |
| Registro recuperado de arquivo corrompido, data inferida ou centro de custo vindo do cadastro | Confere e aprova |

Aprovar só libera o que a política já permitia: um pedido escalado não vira envio pela fila. Fica registrado quem decidiu. Nos 7.800 pedidos, são 1.950 escalados e 309 envios para conferir (292 de folha). Os outros 5.541 (71%) seguem sem intervenção.

No `predicoes.csv`, esses 309 aparecem como `enviar`, porque essa é a decisão correta pela política. A conferência é uma camada a mais na operação.

## Escolhas discutíveis

- **Nome com erro de grafia:** aceito até 2 letras de diferença, 1 na primeira palavra, com o mesmo sufixo (Ltda, ME, EPP, S.A.). Comparar por percentual de semelhança foi descartado: aproximava "Jangada Soluções", que não existe na base, de "Vanguarda Soluções".
- **Finanças pedindo comprovante que não é de folha:** vale a regra 2, sem exceção.
- **Pergunta a quem talvez não tenha permissão:** com vários pagamentos possíveis, o agente pergunta antes de checar a área, como no gabarito. Nada sobre os pagamentos é revelado.
- **Pagamento com registro sem protocolo:** não deduzo o protocolo pela sequência, embora fosse possível. Seria inventar um identificador.

## Em produção

Ligar Slack e e-mail autenticados no lugar da tela, separar o acesso à fila por perfil, trocar SQLite por Postgres, agendar o ETL e passar do Gemini gratuito para o Claude Haiku 5.5, mais barato no uso pago. Medir toda semana a taxa de escalonamento e as recusas da trava.
