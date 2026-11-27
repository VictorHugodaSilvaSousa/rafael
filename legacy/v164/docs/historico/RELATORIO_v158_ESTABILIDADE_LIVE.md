# Rafael v158 — correção do Gemini Live e diagnóstico de estabilidade

## Problema identificado
A base v157 estava fixando `google-genai>=2.18.1,<2.19`, enquanto o pacote oficial já havia avançado para a série 2.22.x. O runtime também imprimia a linha de SDK/modelo a cada tentativa de reconexão, o que mascarava o problema real como uma sequência de inicializações.

## Alterações
- Atualizado `google-genai` para `>=2.22.0,<2.23` em `requirements.txt` e `requirements-lite.txt`.
- Mantido `gemini-3.1-flash-live-preview`, que é um modelo Live oficial de baixa latência.
- Mantido `v1beta`, que é o endpoint padrão para recursos preview.
- Mantido `send_realtime_input()` para texto no Gemini 3.1.
- Mantido processamento de múltiplas partes de áudio no mesmo evento.
- Mantida a retomada de sessão.
- A linha `Gemini SDK ...; Live model ...` agora aparece somente uma vez por processo.
- Quando o payload mínimo também retorna 1007, o Rafael registra uma razão sanitizada para diferenciar erro de código/SDK de erro de acesso ao modelo.
- PCM, callback do microfone, sounddevice, filas de áudio e configuração do microfone não foram alterados.

## Verificação
`compileall` passou no pacote extraído. A suíte pytest não pôde completar neste ambiente porque `PyQt6` não está instalado no executor; isso é uma limitação do ambiente de teste, não um erro de sintaxe introduzido nesta revisão.
