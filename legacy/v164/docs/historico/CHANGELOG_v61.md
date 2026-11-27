# CHANGELOG v61 — Atalho do Rafael e mensagens de planilha

## Novidades

A v61 consolida a manutenção do Rafael para PCs fracos e adiciona um caminho simples para iniciar o assistente pela Área de Trabalho do Windows.

| Área | Alteração |
|---|---|
| Gerenciador Rafael Lite | Novo subcomando `desktop` com `add`, `remove` e `status`. |
| Atalho do Windows | Criação do arquivo `Rafael - Iniciar.lnk` por PowerShell COM, apontando para `Rafael_Manager.bat start`. |
| Segurança | A criação e a remoção do atalho exigem `--confirm`; nenhum outro arquivo da Área de Trabalho é alterado. |
| Compatibilidade | Em Linux/macOS, a tentativa de criar o atalho informa que a função é exclusiva do Windows. |
| Planilhas | O retorno de `create` agora informa explicitamente que uma **nova** planilha foi criada e salva. |
| Planilhas | O retorno de `info/status` informa que uma planilha existente foi carregada para consulta e que nada foi criado ou alterado. |
| Catálogo | A ferramenta recebeu instruções explícitas: arquivo carregado/selecionado usa `info`, nunca `create`. |
| Testes | Foram adicionados testes do atalho e regressões da distinção entre criação e carregamento. |

## Comportamento preservado

- O pipeline de áudio PCM permanece intocado: bloco 2048, fila máxima 64, prefill de 500 ms e buffer de 3 s.
- O perfil Auto/Lite continua priorizando PCs fracos sem remover as funcionalidades essenciais.
- Workers opcionais e monitoramentos contínuos permanecem desligados por padrão.
- Ações destrutivas, sobrescrita de planilha, remoção de linhas e alterações irreversíveis continuam exigindo confirmação explícita.
- O Rafael não usa `shell=True`, `os.system()` nem execução dinâmica de código.
- A evolução segura continua declarativa, local, supervisionada e reversível.

## Validação v61

- Compilação: aprovada.
- Suíte completa: **314 testes aprovados**.
- Auditoria estática: aprovada, 127 arquivos analisados.
- Auditoria do catálogo: aprovada, 63 ferramentas declaradas e 64 tratadas.
- Integridade do ZIP: verificada pelo empacotador.
