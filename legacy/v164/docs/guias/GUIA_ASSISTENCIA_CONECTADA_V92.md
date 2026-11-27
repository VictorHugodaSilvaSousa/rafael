# Rafael v92 — Reforço Local e Assistência Conectada Segura

## Objetivo

Esta versão entrega duas camadas complementares. A primeira é o **Centro de Operações Local**, que consulta recursos, rede, alertas, foco e OCR em demanda. A segunda é a **Assistência Conectada**, que prepara prévias para pesquisa, formulários, reuniões e e-mails sem executar ações externas por conta própria.

> O Rafael não inicia monitores, abre páginas, lê contas, digita em formulários, submete dados, cria eventos remotos ou envia e-mails sem uma ação explícita e confirmada.

## Centro de Operações Local

Os comandos abaixo fazem consultas pontuais. Eles não ativam captura de teclado, câmera, tela, áudio nem qualquer worker persistente.

| Pedido ao Rafael | Resultado |
|---|---|
| `Rafael, mostre o centro local.` | Resumo de desempenho, rede, alertas e privacidade. |
| `Rafael, verifique o desempenho do PC.` | Amostras limitadas de CPU e memória. |
| `Rafael, veja os alertas locais.` | Eventos já registrados pelo Sentinela, sem iniciar monitor. |
| `Rafael, analise esta imagem com OCR.` | OCR somente do arquivo indicado pelo usuário. |
| `Rafael, inicie o foco por 25 minutos.` | Exige confirmação explícita antes de persistir o modo foco. |

## Assistência Conectada

### Pesquisa e páginas

Primeiro peça a prévia, depois confirme a abertura. A prévia não usa rede nem abre navegador.

```text
Rafael, prepare uma pesquisa sobre Godot no DuckDuckGo.
Rafael, abra a pesquisa preparada sobre Godot. Eu confirmo.
Rafael, faça uma prévia do formulário https://exemplo.com/cadastro com os campos nome e telefone.
Rafael, abra o formulário preparado. Eu confirmo.
```

O Rafael pode abrir uma página HTTPS confirmada no navegador padrão, mas **não preenche nem envia o formulário**. Campos chamados `senha`, `token`, `chave`, `CPF` ou similares aparecem mascarados na prévia.

### Reuniões

O Rafael produz agenda e pode salvar um arquivo `.ics` local, que deve ser revisado e importado manualmente no calendário de sua escolha.

```text
Rafael, crie uma prévia de reunião sobre o Kael Project com duração de 45 minutos.
Rafael, salve o rascunho local da reunião. Eu confirmo.
```

Nenhum convite ou evento online é criado nesta versão.

### E-mails

O Rafael somente prepara um rascunho e, após confirmação, salva um arquivo `.eml` local para você revisar no cliente de e-mail. O comando de envio é bloqueado deliberadamente.

```text
Rafael, crie um rascunho de e-mail para a equipe com o assunto Atualização do projeto.
Rafael, salve o rascunho de e-mail. Eu confirmo.
```

## Privacidade e limites

Os rascunhos locais ficam em `~/.rafael_state/connected_drafts/`. Pesquisas só são enviadas ao provedor quando você confirma a abertura. A versão v92 não usa login de contas, não lê caixa de entrada, não envia mensagens e não executa automação de formulário.

## Verificação rápida

Após extrair o pacote, execute `start_mark.bat` e faça uma prévia de pesquisa. Confirme a abertura apenas se estiver de acordo em enviar a consulta ao provedor selecionado. Para validar sem rede, peça o status da Assistência Conectada, uma prévia de formulário ou uma prévia de reunião.
