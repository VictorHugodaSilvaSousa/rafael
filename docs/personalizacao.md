# Personalização e adaptação ao aparelho

O Rafael se adapta ao computador ou notebook em que roda e deixa você mudar como ele aparece. Tudo fica em `legacy/v164/memory/personalizacao.json` (só no seu PC, fora do git) e só é alterado por **você**: pela página **Ajustes** do menu lateral ou digitando frases. O modelo de IA não tem ferramenta para isso.

## Adaptação ao aparelho

Ao abrir (e a cada 30 segundos) o Rafael olha o aparelho: notebook ou desktop (tem bateria?), tomada ou bateria, nível da bateria, núcleos de CPU, RAM e o tamanho da tela. Disso sai um **modo de energia**:

| Modo | Quando | O que muda |
|---|---|---|
| **Economia** | notebook na bateria, bateria em 25% ou menos, pouca RAM (menos de 6 GB), 2 núcleos ou menos, memória quase cheia | a ilha consulta a música a cada 12 s (em vez de 4 s), a HUD anima mais devagar, os vigias (reunião e gatilhos de arquivo) olham a cada 45 s e os trabalhadores de fundo ficam desligados |
| **Normal** | o caso comum | os ritmos de sempre |
| **Desempenho** | desktop ou notebook na tomada, com 8 núcleos ou mais e 12 GB ou mais de RAM | consulta mais vezes e anima mais fluido |

Tirou o notebook da tomada? Em até 30 s o modo vira economia sozinho e o Rafael avisa. Você pode **fixar** um modo ("modo economia", "modo desempenho", "modo automático") ou escolher em Ajustes.

O **tamanho da ilha** também acompanha a tela: 90% em tela pequena (1366x768 ou menos), 100% em Full HD, 120% em telas grandes (a partir de cerca de 2200x1200), e um pouco maior quando o Windows usa escala de tela alta. Se você escolher um tamanho, o seu vale mais que o sugerido.

Pergunte "perfil do dispositivo" para o Rafael dizer o que ele enxergou, por exemplo: *Notebook, bateria 55% (na bateria), tela 1366x768, 4 núcleos, 8 GB de RAM. Modo de energia: economia (automático).*

## Personalização

| O que | Como mudar | Valores |
|---|---|---|
| **Tema** | Ajustes > Tema, ou "tema roxo" | Lima (padrão), Ciano HUD, Roxo, Rosa, Laranja, Claro, Alto contraste |
| **Cor de destaque** | Ajustes > Escolher cor, ou "cor da ilha #ff8800", "cor de destaque laranja" | qualquer cor; o texto sobre ela vira preto ou branco sozinho |
| **Posição da ilha** | Ajustes > Posição, ou "ilha embaixo", "ilha em cima à direita" | 6 posições: topo, embaixo × esquerda, centro, direita |
| **Tamanho da ilha** | Ajustes > Tamanho, ou "ilha maior", "ilha menor", "ilha tamanho 120%" | 80% a 150% |
| **Transparência** | Ajustes > Transparência, ou "transparência 80%" | 50% a 100% (nunca fica invisível) |
| **Modo de energia** | Ajustes > Modo de energia, ou "modo economia" | automático, economia, normal, desempenho |
| **Restaurar** | Ajustes > Restaurar aparência padrão, ou "restaurar o tema padrão" | |

Trocar o tema limpa a cor de destaque personalizada. A **HUD grande** só muda de cor se você escolher um tema ou uma cor (por padrão ela mantém a cor que você já tinha).

Outras personalizações que já existiam: nome do assistente e do usuário (`assistant_name`, `user_name`), rostos dos agentes (`assets/agents/<nome>.png`), `island: false` (volta ao avatar flutuante), palavra de ativação e modo de privacidade (veja [privacidade.md](privacidade.md)).

## Código

- Tema, presets, posição e comandos digitados: [`core/theme.py`](../legacy/v164/core/theme.py)
- Detecção do aparelho e modos de energia: [`core/device_profile.py`](../legacy/v164/core/device_profile.py)
- Aplicação na tela: `ui_island.py` (`apply_prefs`), `ui_shell.py` (página Ajustes) e `ui.py`
- Testes: `tests/test_theme_device.py` e `tests/test_personalization_ui.py`
