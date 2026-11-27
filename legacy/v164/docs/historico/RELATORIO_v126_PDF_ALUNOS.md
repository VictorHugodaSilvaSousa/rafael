# Rafael v126 — Auditoria de alunos em PDF

## O que foi corrigido
- `student_activity_audit` agora aceita PDFs diretamente e também PDFs dentro de RAR/ZIP.
- PDFs textuais de “Visualizações” do Moodle são lidos usando os nomes reais dos estudantes, hits, dias e a seção explícita `Sem acesso`.
- PDFs com tabelas estruturadas podem fornecer atividades esperadas, envios, status e métricas de acesso.
- Quando já existe um cadastro nominal, PDFs e logs só completam alunos conhecidos; títulos de recursos, eventos e textos do Moodle não viram alunos.
- O módulo do curso é inferido de marcadores como `[TDS_M1]` e preservado no relatório.
- PDFs são processados sob demanda; não há carga extra no início do Rafael.

## Limitação honesta
PDF escaneado sem camada de texto não produz dados nominais automaticamente nesta versão. Nesse caso, o Rafael retorna ausência de dados em vez de inventar nomes. OCR pode ser adicionado como componente opcional em uma versão futura.
