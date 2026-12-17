# Crivo: agente de comprovantes do financeiro

O Crivo atende pedidos internos de comprovante de pagamento. O nome vem da ideia central: nada sai sem passar pelo crivo da política. Para cada pedido, decide entre **enviar**, **pedir informação** ou **escalar** para o financeiro, seguindo as 6 regras da política. Case prático do programa Next AI, com dados 100% fictícios.

| Resultado | |
|---|---|
| Ação correta no gabarito | 200 de 200 |
| Envio a quem não tem permissão, no gabarito | 0 |
| Protocolo e arquivo corretos nos envios e escalonamentos por permissão | 130 de 130 |
| Predições geradas | 7.800 (3.900 enviar, 1.950 pedir informação, 1.950 escalar) |
| Registros lidos na base | 150.000 de 150.000, em 175 arquivos |
| Gasto com API para gerar as predições | R$ 0,00 |

O gabarito tem frases muito parecidas com as dos outros 7.800 pedidos. Esses 100% valem para esse padrão de texto, não para qualquer frase. Em 20 pedidos escritos de propósito fora do padrão, as regras sozinhas entendem 9 e, com o Gemini, o agente entende 15. É aí que entra o LLM ([detalhes](docs/DECISOES_ARQUITETURA.md#o-que-o-llm-faz-e-o-que-não-faz)).

## Como funciona

```mermaid
flowchart LR
  A[175 arquivos<br>XML, TXT, Excel] --> B[ETL em Python] --> C[(SQLite)]
  P[Pedido em<br>texto livre] --> E
  subgraph Agente em LangGraph
    E[Entender<br>LLM] --> D[Decidir<br>busca + 6 regras]
    D --> R[Redigir<br>LLM] --> T[Travar<br>refaz e confere]
    T -->|escalado ou sensível| H[Aprovar<br>pessoa]
  end
  C --> D
  T -->|caso simples| S[Resposta]
  H --> S
```

O LLM entende o pedido e escreve a resposta. Quem decide é o código, que pode ser testado. O modelo não vê o e-mail nem a área de quem pediu, a base ou dados bancários.

![Fila de conferência do financeiro](docs/img/tela_fila.png)

## Como rodar do zero

Precisa de Python 3.11 ou mais novo. Comandos para PowerShell; em Linux ou Mac, troque a ativação por `source .venv/bin/activate` e `copy` por `cp`.

**1. Instale.**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**2. Coloque a base.** Descompacte `base_candidato.zip` em `dados/entrada/`, de modo que exista `dados/entrada/base_candidato/comprovantes/`. Essa pasta está no `.gitignore`.

**3. Configure o LLM.** Copie o modelo com `copy .env.example .env` e preencha `GEMINI_API_KEY` com a chave do [Google AI Studio](https://aistudio.google.com/apikey). Sem chave tudo funciona, só com as regras e a resposta padrão.

**4. Abra a tela.**

```powershell
streamlit run app.py
```

Na aba **Base e resultados**, clique em **Ler os arquivos e gerar as predições** (cerca de 20 segundos). Depois use **Fazer um pedido** e **Fila do financeiro**.

### Pela linha de comando

```powershell
python -m tratamento.pipeline   # ETL
python -m agente.lote           # decide os 8.000 pedidos e grava resultados/predicoes.csv
python -m pytest                # testes, não precisam da base nem de chave
python -m agente.avalia_llm     # mede o ganho do LLM em texto fora do padrão (20 chamadas)
```

## Pastas

| Pasta | Conteúdo |
|---|---|
| `dados/entrada/` | Onde colocar a base. Não vai para o GitHub |
| `dados/processado/` | Banco SQLite gerado. Não vai para o GitHub |
| `tratamento/` | Leitura dos formatos, limpeza e consolidação |
| `agente/` | Extração, busca, política, resposta, grafo do agente e processamento em lote |
| `app.py` | Tela de demonstração |
| `testes/` | Testes automatizados, com dados inventados |
| `resultados/` | Predições e avaliações |
| `docs/` | Documentos abaixo |

## Documentos

- [Decisões de arquitetura: cada framework e o porquê, deploy e intervenção humana](docs/DECISOES_ARQUITETURA.md)
- [Relatório de qualidade de dados](docs/RELATORIO_QUALIDADE.md)
- [Registro do uso de IA](docs/USO_DE_IA.md)
- [Estimativa de custo](docs/CUSTOS.md)

## O que foi implementado

- ETL dos três formatos, com recuperação de XML quebrado, linhas cortadas e separadores errados.
- Leitura dos três canais de pedido e decisão pelas 6 regras, com justificativa.
- Agente em LangGraph com Gemini, trava contra texto fora da política e pausa para aprovação humana, que sobrevive a fechar o programa.
- Funcionamento sem LLM: se a cota acabar, sai a resposta padrão com a mesma decisão.

## O que ficou fora

- **Anexar o arquivo do comprovante.** O agente aponta protocolo e arquivo; a base traz registros, não os PDFs.
- **Ligação direta com Slack e e-mail.** O agente lê os três formatos da base, mas não fica escutando os canais, o que depende de credencial da empresa.
- **Conversa em várias mensagens.** Quando o agente pergunta e a pessoa responde, a resposta entra como pedido novo.
- **Deploy.** A tela roda só na máquina de quem executa. O porquê e o caminho para produção estão nas [decisões de arquitetura](docs/DECISOES_ARQUITETURA.md#onde-roda-o-que-existe-e-o-que-seria-o-deploy).
- **Login.** Na tela, você escolhe quem está pedindo, e qualquer um abre a fila. Em produção, a identidade tem de vir do Slack ou do e-mail corporativo autenticado.

## Formato do predicoes.csv

Colunas `id_pedido, acao, protocolo, arquivo, justificativa, resposta_rascunho`, em minúsculas como no CSV de treino. Quando há vários pagamentos possíveis, `protocolo` lista até 6 separados por ` | `, também como no treino.
