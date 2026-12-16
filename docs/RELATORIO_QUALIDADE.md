# Relatório de qualidade de dados

Foram lidos **150.000 registros em 175 arquivos**, o total informado na base. Nenhum foi descartado. Eles correspondem a **148.159 pagamentos**: 147.208 protocolos distintos e 951 registros sem protocolo.

**18.286 registros (12,2%)** têm ao menos um defeito, sem contar a data em número serial do Excel, que é só formato.

Os números saem de `python -m tratamento.pipeline`, em `resultados/qualidade_por_defeito.csv` e `qualidade_resumo.json`. Um registro pode ter mais de um defeito.

## Critério

- **Corrigido:** só há uma leitura possível.
- **Inferido:** outro dado da base confirma o valor. Fica marcado e, se gerar envio, vai para conferência.
- **Sinalizado:** não dá para saber o valor certo. O campo fica vazio e nunca serve para confirmar um envio.

## Defeitos nos arquivos

| Defeito | Quantidade | Tratamento |
|---|---|---|
| XML malformado (`&` solto, tag sem fechar, arquivo cortado) | 10 arquivos | Corrigido: leitura registro a registro; 428 registros afetados |
| Codificação diferente de UTF-8 | 13 arquivos (5 XML, 8 TXT) | Corrigido |
| Linha de total no meio dos dados | 48 | Ignorada. Nos 16 TXT com total, a contagem bateu com a lida |
| Linha em branco | 163 | Ignorada |
| Aba auxiliar oculta, sem comprovantes | 9 | Ignorada |
| Cabeçalho fora da linha 1, com nomes e ordem variados | Excel | Corrigido por tabela de sinônimos |

## Defeitos nos registros

| Defeito | Total | XML | TXT | Excel | Tratamento |
|---|---:|---:|---:|---:|---|
| Nome diferente do cadastro (letra faltando, sem sufixo) | 2.390 | 789 | 785 | 816 | Corrigido pelo CNPJ; sem CNPJ, pelo nome |
| CNPJ ausente | 1.720 | 561 | 552 | 607 | Inferido pelo nome |
| Centro de custo ausente | 1.608 | 496 | 605 | 507 | Padrão do fornecedor (regra 2) |
| Centro de custo inexistente (ex.: `CC-FIN-97`) | 1.479 | 519 | 486 | 474 | Padrão do fornecedor; sinalizado |
| Fornecedor fora do cadastro (18 empresas) | 1.291 | 423 | 432 | 436 | Sinalizado; usa o centro de custo do registro |
| Data ausente | 1.207 | 428 | 358 | 421 | Inferida pela sequência, quando possível |
| Espaços sobrando no nome | 1.176 | 394 | 394 | 388 | Corrigido |
| Valor ausente | 1.149 | 366 | 415 | 368 | Sinalizado |
| Centro de custo fora do formato (`CCFIN06`, `RH-01`) | 989 | 306 | 323 | 360 | Corrigido se o código existe |
| Protocolo ausente | 951 | 312 | 342 | 297 | Sinalizado; não é deduzido |
| CNPJ incompleto | 781 | 233 | 305 | 243 | Inferido pela raiz do CNPJ e pelo nome |
| CNPJ com espaço | 695 | 232 | 212 | 251 | Corrigido |
| CNPJ com letra O no lugar de zero | 638 | 221 | 173 | 244 | Corrigido |
| Data impossível (31/02, mês 13) | 578 | 178 | 197 | 203 | Inferida pela sequência, quando possível |
| Ano errado (2016, 2027, 2062) | 464 | 169 | 146 | 149 | Corrigido se couber na sequência |
| Acentos trocados (`TransferÃªncia`) | 457 | 457 | 0 | 0 | Corrigido |
| Valor negativo | 454 | 155 | 140 | 159 | Sinalizado: pode ser estorno |
| Valor suspeito de vírgula perdida (100 vezes maior) | 429 | 154 | 132 | 143 | Sinalizado |
| Valor zero | 323 | 102 | 104 | 117 | Sinalizado |
| Separador faltando na linha | 93 | 0 | 93 | 0 | Corrigido pelo formato de cada campo |
| Separador sobrando na linha | 68 | 0 | 68 | 0 | Corrigido |
| Registro cortado | 67 | 3 | 64 | 0 | Parte legível aproveitada; resto vazio |
| Forma de pagamento ausente | 67 | 3 | 64 | 0 | Sinalizado |
| Fornecedor não identificado | 10 | 4 | 2 | 4 | Sinalizado |

A data em número serial aparece em 15.230 linhas do Excel e foi convertida.

## Duplicidades

**1.841 protocolos** aparecem em dois registros. Em 500, um deles é a 2ª via, que prevalece (regra 3). Nos outros 1.341, são cópias da 1ª via, e vale a que tem menos defeitos.

Os campos legíveis das duas cópias coincidem, com uma exceção: em 298 casos de boleto, o **código de barras é diferente**. Isso não afeta o atendimento, porque o código nunca é mostrado, mas o financeiro deveria investigar a origem.

## Como a data foi inferida

O protocolo é sequencial no tempo: em 145 mil registros com data válida, nenhum está fora de ordem. Se os protocolos vizinhos têm a mesma data, a do meio também é essa. Assim:

| Origem da data | Pagamentos |
|---|---:|
| Lida no comprovante | 145.933 |
| Inferida pela sequência | 1.732 |
| Ano corrigido | 456 |
| Continua desconhecida | 38 |

## Efeito nas predições

- Nenhum envio usa valor ausente, negativo, zero ou suspeito.
- 13 envios vêm de registro recuperado de arquivo corrompido e 4 usam o centro de custo do cadastro. Estão em `resultados/fila_revisao.csv`.
- Três pedidos do gabarito listam um protocolo que, na base, está em branco. A ação está certa, mas a lista de opções sai com um item a menos.
