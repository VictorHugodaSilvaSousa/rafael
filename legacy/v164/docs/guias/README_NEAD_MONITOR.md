# Rafael — Monitor NEAD IFB

Skill: `nead_student_monitor`

O monitor foi separado do pipeline de voz/microfone. Ele não importa nem modifica o código de áudio.

## Como funciona

1. **Web Services Moodle (preferencial)**: se `NEAD_MOODLE_TOKEN` existir, Rafael tenta usar a API do Moodle.
2. **Navegador persistente (fallback)**: sem token, usa um perfil próprio em `memory/nead_monitor/browser_profile`. O usuário faz login uma vez; a senha não é salva pelo Rafael.
3. O histórico fica em `memory/nead_monitor/history.sqlite3`.
4. A configuração fica em `memory/nead_monitor/config.json`.

## Primeira configuração pelo navegador

Instale o opcional:

```bat
python -m pip install -r requirements-nead.txt
python -m playwright install chromium
```

Depois, no Rafael:

> configure o acesso do NEAD

Na janela de login do perfil do monitor, faça login normalmente. Depois que o Moodle sair da tela de login, a sessão fica salva no perfil dedicado.

## Comandos

- `Rafael, analise o NEAD`
- `Rafael, verifique os alunos hoje`
- `Rafael, quais alunos estão com atividades pendentes?`
- `Rafael, acompanhe minhas turmas`
- `Rafael, configure o NEAD para analisar todo dia`
- `Rafael, mostre o histórico do NEAD`
- `Rafael, status do monitor NEAD`

## Agendamento

`configure_daily` registra, no Windows, a tarefa `Rafael_NEAD_Monitor` no horário configurado (padrão 07:00). A tarefa chama `actions/nead_daily_runner.py` e não depende da HUD estar aberta.

## Limites de permissão

O monitor não tenta burlar permissões do Moodle. Como a conta pode ter papel de **mediador e aluno**, os dados são coletados somente das páginas/serviços que a sessão realmente consegue acessar. Relatórios de progresso e logs podem não aparecer se a capacidade do mediador não permitir.

## Privacidade

- senha não fica no código;
- token de Web Service não fica no JSON da skill;
- o histórico local deve ser tratado como dado educacional e mantido apenas pelo tempo necessário;
- nenhuma ação de edição/exclusão de atividades ou alunos é executada.


## v160 — escopo correto para conta dupla (mediador + aluno)

O monitor agora usa `role_context=auto`: se o Web Service informar uma disciplina
em que a conta possui papel de mediador/tutor/professor/coordenador, essa é a
área preferida para monitoramento. Os usuários matriculados são filtrados para
papéis de aluno quando o Moodle fornece os papéis, evitando contar mediadores
como estudantes.

A conclusão de atividades é consultada por aluno com
`core_completion_get_activities_completion_status`, com limite configurável
(`max_students_per_course`) e até 4 consultas paralelas por padrão. O Rafael
não chama uma conclusão do próprio usuário e a apresenta como se fosse a de toda
a turma.

**Último acesso:** o Web Service padrão não é tratado como fonte de logs. Se os
logs não estiverem disponíveis pela API, o relatório informa que o acesso não
foi verificado em vez de inventar "sem acesso". O fallback de navegador continua
opcional (`browser_access_fallback`) para preservar o perfil Lite.

## Perfil Lite

A instalação padrão agora usa somente `requirements-lite.txt`. Pesquisa,
automação, documentos, dashboard e navegador podem ser instalados separadamente
ou via `requirements-full.txt`. O `setup.py` não baixa Chromium automaticamente.
