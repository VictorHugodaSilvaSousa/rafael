# Rafael v108 — nomes individuais dos alunos

- O auditor agora extrai nomes com aliases adicionais e suporte a `Nome + Sobrenome` em colunas separadas.
- O relatório começa com listas nominais de `SEM ACESSO`, `SEM RESPONDER` e `ATIVIDADES PARCIAIS`, sempre com módulo e disciplina.
- A lista explícita de estudantes ativos é a fonte de verdade quando existe. Registros que aparecem apenas no arquivo de visualização não inflacionam a turma.
- O resultado expõe `nomes_sem_acesso`, `nomes_sem_atividade` e `nomes_atividades_parciais` além dos detalhes completos.
- `students` agora conta somente alunos ativos, evitando totais incorretos.
- A mudança não altera o pipeline de áudio/microfone.
