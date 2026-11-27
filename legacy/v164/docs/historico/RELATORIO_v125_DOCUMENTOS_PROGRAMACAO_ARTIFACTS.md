# Rafael v125 — Documentos extensos, programação, artefatos e produtividade

## Novidades
- `document_workspace`: análise em blocos de PDFs, DOCX, PPTX, XLSX/ODS, CSV, textos e códigos longos.
- Comparação de múltiplas versões/arquivos sem presumir que conteúdo ausente seja igual.
- Extração local completa antes da análise, reduzindo truncamento de documentos grandes.
- Integração explícita com `dev_agent`/`code_helper` para desenvolvimento e correção de projetos.
- Integração explícita com `app_builder` para sites, PWAs e pequenos aplicativos locais.
- Mantidos `email_digest`, `daily_planner` e `project_organizer` para produtividade.
- Escrita criativa continua disponível diretamente no chat; arquivos só são criados quando solicitados.

## Segurança
- Não executa o conteúdo de um documento como código.
- Criação/edição/execução de projetos continua sujeita às confirmações existentes.
- A análise de documentos longos é local-first e usa o modelo apenas para síntese de trechos.
