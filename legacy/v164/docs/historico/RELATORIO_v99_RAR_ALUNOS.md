# Rafael v99 — RAR + Auditoria de alunos

- Adicionado `actions/student_activity_audit.py` para cruzar exports locais e identificar alunos ativos sem acesso e alunos com atividades sem envio.
- Adicionado `student_activity_audit` ao catálogo e dispatcher principal.
- O relatório pode ser enviado ao Bloco de Notas Rápido pela API thread-safe existente da UI.
- O processador de arquivos passa a procurar automaticamente backend RAR no Windows (UnRAR/7-Zip) e possui fallback de extração por 7-Zip quando o `rarfile` não consegue executar seu backend.
- Mantidos limites de tamanho, quantidade de membros e proteção contra path traversal; arquivos extraídos não são executados.
- `rarfile` já está nas dependências Lite e completas.

## Uso natural

"Rafael, analise este RAR e me diga quem está sem acessar e quem não respondeu as atividades. Coloque no bloco de notas."

O comando pode usar o arquivo atual da interface automaticamente.

## Validação

- Compilação dos módulos alterados: OK.
- Testes de auditoria RAR/ZIP e planilhas: OK.
- Testes que dependem de PyQt6 não foram executados neste ambiente porque o pacote gráfico não está instalado no ambiente de validação.
