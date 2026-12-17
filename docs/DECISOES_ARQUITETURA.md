# Decisões de arquitetura

## A decisão central

**O LLM entende e escreve. O código decide.** Enviar a quem não tem permissão é o erro mais grave do processo, então a permissão não pode depender de um modelo que às vezes erra ou que pode ser convencido pelo texto do pedido. As 6 regras são funções em `agente/politica.py`, com testes para cada uma.

## Frameworks e bibliotecas, etapa por etapa

### 1. Tratamento dos dados

| Ferramenta | O que faz aqui | Por que ela | Alternativa descartada |
|---|---|---|---|
| **Python** | Todo o ETL, em `tratamento/` | XML quebrado, linhas cortadas e colunas trocadas pedem regra própria e teste | ETL dentro do n8n: difícil de testar e pesado para 175 arquivos |
| **lxml** | Lê os XML | Informa a linha de cada registro e acusa o arquivo malformado, que passa para uma leitura registro a registro | `xml` padrão do Python: menos informação sobre a origem do registro |
| **openpyxl** | Lê os Excel célula a célula | O cabeçalho muda de linha, nome e ordem em cada planilha | `pandas.read_excel`: supõe cabeçalho fixo e converte tipos sozinho, o que esconderia defeitos |
| **RapidFuzz** | Compara nomes com erro de digitação | Conta letras trocadas, rápido, e deixa definir um limite rígido | Semelhança por IA: aproximaria empresas diferentes |
| **SQLite** | Guarda a base limpa e o histórico | Já vem com o Python, é um arquivo só e dá conta de 150 mil linhas | Postgres: só faz sentido com vários usuários gravando |

### 2. Agente

| Ferramenta | O que faz aqui | Por que ela | Alternativa descartada |
|---|---|---|---|
| **LangChain** | Conversa com o modelo e devolve os dados do pedido em campos definidos | Trocar Gemini por Claude é uma linha no `.env`, sem mudar código | Chamar a API do Google direto: prenderia o projeto a um fornecedor |
| **LangGraph** | Controla a ordem: entender, decidir, redigir, travar, aprovar | Garante que nenhuma etapa seja pulada, pausa para a aprovação humana e retoma mesmo depois de fechar o programa | n8n e agente livre (ver abaixo) |
| **Pydantic** | Define e valida os campos que o modelo pode devolver | Resposta fora do formato é barrada antes de chegar às regras | Ler texto solto do modelo: frágil |
| **Gemini 3.5 Flash-Lite** | Entende o pedido e escreve a resposta | **Camada gratuita:** protótipo a custo zero | Claude Haiku 5.5: mais barato em produção, e seria a escolha lá, mas sem camada gratuita ([custos](CUSTOS.md)) |
| **Busca exata e regras em Python** | Acham o pagamento e verificam a permissão | Ou é aquele pagamento, ou não é. E dá para testar | RAG com embeddings: traz o registro *parecido*, e a regra 5 proíbe aproximar |

### 3. Tela e testes

| Ferramenta | O que faz aqui | Por que ela | Alternativa descartada |
|---|---|---|---|
| **Streamlit** | Carga da base, pedido e fila do financeiro em uma tela | Tudo em Python, sem front-end separado. O tempo foi para as regras e os dados | React com API: mais flexível, mas é outro projeto para manter |
| **pytest** | Testa leitura, limpeza, as 6 regras, o grafo e a trava | Padrão em Python; roda em segundos, sem base nem chave | Conferir à mão: não pega o que quebra depois |

## Onde roda: o que existe e o que seria o deploy

**Hoje não há deploy.** O Streamlit roda na máquina de quem executa (`streamlit run app.py`) e só aceita acesso dela, por configuração. Foi uma escolha: a base não pode ser publicada, e a tela ainda não tem login.

O Streamlit Community Cloud colocaria a tela no ar de graça, direto do GitHub. Descartei porque o aplicativo precisaria da base, que o case proíbe no repositório, e porque deixaria a fila do financeiro aberta a qualquer pessoa com o link.

Em produção, o caminho seria:

1. Empacotar em contêiner e hospedar na nuvem da empresa, atrás do login corporativo.
2. Ligar os pedidos ao Slack e ao e-mail. O Streamlit ficaria só como painel do financeiro, com acesso por perfil.
3. Trocar o SQLite por Postgres e agendar o ETL.
4. Passar do Gemini gratuito para o Claude Haiku 5.5.
5. Medir toda semana a taxa de escalonamento e as recusas da trava.

## Alternativas que pesaram na decisão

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

**Por que ele está no agente mesmo assim.** Gente de verdade não escreve em 38 modelos. Em `testes/casos_texto_livre.json` há 20 pedidos fora do padrão, medidos com `python -m agente.avalia_llm`:

| O que foi entendido | Só regras | Regras + Gemini |
|---|---:|---:|
| **Pedido inteiro** | **9 de 20** | **15 de 20** |
| Fornecedor | 9 de 20 | 17 de 20 |
| Data | 18 de 20 | 19 de 20 |
| Valor | 17 de 20 | 19 de 20 |

O maior ganho está no nome do fornecedor, que é justamente o que varia mais em texto livre. Uma das 20 chamadas ao Gemini falhou, e nesse caso valeu só a leitura das regras, como acontece no uso real. A média foi de 2,95 segundos por pedido.

São só 20 casos, escritos para este teste: servem para comparar, não para prever o acerto em produção. Nos pedidos que o agente lê errado, a verificação de permissão continua valendo, porque não depende do LLM.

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
