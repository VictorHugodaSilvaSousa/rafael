# Rafael v120 — Planilhas e Auditoria de Alunos

## Melhorias principais

- Identificação nominal reforçada: a coluna de nome recebe prioridade explícita e valores de status como `Concluído`, `Não concluído`, `Ativo`, `Não Ativo`, `Pendente` etc. nunca são aceitos como nomes.
- Chaves de aluno mais seguras: usa matrícula/ID quando existir e, na ausência, normaliza o nome removendo identificadores entre parênteses para reduzir duplicidades.
- Correção de um bug de resolução de cabeçalhos: o alias curto `id` não pode mais casar por engano com `Atividade`.
- Acesso: distribuição de acesso e logs podem funcionar como fallback para contabilizar eventos, dias distintos e último acesso.
- Atividades: o total esperado por disciplina é reconciliado a partir do maior total observado no export de atividades, permitindo detectar alunos que não aparecem no arquivo de envios.
- Envios: tarefas distintas são deduplicadas por nome/ID da atividade e o status da entrega é considerado quando o export traz uma coluna de status.
- Status acadêmico: `NÃO ACESSOU`, `POUCO ACESSO`, `ATIVO`, `OK`, `PARCIAL`, `NÃO RESPONDEU`, `SEM DADO DE ATIVIDADE` e `SEM DADO DE ENVIO`.
- Pendências: o relatório agora mostra atividades esperadas, enviadas e pendentes.
- Roster oficial opcional: `roster_path` permite usar uma planilha institucional como referência nominal e de matrícula.
- Exportação XLSX: `export_xlsx` cria um workbook de acompanhamento com abas `Resumo`, `Alunos`, `Sem acesso`, `Sem atividade` e `Parciais`.
- Novo template: `student_spreadsheet` ganhou `create_monitoring` para criar um modelo de acompanhamento pronto.
- O núcleo de áudio/microfone não foi alterado.

## Validação

- `py_compile` dos módulos alterados: OK
- `compileall` do projeto: OK
- Teste sintético de auditoria: nomes, acessos, dias, atividades, envios e parciais: OK
- Teste de exportação XLSX: OK
- Teste de template de acompanhamento: OK
