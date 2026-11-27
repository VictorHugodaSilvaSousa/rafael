# Rafael v122 — análise nominal de alunos a partir dos exports reais

## Correções

- Suporte a `comunicação.txt` / export de Visualizações.
- A seção explícita `Sem acesso` agora vira a fonte nominal de alunos sem acesso.
- `Hits no curso` e `Dias com acesso` são extraídos do bloco de cada aluno.
- Logs são cruzados somente com nomes que já existem no cadastro nominal; nomes de recursos, atividades e eventos não podem virar alunos.
- Eventos `Tentativa do questionário entregue` e `Envio de arquivos` são reconhecidos como envio detectado por aluno.
- `número-de-estudantes-ativos.csv` e `número-de-atividades-do-estudante.csv` são tratados como gráficos agregados quando suas colunas são `Category/Time`; eles não são usados como lista nominal.
- `-distribuição-do-acesso-aos-conteúdos...csv` é tratado como agregado por conteúdo, e não como acesso individual.
- Status `NÃO RESPONDEU` só é afirmado quando existe quantidade esperada de atividades por aluno. Com os cinco arquivos atuais não há essa fonte nominal de atividades esperadas, então o Rafael informa `SEM DADO DE ATIVIDADE` ou `ENVIO DETECTADO` em vez de inventar um não-envio.
- Removidas aspas externas dos nomes provenientes de CSV.

## Teste com os cinco arquivos atuais

- Alunos nominais identificados: **88**.
- Alunos explicitamente sem acesso: **12**.
- Envios detectados nos logs: **60 alunos** com pelo menos um evento de entrega/envio.
- Não foi afirmado nenhum `NÃO RESPONDEU`, porque os arquivos atuais não têm uma lista nominal de atividades esperadas por aluno.

## Nomes explicitamente sem acesso encontrados no export de Visualizações

ANA LUIZA PRATES
Francysberto Conceição dos Santos
Hugo Soares Carvalho
Janaína Nayara Conceição Cardoso
JEAN BASTOS
Luciana Maria Figueira Dutra
Luciano de Carvalho Faria
PEDRO HERNANY CASTRO
SAMIRA DE LIMA ROCHA
Samuel da Silva Ribeiro
Thauan Batista Miranda dos Santos
Thiago Emanuel do Carmo Oliveira
