# Rafael v110 — Pesquisa, Relatórios, PDFs e Rearme da Escuta

## Novidades

- `research_report`: pesquisa profunda sob demanda, consolidação de conteúdo e URLs, salvamento local em Markdown e geração opcional de PDF.
- `voice_rearm`: rearma a escuta lógica do Rafael sem desligar/religar o microfone físico.
- Comandos de voz adicionais: "Rafael, volte a me ouvir", "Rafael, me escute", "ative sua escuta", "pode me ouvir agora" e equivalentes sem acentos.
- O rearme limpa somente estado de interrupção/silêncio da saída e retorna a HUD para LISTENING; não mexe no dispositivo de microfone.
- PDF usa `reportlab` importado somente quando o usuário realmente pede PDF.
- Os relatórios preservam URLs encontradas e deixam explícito que fontes devem ser verificadas antes de decisões importantes.

## Observação

A suíte completa que importa `main.py` não roda neste ambiente porque PyQt6 não está instalado. A compilação estática com `python -m compileall` é o teste disponível para todos os módulos.
