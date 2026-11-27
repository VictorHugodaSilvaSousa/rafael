# Rafael v104 PC — Auditoria de alunos corrigida

## Problema corrigido
A auditoria anterior podia encontrar a lista de alunos, mas não cruzava corretamente o arquivo de visualização/acesso com a lista de ativos. Também não apresentava módulo e disciplina de forma explícita.

## Correções
- O arquivo `-distribuição-do-acesso-aos-conteúdos-(recursos,-urls-e-páginas).csv` agora é tratado como fonte de métricas de acesso.
- `Visualizações`, `Dias com acesso`, `Acessos`, `Hits` e variações normalizadas são reconhecidos.
- O cruzamento é feito por aluno dentro de cada caminho `módulo -> disciplina`.
- O relatório passa a mostrar `Módulo / Disciplina` antes dos dados do aluno.
- Alunos da lista de ativos são preservados mesmo quando aparecem somente no arquivo de atividades/envios.
- `progress` pode contribuir para classificar o aluno como `EM ANDAMENTO` quando não há arquivo de envios.
- O relatório inclui acesso, hits, dias, atividades, envios e percentual de progresso quando disponível.
- A seção `ATIVIDADES PARCIAIS` passou a ser explícita.
- Mantido processamento leve: logs gigantes continuam fora do caminho principal.

## Segurança e desempenho
- Nenhum log completo é carregado apenas para descobrir acesso quando existe um resumo de visualizações.
- Planilhas XLSX continuam em modo `read_only`.
- Arquivos compactados seguem as validações existentes do processador.

## Validação
- Testes de auditoria de alunos: aprovados.
- Testes de planilhas de alunos: aprovados.
- Testes de pipeline de planilhas: aprovados.
- Testes de processamento múltiplo: aprovados.
- `python -m compileall -q .`: aprovado.
