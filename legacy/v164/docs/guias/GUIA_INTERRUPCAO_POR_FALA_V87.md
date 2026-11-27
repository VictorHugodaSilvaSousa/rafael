# Interrupção por Fala — Rafael v87

## Comportamento

Quando o Rafael estiver falando e você começar a falar, o microfone detecta localmente energia de voz acima do limiar configurado. Após uma sequência curta de blocos de fala, o Rafael interrompe a reprodução atual pelo mesmo mecanismo já usado no botão de parar. O texto já exibido permanece na tela; apenas o áudio pendente é descartado.

> A interrupção não grava, salva ou transmite um áudio extra. A verificação é feita dentro do callback de microfone já existente e não cria outro worker, outra fila ou outro formato PCM.

## Configuração

O recurso vem ativado como preferência local de conversa. Caso seja necessário ajustar o ambiente, use a seção `voice_interrupt` do `api_keys.json` já existente, mantendo o arquivo como um único objeto JSON válido:

```json
"voice_interrupt": {
  "enabled": true,
  "rms_threshold": 950,
  "required_blocks": 4,
  "cooldown_ms": 700
}
```

| Campo | Efeito |
|---|---|
| `enabled` | Ativa ou desativa a interrupção local. |
| `rms_threshold` | Sensibilidade à voz. Aumente se ruídos interromperem o Rafael; diminua se sua fala normal não interromper. |
| `required_blocks` | Quantidade de blocos consecutivos acima do limiar antes de parar o áudio; reduz falsos disparos. |
| `cooldown_ms` | Tempo mínimo entre interrupções automáticas; evita repetição durante a mesma fala. |

## Uso e limites

O recurso só interrompe quando há áudio do Rafael em reprodução. Sons baixos, ventiladores e pequenas interferências devem ser ignorados pelo limiar e pelos blocos consecutivos. Como cada microfone e ambiente tem ruído diferente, ajuste apenas um campo de cada vez, teste uma frase normal e reinicie o Rafael depois de salvar o arquivo.

Se a sessão Live não estiver ativa, a interrupção não é necessária porque o Rafael não estará falando. O botão de interrupção manual continua disponível. Os tamanhos de bloco, filas e formato PCM da voz não foram alterados.

## Validação

Os testes cobrem a configuração padrão, ruído abaixo do limiar, fala acima do limiar, proteção contra disparos repetidos e o contrato PCM existente. A versão foi validada junto à regressão completa do Rafael.
