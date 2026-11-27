# COMANDOS DO RAFAEL v63 — Português

## Iniciar o Rafael

No Windows, use o arquivo `start_mark.bat` para iniciar pela configuração padrão. Para usar o gerenciador leve, execute:

```bat
Rafael_Manager.bat start
```

O perfil Auto escolhe uma configuração compatível com o computador. Os workers opcionais continuam desligados por padrão para preservar CPU e RAM.

## Verificar o estado do computador

Diga ou escreva:

```text
Rafael, como estão meus componentes?
Rafael, qual é o uso da CPU e da memória RAM?
Rafael, mostrar o perfil de desempenho
```

O HUD exibe o uso total e o uso aproximado do próprio processo Rafael. O perfil essencial pode reduzir a frequência de animações e pausar a HUD em carga visual crítica, sem mudar o áudio.

## Criar sites e aplicativos

Os comandos de criação exigem confirmação antes de escrever arquivos. Exemplos:

```text
Rafael, planeje um site estático para uma loja de camisetas.
Rafael, crie um aplicativo web local para cadastrar tarefas.
Rafael, crie uma PWA simples para anotar estudos.
Rafael, crie um aplicativo desktop em Python com uma tela de cadastro.
Rafael, crie uma ferramenta de linha de comando em Node.js.
```

Templates disponíveis:

| Pedido | Template |
|---|---|
| Site estático | `web_static` |
| Aplicativo web | `web_app` |
| PWA | `web_pwa` |
| Desktop Python/Tkinter | `python_tkinter` |
| CLI Python | `python_cli` |
| CLI Node.js | `node_cli` |

O Rafael não instala dependências, não inicia servidor, não sobrescreve uma pasta existente e não executa código gerado sem uma confirmação separada.

## Desempenho e segurança

Os seguintes comandos são úteis para diagnóstico:

```bat
Rafael_Manager.bat status
Rafael_Manager.bat desktop status
```

Para iniciar sem workers opcionais em uma sessão específica:

```bat
set RAFAEL_DISABLED_WORKERS=dashboard,resource_monitor,light_automations,topic_monitor,proactive
Rafael_Manager.bat start
```

A lista de workers pode ser alterada somente quando você desejar. O padrão já é desligado para os módulos contínuos não essenciais.

## Atalho da Área de Trabalho

Use:

```bat
Rafael_Manager.bat desktop status
Rafael_Manager.bat desktop add --confirm
Rafael_Manager.bat desktop remove --confirm
```

A criação e a remoção exigem `--confirm`. O atalho aponta para `Rafael_Manager.bat start`.

## Planilhas de alunos

Use `info` ou uma consulta quando o arquivo já existir:

```text
Rafael, carregue a planilha de alunos existente e mostre as colunas.
Rafael, consulte o arquivo XLSX que selecionei.
Rafael, crie uma nova planilha de alunos.
Rafael, adicione estes nomes à planilha carregada.
```

Um arquivo selecionado ou arrastado para a interface é **carregado**, não criado. A criação de uma nova planilha é uma ação diferente e deve ser solicitada explicitamente.

## Contratos preservados

A versão v63 não altera o caminho de áudio nem o microfone. Continuam preservados `CHUNK_SIZE=512`, `PLAYBACK_BLOCK_SIZE=2048`, fila de reprodução máxima 64, prefill de 24.000 bytes e buffer de 144.000 bytes. A otimização atua sobre HUD, sensores informativos, logs e memória de sessão.

## Teste técnico opcional

Na pasta `Mark-L-main`, execute:

```bat
python -m compileall -q .
set QT_QPA_PLATFORM=offscreen
set PYTHONPATH=.
python -m pytest -q
```

O resultado validado para esta versão foi de **318 testes aprovados**. As auditorias independentes registraram `STATIC_AUDIT_OK files=127` e `CATALOG_AUDIT_OK declared=63 handled=64`.
