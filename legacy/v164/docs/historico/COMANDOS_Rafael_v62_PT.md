# Comandos do Rafael v62 — Sites e aplicativos

## 1. Listar os modelos disponíveis

Diga ao Rafael:

```text
Rafael, liste os templates para criar sites e aplicativos.
```

A ferramenta `app_builder` retorna os templates leves: `web_static`, `web_app`, `web_pwa`, `python_tkinter`, `python_cli` e `node_cli`.

## 2. Criar um site estático

```text
Rafael, planeje um site chamado portal_estudos usando o template site, com uma página inicial para organizar meus estudos.
```

Depois de revisar o plano:

```text
Rafael, confirme a criação do site portal_estudos.
```

O template `web_static` gera `index.html`, `styles.css`, `app.js`, `README.md` e `.gitignore`. Ele pode ser aberto diretamente no navegador.

## 3. Criar um aplicativo web local

```text
Rafael, planeje um aplicativo web chamado lista_alunos usando webapp, para cadastrar itens localmente.
```

Depois de conferir o destino e os arquivos:

```text
Rafael, crie o aplicativo lista_alunos com minha confirmação.
```

O template `web_app` gera uma interface simples e usa `localStorage` do navegador como exemplo local. Não envia os dados para a internet e não possui backend automático.

## 4. Criar um aplicativo web instalável/PWA

```text
Rafael, planeje um PWA chamado agenda_usuario para uma agenda leve.
```

Após revisar:

```text
Rafael, confirme a criação do PWA agenda_usuario.
```

O template `web_pwa` inclui `manifest.webmanifest` e `sw.js`. Para testar completamente o service worker, abra o projeto por `localhost` ou HTTPS. O Rafael não inicia servidor automaticamente.

## 5. Criar aplicativo desktop leve

```text
Rafael, planeje um aplicativo desktop chamado bloco_rapido usando desktop.
```

Com confirmação explícita:

```text
Rafael, crie o aplicativo desktop bloco_rapido.
```

O template `python_tkinter` usa a biblioteca padrão do Python. O Rafael apenas cria os arquivos e não executa o código sem uma solicitação posterior e confirmação apropriada.

## 6. Validar um projeto

```text
Rafael, valide o projeto portal_estudos.
```

A validação verifica se os arquivos esperados estão presentes e informa arquivos ausentes ou inesperados. Ela não executa o projeto.

## 7. Onde os projetos são salvos

Por padrão, os projetos ficam em:

```text
Desktop/RafaelProjects/NOME_DO_PROJETO
```

O caminho alternativo precisa permanecer dentro de `Desktop/RafaelProjects`. Essa limitação evita travessia de diretórios e gravações acidentais em locais do sistema.

## 8. O que o Rafael ainda não faz automaticamente

O Rafael não instala Node, Python, React, Unity, Godot, bancos de dados ou dependências; não publica o site; não configura domínio; não cria contas; não executa código desconhecido; não inicia servidor em segundo plano; e não sobrescreve uma pasta existente. Essas etapas podem ser planejadas separadamente, com confirmação explícita e verificação do ambiente.
