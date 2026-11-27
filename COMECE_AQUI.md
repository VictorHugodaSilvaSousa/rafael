# Rafael: comece aqui

Guia rápido para ligar, usar e resolver problemas. A visão completa está no [README](README.md).

## Como ligar

Dê dois cliques em **`INICIAR_RAFAEL.vbs`** (na raiz do projeto). Ele liga **sem deixar o terminal preto na tela**.

- Na primeira vez (ainda sem instalar) ele mostra a janela para você acompanhar a instalação (alguns minutos, precisa de internet).
- Depois abre em segundos: a **ilha** aparece no topo da tela. Clique nela para abrir; duplo clique ou Esc fecha.
- O terminal fica escondido. O que ele escreveria vai para `legacy\v164\memory\console.log`. Se o Rafael fechar logo ao abrir, aparece um aviso apontando esse arquivo.
- Quer ver o terminal (diagnóstico)? Use **`INICIAR_RAFAEL.bat`**.
- Para sair: ícone do Rafael perto do relógio do Windows > **Sair**, ou o botão "Sair do Rafael" na aba Ações da ilha.

## Configurar a primeira vez

1. Abra `legacy\v164\config\api_keys.json` (criado na primeira execução a partir do `api_keys.example.json`).
2. Coloque a sua chave do Gemini em `gemini_api_key` para ter a voz em tempo real. Depois da primeira abertura a chave é movida para o cofre de credenciais do Windows.
3. Sem chave, use só IA local: instale o [Ollama](https://ollama.com/download), rode `ollama pull llama3.2:3b` e mantenha `"llm_provider": "ollama"`.

**Nunca envie o seu `api_keys.json` nem a pasta `memory` para o GitHub**: ambos estão no `.gitignore`.

## Se o Rafael abre mas não responde (a ilha fica em "…")

Veja o aviso na aba **Rafael** da ilha (linha laranja) e a pílula do topo (⚠). Os casos mais comuns:

- **"Rede local do Windows quebrada (127.0.0.1)"**: o Windows perdeu as rotas do próprio PC e nenhum programa Python consegue iniciar. Teste: `ping 127.0.0.1` falha. Conserto, no PowerShell **como administrador**:
  1. `New-NetRoute -DestinationPrefix 127.0.0.0/8 -InterfaceIndex 1 -NextHop 0.0.0.0`
  2. se não resolver: `netsh int ip reset` e `netsh winsock reset`, depois reinicie o PC.

  O Rafael espera e liga sozinho quando a rede local voltar.
- **"Não consegui conectar ao Gemini Live"**: internet instável ou o servidor do Gemini fora do ar. Ele tenta de novo sozinho (a espera aumenta até 60 s).
- **Erro de chave ou cota (429)**: confira a chave em `legacy\v164\config\api_keys.json`; objetivos longos passam para o Ollama se ele estiver ligado.
- O que o terminal escreveria está em `legacy\v164\memory\console.log`.

## Mapa das pastas (o que importa)

```
rafael\
├── INICIAR_RAFAEL.vbs        <- LIGA O RAFAEL (sem terminal)
├── INICIAR_RAFAEL.bat        <- liga com o terminal visível (diagnóstico)
├── COMECE_AQUI.md            <- este guia
├── legacy\v164\              <- O ASSISTENTE (voz, ilha, agentes, habilidades)
│   ├── main.py               programa principal
│   ├── ui.py, ui_island.py   janela e ilha
│   ├── core\                 o "cérebro": voz, aprovação humana, agentes, mente
│   ├── actions\              as habilidades: abrir app, escrever, pesquisar...
│   ├── config\               configurações (api_keys.json fica só no seu PC)
│   ├── memory\               o que ele lembra (só no seu PC)
│   │   └── crew\             equipe de IAs (sala.html = a Sala onde elas conversam)
│   └── tests\                testes automáticos
├── src\, installer\          núcleo seguro reescrito (modelos locais) e instalador
├── docs\                     documentação (habilidades, segurança, arquitetura)
└── tests\, scripts\, requirements\   apoio do núcleo seguro
```

Pastas que começam com ponto (`.venv`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `.git`) são
internas: ferramentas criam e usam. Não precisa abrir.

## Frases úteis (digite na ilha ou fale)

| Diga | O que acontece |
|---|---|
| "abre o Chrome" / "abre o YouTube" | abre o programa (e só diz "aberto" se abriu mesmo) ou o site no navegador |
| "escreve aqui: ..." | cola o texto no campo onde você está escrevendo (pede aprovação) |
| "escreve uma carta de ..." | cria o arquivo em Documentos\Rafael e abre |
| "analisa a pasta Downloads" | identifica o tipo e a estrutura da pasta, só leitura |
| "JARVIS, limpa meus downloads e pesquisa X" | a equipe divide e trabalha em paralelo |
| "prepare o pitch do meu time" | o maestro pesquisa, analisa, escreve e revisa, e salva a entrega |
| "Grande Sábio, conserta o erro" / "aplica" | investiga e corrige o código do Rafael (com seus testes e a sua aprovação) |
| "modo rápido" / "modo profundo" | muda o jeito de pensar |
| "libere o controle do PC por 30 minutos" | menos pedidos de aprovação (apagar e desligar continuam pedindo) |
| "pode criar arquivos na pasta X por 1 hora" | trabalha sozinho nessa pasta, sem sobrescrever nem apagar |
| "quando chegar arquivo novo em Downloads, resuma" | cria um gatilho de arquivo |
| botão "Parar tudo" na ilha | para a fala e as tarefas em andamento |

## Se algo der errado

1. Feche o Rafael (ícone da bandeja > Sair) e abra de novo pelo `INICIAR_RAFAEL.bat` para ver o terminal.
2. A última linha do terminal (ou do `console.log`) costuma dizer o motivo.
3. Diga "Grande Sábio, conserta o erro": ele lê a falha e propõe a correção.
